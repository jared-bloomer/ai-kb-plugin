import json

from kbtool import hooks
from kbtool.indexer import build, is_fresh
from tests.conftest import doc_text, write_doc


def pre(out):
    return out["hookSpecificOutput"]["permissionDecision"] if out else None


def payload(tool, path, agent=None, **ti):
    p = {"tool_name": tool, "tool_input": {"file_path": str(path), **ti}}
    if agent:
        p["agent_type"] = agent
    return p


def test_outside_kb_and_non_write_tools_allowed(kb, tmp_path):
    cfg = kb.cfg()
    assert hooks.pre_write(payload("Write", tmp_path / "x.md", content="x"), cfg) is None
    assert hooks.pre_write({"tool_name": "Read"}, cfg) is None
    assert hooks.pre_write({"tool_name": "Write", "tool_input": {}}, cfg) is None
    rel = hooks.pre_write({"tool_name": "Write", "cwd": str(kb.core), "tool_input": {"file_path": "docs/x.txt", "content": "x"}}, cfg)
    assert pre(rel) == "deny"  # relative path resolved against cwd, main agent gated


def test_curator_gate(kb):
    cfg = kb.cfg()
    target = kb.core / "docs" / "infra" / "new.md"
    good = doc_text("new")
    assert pre(hooks.pre_write(payload("Write", target, content=good), cfg)) == "deny"
    assert hooks.pre_write(payload("Write", target, "kb-curator", content=good), cfg) is None
    assert hooks.pre_write(payload("Write", target, "ai-kb:kb-curator", content=good), cfg) is None
    assert pre(hooks.pre_write(payload("Write", target, "other-agent", content=good), cfg)) == "deny"
    validate = kb.cfg(CLAUDE_KB_WRITE_GATE="validate")
    assert hooks.pre_write(payload("Write", target, content=good), validate) is None


def test_content_validation(kb):
    cfg = kb.cfg()
    t = kb.core / "docs" / "infra" / "new.md"
    for bad in ("no frontmatter", doc_text("Bad_ID"), "---\nid: x\n" + "a: b\n" * 250 + "---\n",
                doc_text("ok-id", body="AKIAABCDEFGHIJKLMNOP\n"), "---\nid: [unterminated\n---\n"):
        assert pre(hooks.pre_write(payload("Write", t, "kb-curator", content=bad), cfg)) == "deny"
    assert hooks.pre_write(payload("Write", t, "kb-curator", content=5), cfg) is None
    # non-md files in docs are allowed for the curator
    assert hooks.pre_write(payload("Write", kb.core / "docs" / ".gitkeep", "kb-curator", content=""), cfg) is None


def test_edit_and_multiedit_simulation(kb):
    cfg = kb.cfg()
    f = write_doc(kb.core, "a-doc")
    ok = payload("Edit", f, "kb-curator", old_string="Body.", new_string="New body.")
    assert hooks.pre_write(ok, cfg) is None
    bad = payload("Edit", f, "kb-curator", old_string="status: stable", new_string="status: bogus")
    assert pre(hooks.pre_write(bad, cfg)) == "deny"
    multi = {"tool_name": "MultiEdit", "agent_type": "kb-curator",
             "tool_input": {"file_path": str(f), "edits": [
                 {"old_string": "Body.", "new_string": "X."},
                 {"old_string": "type: concept", "new_string": "type: nope", "replace_all": True}]}}
    assert pre(hooks.pre_write(multi, cfg)) == "deny"
    missing = payload("Edit", f, "kb-curator", old_string="not present", new_string="x")
    assert hooks.pre_write(missing, cfg) is None
    nofile = payload("Edit", kb.core / "docs" / "infra" / "none.md", "kb-curator", old_string="a", new_string="b")
    assert hooks.pre_write(nofile, cfg) is None
    badedit = payload("Edit", f, "kb-curator", old_string=None, new_string="b")
    assert hooks.pre_write(badedit, cfg) is None


