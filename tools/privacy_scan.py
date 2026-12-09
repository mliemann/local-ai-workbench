#!/usr/bin/env python3
"""
Privacy scan: nothing personal or secret goes into git.

This repository holds general code only. Everything personal (profile, resumes, settings,
the owner's name, employer, contacts, figures) lives in the user's own folder and is never
committed. This scan enforces that before every commit (tools/install-git-hooks.sh) and
inside the test suite.

It flags, in the files git would commit:
  - secrets: API keys and tokens in common formats, private keys, long random strings
  - contact details that look real: email addresses outside the reserved example domains,
    phone numbers outside the fictional 555 range, card numbers, SSNs, home-folder paths
  - the owner's personal terms: one per line in a list kept OUTSIDE the repo (names, employer,
    colleagues, places, figures). Location: the file named by PRIVACY_TERMS_FILE, else
    ~/.config/privacy-guard/privacy-terms.txt (Linux, macOS) or %LOCALAPPDATA%/privacy-guard/privacy-terms.txt
    (Windows).

Usage:
    python3 tools/privacy_scan.py                   # files git tracks or would add
    python3 tools/privacy_scan.py --staged          # what is staged for the next commit (the hook)
    python3 tools/privacy_scan.py --history         # every file in every commit (each distinct content read once), every
                                                    # commit's message, and who made each commit
    python3 tools/privacy_scan.py --message FILE    # a commit message about to be made (the commit-msg hook)
    python3 tools/privacy_scan.py --range "A..B"    # only those commits (git rev-list's words): what each changed, its
                                                    # message and who made it (the pre-push hook, and GitHub's check)
    python3 tools/privacy_scan.py --require-terms   # fail if the personal terms list is missing

Every scan ends by naming the terms list it used: how many terms and a fingerprint (a hash of the terms, never the
terms), the same wherever the list is the same. Copies of the list on different machines can be compared by
fingerprint without showing either.

A line that must contain such a value on purpose (a public test number, say) ends with the
comment `privacy-scan: allow`. Exit code 1 when anything is found. Matches are printed masked, and a personal
term never at all: only which line of the list it is (the check also runs on GitHub, whose logs keep it).
Standard library only.
"""
import argparse
import hashlib
import math
import os
import re
import shlex
import subprocess
import sys
import threading
from collections import Counter
from pathlib import Path

DEFAULT_TERMS = (Path(os.environ["LOCALAPPDATA"]) / "privacy-guard" / "privacy-terms.txt" if os.environ.get("LOCALAPPDATA")
                 else Path.home() / ".config" / "privacy-guard" / "privacy-terms.txt")
SKIP_SUFFIXES = (".lock", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".avif", ".pdf", ".ico", ".icns", ".zip",
                 ".woff", ".woff2", ".ttf", ".otf")
ALLOW = "privacy-scan: allow"

