"""Other ways to copy a folder, run once each: python bench/others.py > site/others.json"""

from __future__ import annotations

import json
import re
import subprocess

from compare import run

from copyloss import TRAITS

OTHERS = [
    ("restic", "restic backup, then restic restore", "restic version",
     "export RESTIC_PASSWORD=x; restic init -q -r r; restic -q -r r backup ../src; "
     'restic -q -r r restore latest --target rr; mv "$(dirname "$(find rr -name plain)")" out'),
    ("cpio", "find . | cpio -pdm DST", "cpio --version",
     "mkdir out; cd ../src; find . | cpio -pdm --quiet $OLDPWD/out"),
    ("busybox cp", "busybox cp -a SRC DST", "busybox",
     "busybox cp -a ../src out"),
    ("rclone, asked for more", "rclone copy --metadata --links SRC DST", "rclone version",
     "rclone copy --metadata --links ../src out"),
    ("rclone", "rclone copy SRC DST", "rclone version", "rclone copy ../src out"),
    ("7-Zip", "7z a a.7z SRC, then 7z x a.7z", "7z i | grep -m1 7-Zip",
     "cd ../src; 7z a $OLDPWD/a.7z . >/dev/null; cd $OLDPWD; 7z x a.7z -oout"),
    ("git", "git commit, then git clone", "git --version",
     "cp -a ../src g; cd g; git init -q; git add -A; git -c user.name=a -c user.email=a@b "
     "-c commit.gpgsign=false commit -qm x; cd ..; git clone -q g out"),
]  # fmt: skip

table = []
for name, shown, version, line in OTHERS:
    said = subprocess.run(["bash", "-c", version], capture_output=True, text=True, check=False)
    entry = {
        "name": name,
        "command": shown,
        "version": re.split(r" compiled| \(Ubuntu| \(x64", said.stdout.strip().split("\n")[0])[0],
    }
    for who in ("root", "user"):
        lost, words = run(line, who == "root")
        assert len(lost) < len(TRAITS) - 1, (name, who, words)
        entry[who] = [trait for trait in TRAITS if trait in lost]
    table.append(entry)
print(json.dumps(table, indent=1))