def test_protected_paths_and_readonly(kb):
    cfg = kb.cfg()
    assert pre(hooks.pre_write(payload("Write", kb.core / "_index" / "index.jsonl", "kb-curator", content="x"), cfg)) == "deny"
    assert pre(hooks.pre_write(payload("Write", kb.core / "kb.yml", "kb-curator", content="x"), cfg)) == "ask"
    assert pre(hooks.pre_write(payload("Write", kb.core / "domains.yml", content="x"), cfg)) == "ask"
    assert hooks.pre_write(payload("Write", kb.core / "README.md", content="x"), cfg) is None
    ro = kb.cfg(CLAUDE_KB_CORE_WRITABLE="0")
    assert pre(hooks.pre_write(payload("Write", kb.core / "README.md", "kb-curator", content="x"), ro)) == "deny"
    off = kb.cfg(CLAUDE_KB_WRITE_GATE="off")
    assert hooks.pre_write(payload("Write", kb.core / "_index" / "i", content="x"), off) is None
    off_ro = kb.cfg(CLAUDE_KB_WRITE_GATE="off", CLAUDE_KB_CORE_WRITABLE="0")
    assert pre(hooks.pre_write(payload("Write", kb.core / "docs" / "x.md", content="x"), off_ro)) == "deny"


def bash(cmd, agent=None):
    p = {"tool_name": "Bash", "tool_input": {"command": cmd}}
    if agent:
        p["agent_type"] = agent
    return p


def test_bash_gate(kb):
    cfg = kb.cfg()
    c = str(kb.core)
    assert hooks.pre_bash({"tool_name": "Read"}, cfg) is None
    assert hooks.pre_bash({"tool_name": "Bash", "tool_input": {}}, cfg) is None
    assert hooks.pre_bash(bash(f"ls {c}"), cfg) is None
    assert hooks.pre_bash(bash("rm -rf /tmp/other"), cfg) is None
    assert pre(hooks.pre_bash(bash(f"rm {c}/docs/infra/a.md"), cfg)) == "deny"
    assert pre(hooks.pre_bash(bash(f"echo hi > {c}/docs/x.md"), cfg)) == "deny"
    assert pre(hooks.pre_bash(bash(f"sed -i s/a/b/ {c}/docs/x.md"), cfg)) == "deny"
    assert pre(hooks.pre_bash(bash(f"rm -r {c}/_index", "kb-curator"), cfg)) == "deny"
    assert hooks.pre_bash(bash(f"mv {c}/docs/a.md {c}/docs/b.md", "kb-curator"), cfg) is None
    ro = kb.cfg(CLAUDE_KB_CORE_WRITABLE="0")
    assert pre(hooks.pre_bash(bash(f"mv {c}/a {c}/b", "kb-curator"), ro)) == "deny"
    off = kb.cfg(CLAUDE_KB_WRITE_GATE="off")
    assert hooks.pre_bash(bash(f"rm {c}/a"), off) is None
    validate = kb.cfg(CLAUDE_KB_WRITE_GATE="validate")
    assert hooks.pre_bash(bash(f"rm {c}/a"), validate) is None