SECRETS = [
    ("AWS key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("GitHub token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_\w{20,})")),
    ("Slack token", re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}")),
    ("API key (sk-)", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}")),
    ("Google API key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("private key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("JWT", re.compile(r"\beyJ[\w-]{10,}\.eyJ[\w-]{10,}")),
]
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@((?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,})\b")
SAFE_EMAIL_DOMAINS = re.compile(r"(?:^|\.)(?:example\.(?:com|org|net)|example|test|invalid|localhost|"
                                r"users\.noreply\.github\.com|anthropic\.com)$", re.I)
ASSET_SCALE = re.compile(r"^[1-9]x\.(?:png|jpe?g|gif|svg|pdf|heic|webp|tiff?)$", re.I)   # icon_16x16@2x.png is a file
PHONE = re.compile(r"(?<![\w.-])\(?\b(\d{3})\)?[-. ]?(\d{3})[-. ](\d{4})\b(?![\w-])")
SSN = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
CARD = re.compile(r"\b(?:\d[ -]?){13,19}\b")
HOME_PATH = re.compile(r"(?:/Users|/home|\b[A-Za-z]:[\\/]+Users)[\\/]+"
                       r"(?!claude\b|runner\b|user\b|you\b|public\b|default\b|<)[a-z][a-z0-9._-]+", re.I)
UUID_OR_URL = re.compile(r"[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}|https?://\S+")
TOKENISH = re.compile(r"""["'=:]\s*([A-Za-z0-9+/_\-]{32,})""")
PUBLIC_TEST_VALUES = {"123-45-6789", "4111111111111111", "4242424242424242", "5555555555554444"}
# Who may make a commit: GitHub's no-reply identity (its name the username in its address); as committer only, also
# Claude's own and GitHub's generic one, which GitHub records on every merge made on the web or through its API (the
# author of such a merge must still be the no-reply identity). A machine's default identity often carries the owner's
# real name and address.
GITHUB_IDENTITY = re.compile(r"([A-Za-z0-9-]+) <\d+\+([A-Za-z0-9-]+)@users\.noreply\.github\.com>")
CLAUDE_COMMITTER = "Claude <noreply@anthropic.com>"
GITHUB_MERGE_COMMITTER = "GitHub <noreply@github.com>"  # privacy-scan: allow
COMMITTER_ONLY = {CLAUDE_COMMITTER, GITHUB_MERGE_COMMITTER}
# The owner's exact GitHub no-reply address is accepted under any name: merges and reverts made with GitHub's buttons
# carry the account's display name with this address (the owner's decision, Dec 9 2026). Any other address still needs
# the username as its name.
OWNER_NOREPLY = "77688451+mliemann@users.noreply.github.com"  # privacy-scan: allow


def luhn_ok(digits: str) -> bool:
    total = 0
    for i, ch in enumerate(reversed(digits)):
        d = int(ch) * (2 if i % 2 else 1)
        total += d - 9 if d > 9 else d
    return total % 10 == 0


def entropy(s: str) -> float:
    counts = Counter(s)
    return -sum(n / len(s) * math.log2(n / len(s)) for n in counts.values())


def mask(s: str) -> str:
    return s if len(s) <= 4 else s[:2] + "*" * min(len(s) - 4, 12) + s[-2:]


def terms_path() -> Path:
    """The personal terms list: PRIVACY_TERMS_FILE, else the per-user default (missing in a fresh clone)."""
    return Path(os.environ.get("PRIVACY_TERMS_FILE") or DEFAULT_TERMS).expanduser()


def listed(path: Path) -> list[tuple[int, str]]:
    """(its line in the list, the term) for each term: blank lines and # comments left out."""
    lines = enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
    return [(n, line.strip()) for n, line in lines if line.strip() and not line.strip().startswith("#")]


def fingerprint(path: Path) -> str:
    """How many terms the list has and a hash of them, alike however the list is ordered, cased or commented (matches
    ignore case), so two copies can be compared without showing either."""
    terms = sorted({term.casefold() for _, term in listed(path)})
    return (f"terms list: {len(terms)} term{'s' if len(terms) != 1 else ''}, "
            f"fingerprint {hashlib.sha256(chr(10).join(terms).encode()).hexdigest()[:12]}")


def load_terms(path: Path) -> list[tuple[str, re.Pattern]]:
    """(how a match is shown: the term's line in the list, never the term, and its pattern) for each term."""
    return [(f"line {n} of the terms list", re.compile((r"\b" if term[0].isalnum() else "") + re.escape(term)
                                                       + (r"\b" if term[-1].isalnum() else ""), re.I))
            for n, term in listed(path)]


def scan_text(name: str, text: str, terms) -> list[tuple[str, int, str, str]]:
    found = []
    for n, line in enumerate(text.splitlines(), 1):
        if ALLOW in line:
            continue
        for what, pattern in SECRETS:
            for m in pattern.finditer(line):
                found.append((name, n, what, mask(m.group(0))))
        for m in EMAIL.finditer(line):
            domain = m.group(1).rstrip(".")
            if not (SAFE_EMAIL_DOMAINS.search(domain) or ASSET_SCALE.match(domain)):
                found.append((name, n, "email address", mask(m.group(0))))
        for m in PHONE.finditer(line):
            if m.group(2) != "555":
                found.append((name, n, "phone number", mask(m.group(0))))
        for m in SSN.finditer(line):
            if m.group(0) not in PUBLIC_TEST_VALUES:
                found.append((name, n, "SSN-like number", mask(m.group(0))))
        ids = [m.span() for m in UUID_OR_URL.finditer(line)]          # ids and links aren't card numbers
        for m in CARD.finditer(line):
            if any(a <= m.start() < b for a, b in ids):
                continue
            digits = re.sub(r"\D", "", m.group(0))
            if 13 <= len(digits) <= 19 and luhn_ok(digits) and digits not in PUBLIC_TEST_VALUES:
                found.append((name, n, "card-like number", mask(digits)))
        for m in HOME_PATH.finditer(line):
            found.append((name, n, "home-folder path", m.group(0)[:7] + "..."))
        for m in TOKENISH.finditer(line):
            tok = m.group(1)
            if entropy(tok) > 4.3 and not re.search(r"sha256|hash|integrity|https?://|\.whl|\.tar\.gz|/", line, re.I) \
                    and not re.fullmatch(r"[0-9a-f]+", tok):
                found.append((name, n, f"random-looking string (entropy {entropy(tok):.1f})", mask(tok)))
        for shown, pattern in terms:
            if pattern.search(line):
                found.append((name, n, "personal term", shown))
    return found


def git(repo: Path, *args: str) -> str:
    # Decode leniently: a binary file staged under a suffix not in SKIP_SUFFIXES must not crash the hook.
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, encoding="utf-8", errors="replace",
                          check=True).stdout


