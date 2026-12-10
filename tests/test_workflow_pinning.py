"""Every GitHub Action must be pinned to a full commit SHA with a semantic-version comment."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
USES = re.compile(r"^\s*(?:-\s*)?uses:\s*(?P<ref>\S+)(?P<rest>.*)$")
PINNED = re.compile(r"^[\w.-]+/[\w./-]+@[0-9a-f]{40}$")
SEMVER_COMMENT = re.compile(r"^\s+#\s*v\d+\.\d+\.\d+\s*$")


def workflow_files():
    files = list((ROOT / ".github" / "workflows").glob("*.yml"))
    files += list((ROOT / "templates").rglob("workflows/*.yml"))
    return sorted(files)


def test_workflows_exist():
    assert len(workflow_files()) >= 2


def test_all_actions_pinned_to_sha_with_semver_comment():
    problems = []
    for f in workflow_files():
        for no, line in enumerate(f.read_text().splitlines(), 1):
            m = USES.match(line)
            if not m or m["ref"].startswith("./"):
                continue
            where = f"{f.relative_to(ROOT)}:{no}"
            if not PINNED.match(m["ref"]):
                problems.append(f"{where}: not pinned to a 40-char commit SHA: {m['ref']}")
            elif not SEMVER_COMMENT.match(m["rest"]):
                problems.append(f"{where}: missing '# vX.Y.Z' comment after the SHA")
    assert not problems, "\n".join(problems)
