import json
import subprocess
from types import SimpleNamespace

import pytest

from kbtool import cli
from kbtool.cli import main
from tests.conftest import write_doc


@pytest.fixture
def run(kb, capsys):
    base = ["--core-dir", str(kb.core), "--personal-dir", str(kb.personal)]

    def _run(*argv, flags=True):
        rc = main((base if flags else []) + list(argv))
        cap = capsys.readouterr()
        return rc, cap.out, cap.err
    return _run


def test_doctor(run, kb):
    write_doc(kb.core, "a-doc")
    rc, out, _ = run("doctor")
    assert rc == 0 and "STALE" in out and "write-gate: curator" in out
    assert run("reindex")[0] == 0
    assert "fresh" in run("doctor")[1]
    rc, out, _ = main_noconfig()
    assert rc == 1 and "not available" in out


def main_noconfig():
    import io
    from contextlib import redirect_stdout
    for k in ("CLAUDE_KB_CORE_DIR", "CLAUDE_KB_PERSONAL_DIR"):
        import os
        os.environ.pop(k, None)
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = main(["doctor"])
    return rc, buf.getvalue(), ""


def test_reindex_variants(run, kb, capsys):
    write_doc(kb.core, "a-doc"); (kb.core / "docs" / "bad.md").write_text("junk")
    rc, out, _ = run("reindex", "--layer", "core", "--full")
    assert rc == 0 and "indexed 1 docs, 1 excluded" in out and "frontmatter" in out
    assert run("reindex")[0] == 0
    rc, _, err = run("reindex", flags=False)
    assert rc == 1 and "no KB configured" in err
    rc, _, err = main_with(["--core-dir", str(kb.core), "reindex", "--layer", "personal"], capsys)
    assert rc == 1 and "not configured" in err


def main_with(argv, capsys):
    rc = main(argv)
    cap = capsys.readouterr()
    return rc, cap.out, cap.err


def test_lint_modes(run, kb):
    write_doc(kb.core, "a-doc"); write_doc(kb.core, "b-doc")
    rc, out, _ = run("lint")
    assert rc == 1 and "stale-index" in out
    run("reindex")
    rc, out, _ = run("lint")
    assert rc == 0 and "0 errors, 2 warnings" in out
    assert run("lint", "--strict")[0] == 1
    rc, out, _ = run("lint", "--json", "--layer", "core")
    assert json.loads(out)[0]["code"] == "orphan"
    assert run("lint", flags=False)[0] == 1


def test_search_get_neighbors(run, kb):
    write_doc(kb.core, "tf-state", summary="terraform state locking", edges=[("related", "tf-basics")])
    write_doc(kb.core, "tf-basics", summary="terraform basics")
    run("reindex")
    rc, out, _ = run("search", "terraform", "locking", "--hops", "1")
    assert rc == 0 and "tf-state [core]" in out and "link  tf-basics" in out or "tf-basics" in out
    rc, out, _ = run("search", "terraform", "--json")
    assert {h["id"] for h in json.loads(out)["hits"]} == {"tf-state", "tf-basics"}
    rc, out, _ = run("search", "zzzz")
    assert rc == 1 and "no matches" in out
    assert run("search", "zzzz", "--json")[0] == 1
    rc, out, _ = run("get", "tf-state", "ghost")
    assert rc == 1 and "=== tf-state [core]" in out
    rc, out, _ = run("neighbors", "tf-state")
    assert rc == 0 and "related" in out and "tf-basics" in out
    assert run("neighbors", "ghost")[0] == 1


def test_get_prefers_personal(run, kb):
    write_doc(kb.core, "same", summary="core version")
    write_doc(kb.personal, "same", summary="personal version", overrides="same")
    run("reindex")
    assert "[personal]" in run("get", "same")[1]


def test_new(run, kb):
    rc, out, _ = run("new", "personal", "my-doc", "--title", "My Doc", "--summary", "S", "--domain", "infra")
    assert rc == 0 and (kb.personal / "docs" / "infra" / "my-doc.md").exists()
    run("reindex")
    assert run("lint", "--layer", "personal", "--strict")[0] == 0
    assert run("new", "personal", "my-doc", "--title", "t", "--summary", "s", "--domain", "infra")[0] == 1
    assert run("new", "personal", "Bad Id", "--title", "t", "--summary", "s", "--domain", "infra")[0] == 1
    assert run("new", "core", "x", "--title", "t", "--summary", "s", "--domain", "infra", flags=False)[0] == 1