def changed(repo: Path, commit: str):
    """(blob, path) for each file a commit adds or changes (against each parent of a merge; all of a first commit)."""
    tokens = iter(git(repo, "diff-tree", "-r", "-z", "--no-commit-id", "--root", "-m", "--diff-filter=ACMR",
                      commit).split("\0"))
    for meta in tokens:
        if meta.startswith(":"):
            path = next(tokens)
            if meta.split()[4][0] in "RC":                      # a rename or copy names both paths: the new one counts
                path = next(tokens)
            yield meta.split()[3], path


def targets(repo: Path, mode: str, revs: list[str] = ()):
    """(display name, text) for every file the chosen mode covers."""
    if mode in ("history", "range"):                            # each distinct content once, named where it shows
        first = {}
        for commit in git(repo, "rev-list", *revs).split():
            if mode == "range":
                pairs = changed(repo, commit)
            else:
                pairs = ((e.split("\t", 1)[0].split()[2], e.split("\t", 1)[1])
                         for e in filter(None, git(repo, "ls-tree", "-r", "-z", commit).split("\0"))
                         if e.split()[1] == "blob")
            for sha, path in pairs:
                if not path.endswith(SKIP_SUFFIXES):
                    first.setdefault(sha, f"{commit[:8]}:{path}")
        yield from zip(first.values(), blobs(repo, list(first)))
        return
    if mode == "staged":
        paths = git(repo, "diff", "--cached", "--name-only", "--diff-filter=ACMR").splitlines()
        for path in paths:
            if not path.endswith(SKIP_SUFFIXES):
                yield path, git(repo, "show", f":{path}")
        return
    try:
        paths = git(repo, "ls-files", "--cached", "--others", "--exclude-standard").splitlines()
    except (OSError, subprocess.CalledProcessError):            # not a git checkout (e.g. a copied folder)
        paths = _walk(repo)
    for path in paths:
        file = repo / path
        if file.is_file() and not path.endswith(SKIP_SUFFIXES):
            yield path, file.read_text(encoding="utf-8", errors="replace")


def blobs(repo: Path, shas: list[str]):
    """Each blob's text, read through one `git cat-file --batch` rather than a process per file."""
    proc = subprocess.Popen(["git", "-C", str(repo), "cat-file", "--batch"], stdin=subprocess.PIPE, stdout=subprocess.PIPE)

    def ask():
        proc.stdin.write("".join(f"{sha}\n" for sha in shas).encode())
        proc.stdin.close()

    threading.Thread(target=ask, daemon=True).start()
    for _ in shas:
        size = int(proc.stdout.readline().split()[2])                  # "<sha> blob <size>", then the bytes and a newline
        yield proc.stdout.read(size).decode("utf-8", errors="replace")
        proc.stdout.read(1)
    proc.wait()


def identity_ok(who: str, committer: bool = False) -> bool:
    if who.endswith(f" <{OWNER_NOREPLY}>") and "<" not in who[:-len(OWNER_NOREPLY) - 2]:
        return True
    m = GITHUB_IDENTITY.fullmatch(who)
    return bool(m and m[1].lower() == m[2].lower()) or (committer and who in COMMITTER_ONLY)