def test_bash_gate_home_relative_form(kb, monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    cfg = kb.cfg()
    assert pre(hooks.pre_bash(bash("rm ~/core/docs/x.md"), cfg)) == "deny"
    assert hooks.pre_bash(bash("cat ~/core/docs/x.md"), cfg) is None


def test_bash_gate_no_false_positives(kb):
    cfg = kb.cfg()
    c = str(kb.core)
    allowed = [
        f"CLAUDE_KB_CORE_DIR={c} python3 /x/bin/kbtool doctor 2>/dev/null",
        f"export CLAUDE_KB_CORE_DIR={c}; python3 /x/bin/kbtool doctor 2>&1 | head -3",
        f"cat {c}/docs/a.md > /tmp/out.txt",
        f"echo hi > /dev/null && ls {c}",
        f"git -C {c} status --short",
        f"git -C {c} log --oneline",
        f"sed s/a/b/ {c}/docs/a.md",
        f"grep -rn foo {c}/docs 2>/dev/null | wc -l",
        f"rm /tmp/scratch-file && ls {c}",
        f"python3 /x/bin/kbtool --core-dir {c} reindex",
        "cat <<'EOF'\nrm -rf nothing\nEOF",
        f"rm {c}-plugin/scratch",   # sibling directory sharing a name prefix
    ]
    for cmd in allowed:
        assert hooks.pre_bash(bash(cmd), cfg) is None, cmd


def test_bash_gate_catches_variants(kb):
    cfg = kb.cfg()
    c = str(kb.core)
    denied = [
        f"cd {c} && rm docs/a.md",
        f"cd {c}; git clean -fd",
        f"echo x >> {c}/docs/a.md",
        f"echo x 2> {c}/docs/a.md",
        f"echo x &> {c}/docs/a.md",
        f"cat f | tee {c}/docs/a.md",
        f"ls\nrm {c}/docs/a.md",
        f"sudo rm -rf {c}/docs",
        f"FOO=1 rm {c}/docs/a.md",
        f"git -C {c} reset --hard",
        f"perl -pi -e s/a/b/ {c}/docs/a.md",
        f"cp /tmp/x {c}/docs/a.md",
        f"bash -c 'rm {c}/docs/a.md'",
        f"ls && echo x > {c}/docs/b.md",
    ]
    for cmd in denied:
        assert pre(hooks.pre_bash(bash(cmd), cfg)) == "deny", cmd
    cwd_case = {"tool_name": "Bash", "cwd": c, "tool_input": {"command": "git clean -fd"}}
    assert pre(hooks.pre_bash(cwd_case, cfg)) == "deny"
    rel = {"tool_name": "Bash", "cwd": c, "tool_input": {"command": "rm docs/a.md"}}
    assert pre(hooks.pre_bash(rel, cfg)) == "deny"
    elsewhere = {"tool_name": "Bash", "cwd": "/tmp", "tool_input": {"command": "rm docs/a.md"}}
    assert hooks.pre_bash(elsewhere, cfg) is None
    opt = bash(f"rm --one-file-system --dir={c}/docs")
    assert pre(hooks.pre_bash(opt, cfg)) == "deny"
    assert hooks.pre_bash(bash(f"cd /tmp && rm x; ls {c}"), cfg) is None
    assert hooks.pre_bash(bash("cd"), cfg) is None
    assert pre(hooks.pre_bash(bash(f"cd ../.. && rm {c}/x"), cfg)) == "deny"


def test_bash_gate_unparseable_falls_back_conservatively(kb):
    cfg = kb.cfg()
    c = str(kb.core)
    assert pre(hooks.pre_bash(bash(f"rm {c}/docs/a.md 'unterminated"), cfg)) == "deny"
    assert hooks.pre_bash(bash(f"ls {c} 'unterminated"), cfg) is None
    assert hooks.pre_bash(bash("rm /tmp/x 'unterminated"), cfg) is None


def test_bash_gate_curator_allowed_variants(kb):
    cfg = kb.cfg()
    c = str(kb.core)
    assert hooks.pre_bash(bash(f"mkdir -p {c}/docs/new && touch {c}/docs/new/.gitkeep", "kb-curator"), cfg) is None
    assert pre(hooks.pre_bash(bash(f"echo x > {c}/_index/index.jsonl", "kb-curator"), cfg)) == "deny"


def test_post_write_reindexes_and_reports(kb):
    cfg = kb.cfg()
    f = write_doc(kb.core, "a-doc", domains="[nope]")
    out = hooks.post_write(payload("Write", f), cfg)
    assert "unknown-domain" in out["hookSpecificOutput"]["additionalContext"]
    assert is_fresh(cfg.core)
    g = write_doc(kb.core, "b-doc", edges=[("related", "a-doc")])
    write_doc(kb.core, "a-doc", edges=[("related", "b-doc")])
    assert hooks.post_write(payload("Write", g), cfg) is None
    assert hooks.post_write(payload("Write", kb.core / "README.md"), cfg) is None
    assert hooks.post_write({"tool_name": "Read"}, cfg) is None
    assert hooks.post_write(payload("Write", kb.core.parent / "x.md"), cfg) is None
    ro = kb.cfg(CLAUDE_KB_CORE_WRITABLE="0")
    assert hooks.post_write(payload("Write", g), ro) is None
    many = kb.core / "docs" / "infra"
    for i in range(15):
        (many / f"d{i}.md").write_text(doc_text(f"d{i}", domains="[nope]"))
    text = hooks.post_write(payload("Write", g), cfg)["hookSpecificOutput"]["additionalContext"]
    assert "more" in text


def test_subagent_stop(kb):
    cfg = kb.cfg()
    write_doc(kb.core, "a-doc", domains="[nope]")
    assert hooks.subagent_stop({"agent_type": "other"}, cfg) is None
    assert hooks.subagent_stop({"agent_type": "kb-curator", "stop_hook_active": True}, cfg) is None
    out = hooks.subagent_stop({"agent_type": "ai-kb:kb-curator"}, cfg)
    assert out["decision"] == "block" and "unknown-domain" in out["reason"]
    (kb.core / "docs" / "infra" / "a-doc.md").unlink()
    for r in cfg.roots():
        build(r)
    assert hooks.subagent_stop({"agent_type": "kb-curator"}, cfg) is None
    ro = kb.cfg(CLAUDE_KB_CORE_WRITABLE="0", CLAUDE_KB_PERSONAL_DIR="")
    assert hooks.subagent_stop({"agent_type": "kb-curator"}, ro) is None


def test_session_start(kb, tmp_path):
    write_doc(kb.personal, "about-me", load="always", body="I am Jared.\n")
    cfg = kb.cfg()
    envf = tmp_path / "envfile"
    out = hooks.session_start({}, cfg, {"CLAUDE_ENV_FILE": str(envf)})
    ctx = out["hookSpecificOutput"]["additionalContext"]
    assert "KBTOOL:" in ctx and "I am Jared." in ctx and "kb-librarian" in ctx
    assert envf.read_text().startswith("export KBTOOL=")
    assert is_fresh(cfg.personal)
    ro = kb.cfg(CLAUDE_KB_CORE_WRITABLE="0")
    write_doc(kb.core, "c-doc")
    hooks.session_start({}, ro, {})
    assert not is_fresh(ro.core)   # read-only core is never rebuilt


def run(event, payload, env):
    return hooks.run(event, json.dumps(payload), env)


def test_run_dispatch_and_failure_modes(kb, monkeypatch):
    code, out, err = run("session_start", {}, kb.env)
    assert code == 0 and "additionalContext" in out and err == ""
    code, out, _ = run("pre_bash", bash("ls"), kb.env)
    assert (code, out) == (0, "")
    assert hooks.run("pre_write", "not json", kb.env)[:2] == (0, "")
    assert hooks.run("pre_write", "[1]", kb.env)[:2] == (0, "")
    assert hooks.run("pre_write", "", kb.env)[:2] == (0, "")

    def boom(*a, **k):
        raise RuntimeError("boom")
    monkeypatch.setitem(hooks.HANDLERS, "pre_write", boom)
    monkeypatch.setitem(hooks.HANDLERS, "post_write", boom)
    code, out, _ = run("pre_write", {}, kb.env)
    assert pre(json.loads(out)) == "deny" and "boom" in out          # fail closed
    code, out, err = run("post_write", {}, kb.env)
    assert (code, out) == (0, "") and "boom" in err                  # fail open
    code, out, err = run("post_write", {}, {**kb.env, "CLAUDE_KB_STRICT": "1"})
    assert code == 2 and "boom" in err                               # strict


def test_run_cli(kb, monkeypatch, capsys):
    import io
    for k, v in kb.env.items():
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("CLAUDE_ENV_FILE", raising=False)
    monkeypatch.setattr("sys.stdin", io.StringIO("{}"))
    assert hooks.run_cli("session_start") == 0
    assert "additionalContext" in capsys.readouterr().out
    monkeypatch.setattr(hooks, "run", lambda *a, **k: (0, "", "warn"))
    assert hooks.run_cli("x") == 0
    assert "warn" in capsys.readouterr().err


def test_hook_script_entrypoint(kb):
    import subprocess
    import sys
    from pathlib import Path
    script = Path(hooks.__file__).parent.parent / "hooks" / "scripts" / "kbhook.py"
    r = subprocess.run([sys.executable, str(script), "bogus"], capture_output=True, text=True)
    assert r.returncode == 0 and "usage" in r.stderr
    r = subprocess.run([sys.executable, str(script), "session_start"], input="{}", capture_output=True, text=True,
                       env={**kb.env, "PATH": "/usr/bin:/bin"})
    assert r.returncode == 0 and "KBTOOL" in r.stdout
