#!/usr/bin/env python3
"""Install this clone's privacy hooks: pre-commit, commit-msg and pre-push all run tools/privacy_scan.py.

Run once per clone, with the Python you want the hooks to use:
    python tools/install_git_hooks.py

Works on Windows (Git for Windows runs hooks with its own sh), Linux and macOS. The hooks call the
interpreter that ran this installer by its full path, so a missing `python3` alias does not matter.
The hooks need your personal terms list (see tools/privacy_scan.py), kept outside the repo.
"""
import stat
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PY = Path(sys.executable).as_posix()

HOOKS = {
    "pre-commit": f"""#!/bin/sh
# Installed by tools/install_git_hooks.py: refuse commits that contain personal data or secrets.
exec "{PY}" -I "$(git rev-parse --show-toplevel)/tools/privacy_scan.py" --staged --require-terms
""",
    "commit-msg": f"""#!/bin/sh
# Installed by tools/install_git_hooks.py: refuse a commit message that holds personal data or a secret.
exec "{PY}" -I "$(git rev-parse --show-toplevel)/tools/privacy_scan.py" --message "$1" --require-terms
""",
    "pre-push": f"""#!/bin/sh
# Installed by tools/install_git_hooks.py: refuse a push whose commits hold personal data or secrets.
zero=0000000000000000000000000000000000000000
while read -r _ local_sha _ remote_sha; do
  [ "$local_sha" = "$zero" ] && continue
  if [ "$remote_sha" = "$zero" ] || ! git cat-file -e "$remote_sha^{{commit}}" 2>/dev/null; then
    revs="$local_sha --not --remotes"
  else
    revs="$remote_sha..$local_sha"
  fi
  "{PY}" -I "$(git rev-parse --show-toplevel)/tools/privacy_scan.py" --range "$revs" --require-terms || exit 1
done
""",
}


def main() -> int:
    rel = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--git-path", "hooks"],
                         capture_output=True, text=True, check=True).stdout.strip()
    hooks = Path(rel) if Path(rel).is_absolute() else ROOT / rel
    hooks.mkdir(parents=True, exist_ok=True)
    for name, body in HOOKS.items():
        path = hooks / name
        path.write_text(body, encoding="utf-8", newline="\n")
        path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    print(f"Installed privacy hooks: {', '.join(HOOKS)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