def test_init_core_and_personal(tmp_path, capsys):
    core = tmp_path / "my core"
    rc = main(["init", "core", str(core), "--name", "demo", "--plugin-repo", "o/p", "--plugin-ref", "v9"])
    out = capsys.readouterr().out
    assert rc == 0 and "CLAUDE_KB_CORE_DIR" in out
    assert "name: demo" in (core / "kb.yml").read_text()
    wf = (core / ".github/workflows/kb-ci.yml").read_text()
    assert "repository: o/p" in wf and "ref: v9" in wf and "{{" not in wf
    assert (core / "_index" / "index.jsonl").exists() and not (core / "LICENSE").exists()
    (core / "README.md").write_text("custom")
    assert main(["init", "core", str(core)]) == 0
    assert "kept" in capsys.readouterr().out and (core / "README.md").read_text() == "custom"
    pers = tmp_path / "p"
    assert main(["init", "personal", str(pers)]) == 0
    assert not (pers / ".git").exists()
    assert "_index/" in (pers / ".gitignore").read_text()
    assert main(["init", "personal", "relative/dir"]) == 1


def test_init_git_opt_in(tmp_path, monkeypatch, capsys):
    pers = tmp_path / "p"
    assert main(["init", "personal", str(pers), "--git", "--remote", "git@example.com:me/kb.git"]) == 0
    assert (pers / ".git").exists()
    remote = subprocess.run(["git", "remote", "get-url", "origin"], cwd=pers, capture_output=True, text=True)
    assert remote.stdout.strip() == "git@example.com:me/kb.git"
    capsys.readouterr()
    monkeypatch.setattr(cli.shutil, "which", lambda _n: None)
    assert main(["init", "personal", str(tmp_path / "q"), "--git"]) == 0
    assert "git not found" in capsys.readouterr().err


def test_init_scaffold_validation_failure(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cli, "TEMPLATES", tmp_path / "empty-templates")
    (tmp_path / "empty-templates" / "core").mkdir(parents=True)
    assert main(["init", "core", str(tmp_path / "x")]) == 1
    assert "scaffold failed" in capsys.readouterr().err


# ------------------------------------------------------------- sync


class FakeGit:
    def __init__(self, remote="git@github.com:o/r.git", vis="private", repo=True, dirty=True, fail=None):
        self.calls, self.remote, self.vis, self.repo, self.dirty, self.fail = [], remote, vis, repo, dirty, fail

    def __call__(self, argv, **kw):
        self.calls.append(argv)
        ok = SimpleNamespace(returncode=0, stdout="", stderr="")
        if argv[0] == "gh":
            return SimpleNamespace(returncode=0 if self.vis else 1, stdout=(self.vis or "") + "\n", stderr="")
        sub = argv[1]
        if sub == "rev-parse":
            return SimpleNamespace(returncode=0 if self.repo else 1, stdout="", stderr="")
        if sub == "remote":
            return SimpleNamespace(returncode=0 if self.remote else 1, stdout=(self.remote or "") + "\n", stderr="")
        if sub == "diff":
            return SimpleNamespace(returncode=1 if self.dirty else 0, stdout="", stderr="")
        if sub == "status":
            return SimpleNamespace(returncode=0, stdout=" M x\n" if self.dirty else "", stderr="")
        if self.fail == sub:
            return SimpleNamespace(returncode=1, stdout="", stderr="bad")
        return ok


def sync_args(kb, layer="core", **kw):
    d = dict(core_dir=str(kb.core), personal_dir=str(kb.personal), layer=layer, message="m",
             allow_public=False, allow_unknown_visibility=False, dry_run=False)
    d.update(kw)
    return SimpleNamespace(**d)


def prep(kb):
    write_doc(kb.core, "a-doc"); write_doc(kb.core, "b-doc", edges=[("related", "a-doc")])
    write_doc(kb.personal, "p-doc")
    main(["--core-dir", str(kb.core), "--personal-dir", str(kb.personal), "reindex"])


def test_sync_happy_path_and_dry_run(kb, monkeypatch, capsys):
    prep(kb)
    monkeypatch.setattr(cli.shutil, "which", lambda _n: "/usr/bin/gh")
    g = FakeGit()
    assert cli.cmd_sync(sync_args(kb), run=g) == 0
    verbs = [c[1] for c in g.calls if c[0] == "git"]
    assert verbs[-4:] == ["add", "commit", "pull", "push"]
    assert "private" in capsys.readouterr().out
    g2 = FakeGit()
    assert cli.cmd_sync(sync_args(kb, dry_run=True), run=g2) == 0
    assert "dry-run" in capsys.readouterr().out and "push" not in [c[1] for c in g2.calls if c[0] == "git"]
    clean = FakeGit(dirty=False)
    assert cli.cmd_sync(sync_args(kb), run=clean) == 0
    assert "commit" not in [c[1] for c in clean.calls if c[0] == "git"]


