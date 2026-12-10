"""Hook handlers. Pure functions of (payload, config) so they are unit-testable.

Read-side handlers fail open; write-side handlers (pre_write, pre_bash) fail closed.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import sys
from pathlib import Path

from .context import bootstrap, kbtool_command
from .frontmatter import FrontmatterError, parse
from .indexer import build, is_fresh
from .lint import lint
from .paths import Config, Root, resolve
from .schema import MAX_LINES, validate_meta
from .secrets import scan_text

CURATOR_RE = re.compile(r"(^|:)kb-curator$")
WRITE_TOOLS = ("Write", "Edit", "MultiEdit")
DESTRUCTIVE = re.compile(
    r"\b(?:rm|rmdir|mv|truncate|shred|dd|chmod|chown|ln)\b"
    r"|\bsed\s+(?:-\w*i|--in-place)"
    r"|\bgit\s+(?:clean|reset\s+--hard|checkout\s+--|restore)\b"
    r"|>{1,2}\s*[^&\s]"
)
MAX_LISTED = 12


def _pre(decision: str, reason: str) -> dict:
    return {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": decision,
            "permissionDecisionReason": reason,
        }
    }


def is_curator(payload: dict) -> bool:
    return bool(CURATOR_RE.search(str(payload.get("agent_type") or "")))


def _target(payload: dict, cfg: Config) -> tuple[Root, str] | None:
    path = (payload.get("tool_input") or {}).get("file_path")
    if not isinstance(path, str) or not path:
        return None
    if not os.path.isabs(path):
        path = os.path.join(payload.get("cwd") or os.getcwd(), path)
    root = cfg.classify(path)
    if root is None:
        return None
    rel = Path(os.path.realpath(path)).relative_to(root.path).as_posix()
    return root, rel


def validate_text(text: str, layer: str) -> list[tuple[str, str]]:
    """Validate a would-be document; returns (code, message) for each error."""
    n = len(text.splitlines())
    if n > MAX_LINES:
        return [("line-limit", f"{n} lines (max {MAX_LINES})")]
    try:
        meta, _ = parse(text)
    except FrontmatterError as exc:
        return [("frontmatter", str(exc))]
    out = validate_meta(meta, layer)
    for line, name, sev in scan_text(text, pii=False):
        if sev == "error":
            out.append(("secret", f"possible {name} on line {line}"))
    return out


def _proposed(payload: dict, root: Root, rel: str) -> str | None:
    ti = payload.get("tool_input") or {}
    tool = payload.get("tool_name")
    if tool == "Write":
        return ti.get("content") if isinstance(ti.get("content"), str) else None
    f = root.path / rel
    try:
        text = f.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None
    edits = ti.get("edits") if tool == "MultiEdit" else [ti]
    for e in edits or []:
        old, new = e.get("old_string"), e.get("new_string")
        if not isinstance(old, str) or not isinstance(new, str) or old not in text:
            return None
        text = text.replace(old, new) if e.get("replace_all") else text.replace(old, new, 1)
    return text


def pre_write(payload: dict, cfg: Config) -> dict | None:
    if payload.get("tool_name") not in WRITE_TOOLS:
        return None
    hit = _target(payload, cfg)
    if hit is None:
        return None
    root, rel = hit
    if root.layer == "core" and not root.writable:
        return _pre("deny", "The core KB is configured read-only (CLAUDE_KB_CORE_WRITABLE=0).")
    if cfg.write_gate == "off":
        return None
    if rel.split("/")[0] == "_index":
        return _pre("deny", "_index/ is generated. Run `kbtool reindex` instead of editing it.")
    if rel in ("kb.yml", "domains.yml"):
        return _pre("ask", f"{rel} defines the KB structure; confirm this change.")
    if not rel.startswith("docs/"):
        return None
    if cfg.write_gate == "curator" and not is_curator(payload):
        return _pre("deny", "Direct KB writes are gated. Delegate this change to the kb-curator agent.")
    if not rel.endswith(".md"):
        return None
    text = _proposed(payload, root, rel)
    if text is None:
        return None
    errs = validate_text(text, root.layer)
    if errs:
        listed = "; ".join(f"[{c}] {m}" for c, m in errs[:MAX_LISTED])
        return _pre("deny", f"KB document would be invalid: {listed}")
    return None


_OPS = {";", ";;", "&&", "||", "|", "|&", "&", "(", ")"}
_REDIRECT_OUT = {">", ">>", ">|", "&>", "&>>"}
_REDIRECT_IN = {"<", "<<", "<<<", "<&", "<>"}
_ENV_ASSIGN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
_WRAPPERS = {"sudo", "env", "command", "nohup", "time", "exec", "nice"}
_MUTATORS = {
    "rm", "rmdir", "mv", "cp", "truncate", "shred", "dd", "chmod", "chown", "ln", "install", "tee",
    "touch", "mkdir", "unlink", "rsync", "patch",
}
_GIT_MUTATING = {"clean", "reset", "restore", "rm", "mv"}
_SHELLS = {"sh", "bash", "zsh", "eval"}


def _lex(cmd: str) -> list[str]:
    lex = shlex.shlex(cmd.replace("\n", " ; "), posix=True, punctuation_chars=True)
    lex.whitespace_split = True
    return list(lex)


def _segments(tokens: list[str]) -> list[tuple[list[str], list[str]]]:
    """Split tokens into (words, redirect_targets) per simple command."""
    segs: list[tuple[list[str], list[str]]] = []
    words: list[str] = []
    targets: list[str] = []
    it = iter(tokens)
    for tok in it:
        if tok in _OPS:
            if words or targets:
                segs.append((words, targets))
            words, targets = [], []
        elif tok in _REDIRECT_OUT or tok == ">&":
            nxt = next(it, "")
            if tok == ">&" and (nxt.isdigit() or nxt == "-"):
                continue  # fd duplication such as 2>&1
            targets.append(nxt)
        elif tok in _REDIRECT_IN:
            next(it, None)
        else:
            words.append(tok)
    if words or targets:
        segs.append((words, targets))
    return segs


def _where(path: str, cwd: str, cfg: Config) -> tuple[Root, str] | None:
    """Locate a command-line token inside a KB root, resolving ~, $VARS and relative paths."""
    if path.startswith("-") and "=" in path:
        path = path.split("=", 1)[1]
    if not path or path.startswith("-"):
        return None
    full = os.path.expandvars(os.path.expanduser(path))
    if not os.path.isabs(full):
        full = os.path.join(cwd, full)
    root = cfg.classify(full)
    if root is None:
        return None
    return root, Path(os.path.realpath(full)).relative_to(root.path).as_posix()


def _is_mutating(verb: str, words: list[str]) -> bool:
    if verb in _MUTATORS:
        return True
    if verb in ("sed", "perl", "ruby"):
        return any(
            w.startswith("--in-place") or (w.startswith("-") and not w.startswith("--") and "i" in w[1:])
            for w in words
        )
    if verb == "git":
        sub = [w for w in words if not w.startswith("-")]
        return bool(set(sub) & _GIT_MUTATING) or ("checkout" in sub and "--" in words)
    return False


def _root_forms(root: Root) -> set[str]:
    home = os.path.realpath(os.path.expanduser("~"))
    forms = {str(root.path)}
    if str(root.path).startswith(home + os.sep):
        forms.add("~" + str(root.path)[len(home):])
    return forms


def _bash_mutations(cmd: str, cwd: str, cfg: Config) -> list[tuple[Root, str]]:
    """KB locations that ``cmd`` appears to modify (best effort)."""
    try:
        segments = _segments(_lex(cmd))
    except ValueError:
        if not DESTRUCTIVE.search(cmd):
            return []
        return [(r, "") for r in cfg.roots() if any(f in cmd for f in _root_forms(r))]
    hits: list[tuple[Root, str]] = []
    for words, targets in segments:
        words = list(words)
        while words and (_ENV_ASSIGN.match(words[0]) or words[0] in _WRAPPERS):
            words.pop(0)
        for t in targets:
            if (loc := _where(t, cwd, cfg)) is not None:
                hits.append(loc)
        if not words:
            continue
        verb = os.path.basename(words[0])
        args = words[1:]
        if verb in ("cd", "pushd"):
            if args:
                cwd = os.path.abspath(os.path.join(cwd, os.path.expandvars(os.path.expanduser(args[0]))))
            continue
        if verb in _SHELLS:
            for a in args:
                if " " in a and DESTRUCTIVE.search(a):
                    hits += [(r, "") for r in cfg.roots() if any(f in a for f in _root_forms(r))]
        if not _is_mutating(verb, args):
            continue
        found = [loc for a in args if (loc := _where(a, cwd, cfg)) is not None]
        if not found and verb == "git" and (loc := _where(cwd, cwd, cfg)) is not None:
            found = [loc]
        hits += found
    return hits


def pre_bash(payload: dict, cfg: Config) -> dict | None:
    if payload.get("tool_name") != "Bash":
        return None
    cmd = (payload.get("tool_input") or {}).get("command")
    if not isinstance(cmd, str) or not cfg.roots():
        return None
    for root, rel in _bash_mutations(cmd, payload.get("cwd") or os.getcwd(), cfg):
        if not root.writable:
            return _pre("deny", f"The {root.layer} KB is read-only; refusing a mutating shell command on it.")
        if cfg.write_gate == "off":
            continue
        if rel.split("/")[0] == "_index":
            return _pre("deny", "_index/ is generated; use `kbtool reindex`.")
        if cfg.write_gate == "curator" and not is_curator(payload):
            return _pre("deny", "Mutating shell commands on a KB are gated. Delegate to the kb-curator agent.")
    return None


def _kb_change(payload: dict, cfg: Config) -> Root | None:
    if payload.get("tool_name") not in WRITE_TOOLS:
        return None
    hit = _target(payload, cfg)
    if hit is None:
        return None
    root, rel = hit
    if rel.startswith("docs/") or rel == "domains.yml":
        return root
    return None


def _render_issues(issues) -> str:
    shown = [i.render() for i in issues[:MAX_LISTED]]
    if len(issues) > MAX_LISTED:
        shown.append(f"... and {len(issues) - MAX_LISTED} more")
    return "\n".join(shown)


def post_write(payload: dict, cfg: Config) -> dict | None:
    root = _kb_change(payload, cfg)
    if root is None or not root.writable:
        return None
    build(root)
    issues = lint(cfg, (root.layer,))
    if not issues:
        return None
    return {
        "hookSpecificOutput": {
            "hookEventName": "PostToolUse",
            "additionalContext": f"KB lint after your edit (index rebuilt):\n{_render_issues(issues)}",
        }
    }


def subagent_stop(payload: dict, cfg: Config) -> dict | None:
    if not is_curator(payload) or payload.get("stop_hook_active"):
        return None
    errors = []
    for root in cfg.roots():
        if root.writable:
            errors += [i for i in lint(cfg, (root.layer,)) if i.severity == "error"]
    if not errors:
        return None
    return {
        "decision": "block",
        "reason": "KB has lint errors or a stale index; fix them (kbtool lint / reindex) before finishing:\n"
        + _render_issues(errors),
    }


def session_start(payload: dict, cfg: Config, env: dict | None = None) -> dict:
    env = os.environ if env is None else env
    for root in cfg.roots():
        if root.writable and not is_fresh(root):
            build(root)
    cmd = kbtool_command()
    env_file = env.get("CLAUDE_ENV_FILE")
    if env_file:
        with open(env_file, "a", encoding="utf-8") as fh:
            fh.write(f'export KBTOOL="{cmd}"\n')
    return {"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": bootstrap(cfg, cmd)}}


HANDLERS = {
    "pre_write": pre_write,
    "pre_bash": pre_bash,
    "post_write": post_write,
    "subagent_stop": subagent_stop,
    "session_start": session_start,
}
FAIL_CLOSED = {"pre_write", "pre_bash"}


def run(event: str, stdin_text: str, env: dict | None = None) -> tuple[int, str, str]:
    """Execute one hook; returns (exit_code, stdout, stderr)."""
    env = os.environ if env is None else env
    try:
        payload = json.loads(stdin_text) if stdin_text.strip() else {}
        if not isinstance(payload, dict):
            payload = {}
    except json.JSONDecodeError:
        payload = {}
    cfg = None
    try:
        cfg = resolve(env)
        handler = HANDLERS[event]
        out = handler(payload, cfg, env) if event == "session_start" else handler(payload, cfg)
        return 0, (json.dumps(out) if out else ""), ""
    except Exception as exc:  # noqa: BLE001 - hooks must never crash the session
        msg = f"ai-kb hook '{event}' failed: {type(exc).__name__}: {exc}"
        if event in FAIL_CLOSED:
            return 0, json.dumps(_pre("deny", msg)), ""
        if cfg is not None and cfg.strict:
            return 2, "", msg
        return 0, "", msg


def run_cli(event: str) -> int:
    code, out, err = run(event, sys.stdin.read())
    if out:
        sys.stdout.write(out)
    if err:
        sys.stderr.write(err + "\n")
    return code
