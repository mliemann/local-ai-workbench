"""The privacy scanner must catch each kind of personal value. Values are built at run time so this file stays clean."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

SCAN = Path(__file__).resolve().parent.parent / "tools" / "privacy_scan.py"
AT, DOT = "@", "."
PLANTED = {
    "email": "reach me at jo" + AT + "mailbox" + DOT + "net",
    "phone": "call 212" + "-867-" + "5309",
    "unix home": "see /home/" + "jsmith/notes",
    "mac home": "see /Users/" + "jsmith/notes",
    "windows home": "see C:" + "\\Users\\" + "jsmith\\notes",
    "github token": "token = gh" + "p_" + "a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8",  # privacy-scan: allow
    "private key": "-----BEGIN RSA " + "PRIVATE KEY-----",
    "personal term": "built at Quillmoor" + " Analytics",
}
CLEAN = [
    "write to someone" + AT + "example" + DOT + "com",
    "call 212-555-0199",
    "C:" + "\\Users\\Public\\shared",
]


def _repo(tmp_path: Path, line: str) -> Path:
    repo = tmp_path / "r"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    (repo / "f.txt").write_text(line + "\n", encoding="utf-8")
    return repo


def _scan(repo: Path, tmp_path: Path) -> subprocess.CompletedProcess:
    terms = tmp_path / "terms.txt"
    terms.write_text("# test list\nQuillmoor Analytics\n", encoding="utf-8")
    env = {**os.environ, "PRIVACY_TERMS_FILE": str(terms)}
    return subprocess.run([sys.executable, "-I", str(SCAN), str(repo), "--require-terms"], capture_output=True,
                          text=True, env=env)


@pytest.mark.parametrize("kind", sorted(PLANTED))
def test_planted_value_is_caught_and_masked(kind, tmp_path):
    p = _scan(_repo(tmp_path, PLANTED[kind]), tmp_path)
    assert p.returncode == 1, p.stdout + p.stderr
    assert "jsmith" not in p.stdout
    if kind == "personal term":
        assert "Quillmoor" not in p.stdout + p.stderr and "line 2 of the terms list" in p.stdout


@pytest.mark.parametrize("line", CLEAN)
def test_public_test_values_pass(line, tmp_path):
    p = _scan(_repo(tmp_path, line), tmp_path)
    assert p.returncode == 0, p.stdout + p.stderr


def test_allow_comment(tmp_path):
    p = _scan(_repo(tmp_path, PLANTED["phone"] + "  # privacy-scan: allow"), tmp_path)
    assert p.returncode == 0


def test_missing_terms_list_fails_when_required(tmp_path):
    repo = _repo(tmp_path, "nothing here")
    env = {**os.environ, "PRIVACY_TERMS_FILE": str(tmp_path / "absent.txt")}
    p = subprocess.run([sys.executable, "-I", str(SCAN), str(repo), "--require-terms"], capture_output=True,
                       text=True, env=env)
    assert p.returncode == 1


def _identity_ok():
    import importlib.util
    spec = importlib.util.spec_from_file_location("privacy_scan", SCAN)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.identity_ok, mod.OWNER_NOREPLY


def test_owner_noreply_address_is_accepted_under_any_name():
    ok, owner = _identity_ok()
    assert ok(f"Display Name <{owner}>")                      # a merge or revert made with GitHub's buttons
    assert ok(f"Display Name <{owner}>", committer=True)


def test_other_identities_still_need_the_username():
    ok, owner = _identity_ok()
    user_id = owner.split("+")[0]
    other = f"{int(user_id) + 1}+someone" + "@users.noreply.github.com"
    assert ok(f"someone <{other}>")
    assert not ok(f"Display Name <{other}>")                  # someone else's no-reply under a display name
    assert not ok("Display Name <dn" + "@" + "mailbox.net>")  # a real address never passes
    assert not ok(f"Display Name <x{owner}>")                 # not the exact address