def test_sync_refusals(kb, monkeypatch, capsys):
    prep(kb)
    monkeypatch.setattr(cli.shutil, "which", lambda _n: "/usr/bin/gh")
    assert cli.cmd_sync(sync_args(kb, layer="personal"), run=FakeGit(vis="public")) == 1
    assert "PUBLIC" in capsys.readouterr().err
    assert cli.cmd_sync(sync_args(kb, layer="personal", allow_public=True), run=FakeGit(vis="public")) == 1
    capsys.readouterr()
    assert cli.cmd_sync(sync_args(kb), run=FakeGit(vis="public")) == 1
    assert cli.cmd_sync(sync_args(kb, allow_public=True), run=FakeGit(vis="public")) == 0
    capsys.readouterr()
    assert cli.cmd_sync(sync_args(kb), run=FakeGit(vis=None)) == 1
    assert "cannot determine" in capsys.readouterr().err
    assert cli.cmd_sync(sync_args(kb, allow_unknown_visibility=True), run=FakeGit(vis=None)) == 0
    assert cli.cmd_sync(sync_args(kb), run=FakeGit(remote="git@gitlab.com:o/r.git")) == 1   # not github
    assert cli.cmd_sync(sync_args(kb), run=FakeGit(repo=False)) == 1
    assert "not a git repository" in capsys.readouterr().err
    assert cli.cmd_sync(sync_args(kb), run=FakeGit(remote=None)) == 1
    assert "no 'origin'" in capsys.readouterr().err
    assert cli.cmd_sync(sync_args(kb, core_dir=None, personal_dir=None), run=FakeGit()) == 1   # nothing configured
    monkeypatch.setattr(cli.shutil, "which", lambda _n: None)
    assert cli.cmd_sync(sync_args(kb), run=FakeGit()) == 1                                    # no gh => unknown


def test_sync_lint_and_git_failures(kb, monkeypatch, capsys):
    monkeypatch.setattr(cli.shutil, "which", lambda _n: "/usr/bin/gh")
    write_doc(kb.core, "a-doc", domains="[nope]")      # lint error, index stale
    assert cli.cmd_sync(sync_args(kb), run=FakeGit()) == 1
    assert "lint errors" in capsys.readouterr().err
    (kb.core / "docs" / "infra" / "a-doc.md").unlink()
    write_doc(kb.core, "a-doc"); write_doc(kb.core, "b-doc", edges=[("related", "a-doc")])
    main(["--core-dir", str(kb.core), "reindex"])
    capsys.readouterr()
    for step in ("add", "commit", "pull", "push"):
        assert cli.cmd_sync(sync_args(kb), run=FakeGit(fail=step)) == 1
        assert f"git {step} failed" in capsys.readouterr().err


def test_sync_commit_nothing_to_commit_tolerated(kb, monkeypatch):
    prep(kb)
    monkeypatch.setattr(cli.shutil, "which", lambda _n: "/usr/bin/gh")

    class G(FakeGit):
        def __call__(self, argv, **kw):
            if argv[:2] == ["git", "commit"]:
                return SimpleNamespace(returncode=1, stdout="nothing to commit", stderr="")
            return super().__call__(argv, **kw)
    assert cli.cmd_sync(sync_args(kb), run=G()) == 0


def test_visibility_helper(tmp_path, monkeypatch):
    monkeypatch.setattr(cli.shutil, "which", lambda _n: "/usr/bin/gh")
    assert cli.visibility(tmp_path, run=FakeGit(vis="PUBLIC")) == "public"
    assert cli.visibility(tmp_path, run=FakeGit(vis="weird")) == "unknown"


def test_real_git_sync_end_to_end(kb, tmp_path, monkeypatch, capsys):
    """Real git against a local bare remote: non-GitHub remote => unknown unless allowed."""
    prep(kb)
    bare = tmp_path / "remote.git"
    subprocess.run(["git", "init", "--bare", "-b", "main", str(bare)], check=True, capture_output=True)
    env = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com"}
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    subprocess.run(["git", "init", "-b", "main"], cwd=kb.personal, check=True, capture_output=True)
    subprocess.run(["git", "remote", "add", "origin", str(bare)], cwd=kb.personal, check=True)
    base = ["--core-dir", str(kb.core), "--personal-dir", str(kb.personal)]
    assert main(base + ["sync", "personal", "-m", "x"]) == 1
    capsys.readouterr()
    assert main(base + ["sync", "personal", "-m", "x", "--allow-unknown-visibility", "--dry-run"]) == 0
    capsys.readouterr()
    # first push has no upstream for pull --rebase; the failure must be reported, not raised
    rc = main(base + ["sync", "personal", "-m", "x", "--allow-unknown-visibility"])
    assert rc in (0, 1)