def identities(repo: Path, mode: str, revs: list[str] = ()):
    """(display name, "Name <address>", is committer) for who made each commit: every commit's author and committer
    (--history, --range), or who the next commit will be made as (--staged, as git itself would fill them in)."""
    if mode in ("history", "range"):
        for line in git(repo, "log", *revs, "--format=%H%x1f%an <%ae>%x1f%cn <%ce>").splitlines():
            commit, author, committer = line.split("\x1f")
            yield f"{commit[:8]}:(author)", author, False
            yield f"{commit[:8]}:(committer)", committer, True
    elif mode == "staged":
        for var, committer in (("GIT_AUTHOR_IDENT", False), ("GIT_COMMITTER_IDENT", True)):
            try:
                ident = git(repo, "var", var).strip()
            except subprocess.CalledProcessError:
                ident = ""      # git has no one to commit as (a fresh clone or runner): refused, and said plainly
            yield f"(next commit's {'committer' if committer else 'author'})", ident[:ident.rfind(">") + 1], committer


def messages(repo: Path, mode: str, revs: list[str] = ()):
    """(name, text) for each commit's message (--history, --range): release notes are built from them."""
    if mode in ("history", "range"):
        for chunk in git(repo, "log", *revs, "--format=%H%x1f%B%x1e").split("\x1e"):
            sha, _, body = chunk.strip("\n").partition("\x1f")
            if sha:
                yield f"{sha[:8]}:(message)", body


def _walk(repo: Path) -> list[str]:
    """Every file under repo except what .gitignore lists (simple names and globs) and git's own folder."""
    import fnmatch
    ignore = [".git", "__pycache__", ".venv"]
    gi = repo / ".gitignore"
    if gi.is_file():
        ignore += [line.strip().rstrip("/") for line in gi.read_text().splitlines() if line.strip() and not line.startswith("#")]
    out = []
    for path in sorted(repo.rglob("*")):
        rel = path.relative_to(repo)
        if path.is_file() and not any(fnmatch.fnmatch(part, pat) or fnmatch.fnmatch(str(rel), pat)
                                      for pat in ignore for part in rel.parts):
            out.append(str(rel))
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="Block personal data and secrets from git.")
    ap.add_argument("repo", nargs="?", default=str(Path(__file__).resolve().parent.parent))
    group = ap.add_mutually_exclusive_group()
    group.add_argument("--staged", action="store_true", help="scan what is staged (the pre-commit hook)")
    group.add_argument("--history", action="store_true", help="scan every file and message in every commit")
    group.add_argument("--message", metavar="FILE", help="scan a commit message about to be made (the commit-msg hook)")
    group.add_argument("--range", metavar="REVS", help="scan only these commits, in git rev-list's words (\"A..B\")")
    ap.add_argument("--require-terms", action="store_true", help="fail if the personal terms list is missing")
    a = ap.parse_args()
    repo = Path(a.repo).resolve()
    terms_file = terms_path()
    terms = load_terms(terms_file) if terms_file.is_file() else []
    used = f" ({fingerprint(terms_file)})" if terms else ""
    if not terms:
        print(f"privacy scan: no personal terms list at {terms_file}; only the general checks ran.", file=sys.stderr)
        if a.require_terms:
            return 1
    if a.message:                                                # git's own comment lines never reach the commit
        text = "\n".join(line for line in Path(a.message).read_text().splitlines() if not line.startswith("#"))
        found = scan_text("(commit message)", text, terms)
        for name, line, what, sample in found:
            print(f"{name}:{line}: {what}: {sample}")
        print(f"privacy scan: the commit message, {len(found)} findings{used}" + ("" if not found else
              ". Take it out of the message and commit again."), file=sys.stderr)
        return 1 if found else 0
    mode = "staged" if a.staged else "history" if a.history else "range" if a.range else "files"
    revs = ["--all"] if a.history else shlex.split(a.range) if a.range else []
    found, count, said = [], 0, 0
    for name, text in targets(repo, mode, revs):
        count += 1
        found += scan_text(name, text, terms)
    for name, text in messages(repo, mode, revs):
        said += 1
        found += scan_text(name, text, terms)
    found += [(name, 0, "commit identity that isn't GitHub's no-reply one",
               mask(who) if who else "none set (git config user.name and user.email)")
              for name, who, committer in identities(repo, mode, revs) if not identity_ok(who, committer)]
    for name, line, what, sample in found:
        print(f"{name}:{line}: {what}: {sample}")
    print(f"privacy scan: {count} files, " + (f"{said} commit messages, " if said else "") + f"{len(found)} findings{used}"
          + ("" if not found else
          ". Move personal values to your own folder (or the example persona) and scan again."), file=sys.stderr)
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
