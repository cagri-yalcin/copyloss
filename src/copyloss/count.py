"""How much of what a command loses is there in a folder of yours?"""

from __future__ import annotations

import os
import stat
from collections import Counter
from pathlib import Path


def count(root: Path) -> Counter[str]:
    """How many files and folders under `root` have each trait. Nothing is opened."""
    found: Counter[str] = Counter()
    names: Counter[tuple[int, int]] = Counter()
    uid = os.geteuid()
    gid = os.getegid()

    def failed(problem: OSError) -> None:
        found["unread"] += 1

    top = os.fsencode(root)
    for where, folders, files in os.walk(top, onerror=failed):
        if where == top:
            found["hidden"] = sum(name.startswith(b".") for name in folders + files)
        if not folders and not files and where != top:
            found["empty"] += 1
        for name in folders + files:
            path = os.path.join(where, name)
            try:
                info = os.lstat(path)
            except OSError:
                found["unread"] += 1
                continue
            try:
                name.decode()
            except UnicodeDecodeError:
                found["name"] += 1
            kind = info.st_mode
            found["owner"] += info.st_uid != uid
            found["group"] += info.st_gid != gid
            if stat.S_ISLNK(kind):
                found["link" if os.path.exists(path) else "dangling"] += 1
                continue
            found["mode"] += bool(kind & 0o022)
            if stat.S_ISDIR(kind):
                found["foldertime"] += 1
                found["setgid"] += bool(kind & stat.S_ISGID)
            else:
                found["time"] += 1
                found["fraction"] += bool(info.st_mtime_ns % 1_000_000_000)
                found["pipe"] += stat.S_ISFIFO(kind)
            if stat.S_ISREG(kind):
                found["setuid"] += bool(kind & stat.S_ISUID)
                found["sparse"] += info.st_blocks * 512 < info.st_size - 4095
                if info.st_nlink > 1:
                    names[info.st_dev, info.st_ino] += 1
            try:
                attributes = os.listxattr(path, follow_symlinks=False)
            except OSError:
                continue
            found["acl"] += any(name.startswith("system.posix_acl") for name in attributes)
            found["capability"] += "security.capability" in attributes
            found["xattr"] += any(name.startswith(("user.", "trusted.")) for name in attributes)
    found["hardlink"] = sum(n for n in names.values() if n > 1)
    return found
