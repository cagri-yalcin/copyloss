"""A folder with one of everything a copy can lose, and a look at what is left of it.

Extended attributes are read and written through the kernel's own calls, so neither
setfattr nor setcap nor setfacl has to be installed.
"""

from __future__ import annotations

import os
import stat
import struct
from pathlib import Path

ACL = "system.posix_acl_access"
CAPABILITY = "security.capability"
NOTE = "user.copyloss"
WHEN = 981_165_907  # 3 February 2001, 02:05:07 UTC; odd, as zip can round to even seconds
FRACTION = 123_456_789
WHEN_NS = WHEN * 1_000_000_000 + FRACTION
NAME = b"name-\xff"
SPARSE_SIZE = 8 * 1024 * 1024
OTHER_USER = 54321
OTHER_GROUP = 54322

# cap_net_raw=ep, as `setcap` writes it
_CAP = struct.pack("<IIIII", 0x02000001, 1 << 13, 0, 0, 0)
# u::rw-  u:54321:r--  g::r--  m::r--  o::---
_ACL = struct.pack("<I", 2) + b"".join(
    struct.pack("<HHI", tag, perm, who)
    for tag, perm, who in (
        (0x01, 6, 0xFFFFFFFF),
        (0x02, 4, OTHER_USER),
        (0x04, 4, 0xFFFFFFFF),
        (0x10, 4, 0xFFFFFFFF),
        (0x20, 0, 0xFFFFFFFF),
    )
)


def make(root: Path, user: tuple[int, int, int] | None = None) -> dict[str, str]:
    """Fill the folder `root`. Returns the traits that could not be made, with the reason.

    `user` is (uid, gid, second gid) of the person the folder belongs to; only root can
    make a folder for somebody else.
    """
    missing: dict[str, str] = {}
    admin = os.geteuid() == 0
    root.mkdir(parents=True, exist_ok=True)

    def write(name: str, text: str = "copyloss\n") -> Path:
        path = root / name
        path.write_text(text)
        os.chmod(path, 0o644)
        return path

    write("plain")
    write(".hidden")
    os.chmod(write("mode"), 0o660)
    setuid = write("setuid")
    owner = write("owner")
    group = write("group")
    time = write("time")
    write("target")
    os.symlink("target", root / "link")
    os.symlink("not-there", root / "dangling")
    write("twin-a")
    os.link(root / "twin-a", root / "twin-b")
    with open(root / "sparse", "wb") as handle:
        handle.truncate(SPARSE_SIZE)
    os.chmod(root / "sparse", 0o644)
    acl, note, capability = write("acl"), write("xattr"), write("capability")
    os.mkfifo(root / "pipe", 0o644)
    os.mkdir(root / "empty", 0o755)
    folder = root / "folder"
    os.mkdir(folder)
    (folder / "file").write_text("copyloss\n")
    os.chmod(folder / "file", 0o644)
    try:
        with open(os.path.join(os.fsencode(root), NAME), "wb") as handle:
            handle.write(b"copyloss\n")
    except OSError as problem:
        missing["name"] = str(problem.strerror)

    if user is not None:
        for path in [root, *root.rglob("*")]:
            os.lchown(path, user[0], user[1])
    if admin:
        os.chown(owner, OTHER_USER, -1)
        os.chown(group, -1, user[2] if user else OTHER_GROUP)
    else:
        missing["owner"] = "only root can give a file away"
        others = [g for g in os.getgroups() if g != os.getegid()]
        if others:
            os.chown(group, -1, others[0])
        else:
            missing["group"] = "you are in one group only"
    for trait, path, name, value in (
        ("acl", acl, ACL, _ACL),
        ("xattr", note, NOTE, b"kept"),
        ("capability", capability, CAPABILITY, _CAP),
    ):
        try:
            os.setxattr(path, name, value)
        except OSError as problem:
            missing[trait] = str(problem.strerror)
    if (root / "sparse").stat().st_blocks * 512 >= SPARSE_SIZE:
        missing["sparse"] = "this disk has no sparse files"
    os.chmod(setuid, 0o4755)
    os.chmod(folder, 0o2775)
    if os.stat(time).st_mtime_ns != WHEN_NS:
        os.utime(time, ns=(WHEN_NS, WHEN_NS))
    os.utime(folder, ns=(WHEN_NS, WHEN_NS))
    return missing


def _xattr(path: Path, name: str) -> bytes | None:
    try:
        return os.getxattr(path, name)
    except OSError:
        return None


def look(source: Path, copy: Path) -> dict[str, bool]:
    """For every trait: is it still there in `copy`?"""

    def at(name: str) -> os.stat_result | None:
        try:
            return os.lstat(copy / name)
        except OSError:
            return None

    def same(name: str, field: str) -> bool:
        there = at(name)
        if there is None:
            return False
        return bool(getattr(there, field) == getattr(os.lstat(source / name), field))

    def is_link(name: str) -> bool:
        path = copy / name
        return path.is_symlink() and os.readlink(path) == os.readlink(source / name)

    mode = at("mode")
    setuid = at("setuid")
    time = at("time")
    folder = at("folder")
    sparse = at("sparse")
    pipe = at("pipe")
    empty = at("empty")
    twins = at("twin-a"), at("twin-b")
    return {
        "hidden": at(".hidden") is not None,
        "empty": empty is not None and stat.S_ISDIR(empty.st_mode),
        "link": is_link("link"),
        "dangling": is_link("dangling"),
        "hardlink": twins[0] is not None
        and twins[1] is not None
        and twins[0].st_ino == twins[1].st_ino,
        "mode": mode is not None and stat.S_IMODE(mode.st_mode) & 0o777 == 0o660,
        "setuid": setuid is not None and bool(setuid.st_mode & stat.S_ISUID),
        "setgid": folder is not None and bool(folder.st_mode & stat.S_ISGID),
        "owner": same("owner", "st_uid"),
        "group": same("group", "st_gid"),
        "time": time is not None and time.st_mtime_ns // 1_000_000_000 == WHEN,
        "fraction": time is not None and time.st_mtime_ns == WHEN_NS,
        "foldertime": folder is not None and folder.st_mtime_ns // 1_000_000_000 == WHEN,
        "acl": _xattr(copy / "acl", ACL) == _ACL,
        "xattr": _xattr(copy / "xattr", NOTE) == b"kept",
        "capability": _xattr(copy / "capability", CAPABILITY) == _CAP,
        "sparse": sparse is not None
        and sparse.st_size == SPARSE_SIZE
        and sparse.st_blocks * 512 < SPARSE_SIZE // 2,
        "pipe": pipe is not None and stat.S_ISFIFO(pipe.st_mode),
        "name": os.path.lexists(os.path.join(os.fsencode(copy), NAME)),
    }
