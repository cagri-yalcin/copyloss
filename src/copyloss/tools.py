"""What cp, rsync, scp, tar and zip leave behind, worked out from their options."""

from __future__ import annotations

from dataclasses import dataclass, field

from .shell import NotUnderstood, Options, Word, options

TRAITS = (
    "hidden", "empty", "link", "dangling", "hardlink", "mode", "setuid", "setgid", "owner",
    "group", "time", "fraction", "foldertime", "acl", "xattr", "capability", "sparse", "pipe",
    "name",
)  # fmt: skip


@dataclass
class Loss:
    tool: str
    lost: set[str] = field(default_factory=set)
    notes: list[str] = field(default_factory=list)
    nothing: str = ""  # filled when the command copies no folder at all
    root: bool = True  # whose rights the copy was made with


def _unknown(tool: str, name: str) -> NotUnderstood:
    return NotUnderstood(f"{tool}: I cannot answer for {name}")


def _glob(sources: list[Word]) -> bool:
    """Do the sources hold a * and nothing that takes the hidden files along, like .* does?"""
    last = [word.text.rsplit("/", 1)[-1] for word in sources if word.glob]
    return any(name.startswith("*") for name in last) and not any(
        name.startswith(".") for name in last
    )


def _far_side(given: Options, root: bool, loss: Loss) -> bool:
    """Sent to me@host:, the files are written with the rights of `me`, not with ours."""
    target = given.operands[-1].text if given.operands else ""
    before, colon, _ = target.partition(":")
    if not colon or "/" in before:
        return root
    if any("sudo" in value for value in given.values("--rsync-path")):
        root = True
    elif "@" in before:
        root = before.rsplit("@", 1)[0] == "root"
    else:
        return root
    loss.notes.append("far-root" if root else "far-user")
    loss.root = root
    return root


# ---------------------------------------------------------------- cp

_CP_QUIET = {
    "-f", "-i", "-n", "-u", "-v", "-x", "-T", "-t", "-b", "-S", "--force", "--interactive",
    "--no-clobber", "--update", "--verbose", "--one-file-system", "--no-target-directory",
    "--target-directory", "--backup", "--suffix", "--reflink", "--parents", "--debug",
    "--remove-destination", "--strip-trailing-slashes", "--keep-directory-symlink",
}  # fmt: skip
_CP_KINDS = ("mode", "ownership", "timestamps", "links", "context", "xattr")


def cp(words: list[Word], root: bool) -> Loss:
    given = options(words, "tS", ("--target-directory", "--suffix", "--no-preserve", "--sparse"))
    loss = Loss("cp", root=root)
    recursive, follow = False, False
    sparse = "auto"
    keep: set[str] = set()

    def kinds(value: str) -> set[str]:
        out: set[str] = set()
        for kind in value.split(","):
            if kind == "all":
                out |= set(_CP_KINDS)
            elif kind in _CP_KINDS:
                out.add(kind)
            else:
                raise _unknown("cp", f"--preserve={kind}")
        return out

    for name, value in given.flags:
        if name in ("-r", "-R", "--recursive"):
            recursive = True
        elif name in ("-a", "--archive"):
            recursive, follow = True, False
            keep |= set(_CP_KINDS)
        elif name == "-p" or (name == "--preserve" and not value):
            keep |= {"mode", "ownership", "timestamps"}
        elif name == "--preserve":
            keep |= kinds(value)
        elif name == "--no-preserve":
            keep -= kinds(value)
        elif name == "-d":
            follow = False
            keep.add("links")
        elif name in ("-P", "--no-dereference", "-H"):
            follow = False
        elif name in ("-L", "--dereference"):
            follow = True
        elif name == "--sparse":
            sparse = value
        elif name not in _CP_QUIET:
            raise _unknown("cp", name)
    if not recursive:
        loss.nothing = "cp leaves every folder out unless it is told -r or -a"
        return loss
    sources = given.operands if given.has("-t", "--target-directory") else given.operands[:-1]
    if _glob(sources):
        loss.lost.add("hidden")
    if follow:
        loss.lost |= {"link", "dangling"}
    if "links" not in keep:
        loss.lost.add("hardlink")
    if "mode" not in keep:
        loss.lost |= {"mode", "setuid", "setgid", "acl"}
    if "ownership" not in keep:
        loss.lost |= {"owner", "group"}
    if "timestamps" not in keep:
        loss.lost |= {"time", "fraction", "foldertime"}
    if "xattr" not in keep:
        loss.lost |= {"xattr", "capability"}
    if sparse == "never":
        loss.lost.add("sparse")
    if not root:
        loss.lost |= {"owner", "capability"}
    return loss


# ---------------------------------------------------------------- rsync

_RSYNC_LETTERS = {
    "r": "recursive", "l": "links", "L": "copy-links", "p": "perms", "t": "times",
    "g": "group", "o": "owner", "H": "hard-links", "A": "acls", "X": "xattrs", "S": "sparse",
    "O": "omit-dir-times", "n": "dry-run",
}  # fmt: skip
_RSYNC_KNOWN = set(_RSYNC_LETTERS.values()) | {"specials"}
_RSYNC_QUIET_LETTERS = set("vqzhPcuWxbKkJEUN0iyFCR46sefBTMm")
_RSYNC_VALUE = (
    "--rsh", "--exclude", "--include", "--exclude-from", "--include-from", "--filter",
    "--files-from", "--bwlimit", "--timeout", "--port", "--log-file", "--partial-dir",
    "--temp-dir", "--compress-level", "--compress-choice", "--backup-dir", "--suffix",
    "--link-dest", "--compare-dest", "--copy-dest", "--max-size", "--min-size", "--rsync-path",
    "--password-file", "--info", "--debug", "--out-format", "--block-size", "--contimeout",
    "--max-delete", "--modify-window", "--stop-after", "--checksum-choice", "--remote-option",
    "--chown", "--chmod", "--sockopts", "--address", "--log-file-format", "--skip-compress", "--outbuf", "--iconv",
)  # fmt: skip
_RSYNC_QUIET = {
    "--verbose", "--quiet", "--compress", "--human-readable", "--partial", "--progress",
    "--checksum", "--update", "--whole-file", "--no-whole-file", "--one-file-system",
    "--backup", "--stats", "--itemize-changes", "--numeric-ids", "--inplace", "--append",
    "--append-verify", "--ignore-existing", "--ignore-errors", "--force", "--devices",
    "--no-devices", "--fuzzy", "--relative", "--no-relative", "--delay-updates", "--mkpath",
    "--ignore-times", "--size-only", "--fsync", "--no-motd", "--secluded-args",
    "--protect-args", "--no-compress", "--no-inc-recursive", "--no-human-readable", "--safe-links",
    "--copy-unsafe-links", "--copy-dirlinks", "--keep-dirlinks", "--omit-link-times",
    "--executability", "--blocking-io", "--ipv4", "--ipv6", "--atimes", "--crtimes",
    "--open-noatime", "--msgs2stderr", "--8-bit-output", "--remove-source-files", "--cvs-exclude",
    "--prune-empty-dirs", "--old-args", "--no-implied-dirs",
}  # fmt: skip
_RSYNC_SKIPS = {
    "--exclude", "--include", "--exclude-from", "--include-from", "--filter", "--files-from",
    "--max-size", "--min-size", "--cvs-exclude", "-f", "-F", "-C",
}  # fmt: skip


def _chosen(name: str, value: str) -> set[str]:
    """What --chown and --chmod put something else in the place of."""
    if name == "--chown":
        user, _, group = value.partition(":")
        # the people named in access lists are renamed along with the owner
        return ({"owner", "names"} if user else set()) | ({"group"} if group else set())
    out: set[str] = set()
    for part in value.split(","):
        digits = part.lstrip("DF")
        if len(part) - len(digits) > 1 or len(digits) != 3 or not set(digits) <= set("01234567"):
            raise _unknown("rsync", f"--chmod={value}")
        if not part.startswith("D"):
            out |= {"mode", "setuid", "acl"}
        if not part.startswith("F"):
            if digits[0] != "7":
                raise _unknown("rsync", f"--chmod={value}, which locks the folders")
            out.add("setgid")
    return out


def rsync(words: list[Word], root: bool) -> Loss:
    given = options(words, "efBTM", _RSYNC_VALUE)
    loss = Loss("rsync", root=root)
    root = _far_side(given, root, loss)
    on: dict[str, bool] = {}
    chosen: set[str] = set()
    archive = ("recursive", "links", "perms", "times", "group", "owner", "specials")
    for name, value in given.flags:
        if name in ("-a", "--archive"):
            on |= dict.fromkeys(archive, True)
        elif name == "-D":
            on["specials"] = True
        elif name == "--no-D":
            on["specials"] = False
        elif name.startswith("--no-") and name[5:] in _RSYNC_LETTERS:
            on[_RSYNC_LETTERS[name[5:]]] = False
        elif name.startswith("--no-") and name[5:] in _RSYNC_KNOWN:
            on[name[5:]] = False
        elif name[2:] in _RSYNC_KNOWN and name.startswith("--"):
            on[name[2:]] = True
        elif name[1:] in _RSYNC_LETTERS:
            on[_RSYNC_LETTERS[name[1:]]] = True
        elif name.startswith("--delete"):
            pass
        elif name in ("--chown", "--chmod"):
            chosen |= _chosen(name, value)
        elif name in _RSYNC_QUIET or name in _RSYNC_VALUE:
            pass
        elif not name.startswith("--") and name[1:] in _RSYNC_QUIET_LETTERS:
            pass
        else:
            raise _unknown("rsync", name + (f"={value}" if value else ""))
        if name in ("--acls", "-A"):
            on["perms"] = True

    def has(option: str) -> bool:
        return on.get(option, False)

    if has("dry-run"):
        loss.nothing = "with -n rsync only says what it would do"
        return loss
    if not has("recursive") and not given.has("--files-from"):
        loss.nothing = "rsync leaves every folder out unless it is told -r or -a"
        return loss
    if any(name in _RSYNC_SKIPS for name, _ in given.flags):
        loss.notes.append("skips")
    if _glob(given.operands[:-1]):
        loss.lost.add("hidden")
    if has("copy-links") or not has("links"):
        loss.lost |= {"link", "dangling"}
    if not has("hard-links"):
        loss.lost.add("hardlink")
    if not has("perms"):
        loss.lost |= {"mode", "setuid", "setgid"}
    if not has("owner") or not root:
        loss.lost.add("owner")
    if not has("group"):
        loss.lost.add("group")
    if not has("times"):
        loss.lost |= {"time", "fraction", "foldertime"}
    if has("omit-dir-times"):
        loss.lost.add("foldertime")
    if not has("acls"):
        loss.lost.add("acl")
    if not has("xattrs"):
        loss.lost |= {"xattr", "capability"}
    if not root:
        loss.lost.add("capability")
    if not has("sparse"):
        loss.lost.add("sparse")
    if not has("specials"):
        loss.lost.add("pipe")
    if given.has("-m", "--prune-empty-dirs"):
        loss.lost.add("empty")
    if chosen:
        if "names" in chosen and not given.has("--numeric-ids"):
            chosen.add("acl")
        loss.lost |= chosen - {"names"}
        loss.notes.append("chosen")
    return loss


# ---------------------------------------------------------------- scp

_SCP_QUIET = set("346ABCqTvRsOcDFiJloPSX")


def scp(words: list[Word], root: bool) -> Loss:
    given = options(words, "cDFiJloPSX", ())
    loss = Loss("scp", root=root)
    root = _far_side(given, root, loss)
    for name, _ in given.flags:
        if name not in ("-r", "-p") and name[1:] not in _SCP_QUIET:
            raise _unknown("scp", name)
    if not given.has("-r"):
        loss.nothing = "scp leaves every folder out unless it is told -r"
        return loss
    if _glob(given.operands[:-1]):
        loss.lost.add("hidden")
    loss.lost |= {
        "link", "dangling", "hardlink", "owner", "group", "fraction", "acl", "xattr",
        "capability", "sparse", "pipe",
    }  # fmt: skip
    if not given.has("-p"):
        loss.lost |= {"mode", "setuid", "setgid", "time", "foldertime"}
    if not given.has("-O"):
        loss.lost |= {"setuid", "setgid"}  # the SFTP way, used since OpenSSH 9.0
    elif not root:
        loss.lost.add("setuid")
    return loss


# ---------------------------------------------------------------- tar

_TAR_VALUE = "fCbTXHgKNVFLI"
_TAR_LONG_VALUE = (
    "--file", "--directory", "--blocking-factor", "--files-from", "--exclude-from", "--format",
    "--listed-incremental", "--use-compress-program", "--exclude", "--label", "--transform",
    "--xattrs-include", "--xattrs-exclude", "--warning", "--strip-components", "--level",
    "--checkpoint-action", "--newer", "--sort", "--hole-detection",
)  # fmt: skip
_TAR_QUIET = {
    "--file", "--directory", "--gzip", "--bzip2", "--xz", "--zstd", "--lzma", "--lz4", "--lzop",
    "--auto-compress", "--verbose", "--exclude", "--exclude-from", "--exclude-vcs",
    "--exclude-caches", "--files-from", "--one-file-system", "--use-compress-program",
    "--strip-components", "--blocking-factor", "--numeric-owner", "--totals", "--checkpoint",
    "--checkpoint-action", "--warning", "--ignore-failed-read", "--label", "--sort", "--wildcards",
    "--anchored", "--absolute-names", "--overwrite", "--keep-old-files", "--skip-old-files",
    "--keep-newer-files", "--unlink-first", "--null", "--no-selinux", "--selinux",
    "--no-auto-compress", "--create", "--extract", "--get", "--verify",
    "--occurrence", "--hole-detection", "--same-order", "--preserve-order",
}  # fmt: skip
_TAR_SKIPS = {"--exclude", "--exclude-from", "--exclude-vcs", "--exclude-caches", "-X"}
_CREATE, _EXTRACT = "create", "extract"


def _match(pattern: str, name: str) -> bool:
    """fnmatch with * and ?; a character class is left to the caller."""
    if "[" in pattern:
        raise _unknown("tar", f"--xattrs-include={pattern}")
    if not pattern:
        return not name
    if pattern[0] == "*":
        return _match(pattern[1:], name) or (bool(name) and _match(pattern, name[1:]))
    return bool(name) and pattern[0] in ("?", name[0]) and _match(pattern[1:], name[1:])


_PACKERS = {
    "-z", "-j", "-J", "-I", "--gzip", "--bzip2", "--xz", "--zstd", "--lzma", "--lz4", "--lzop",
    "--use-compress-program",
}  # fmt: skip


def _through_a_pipe(given: Options) -> bool:
    return (given.values("-f", "--file") or ["-"])[-1] == "-"


def _tar_side(words: list[Word]) -> tuple[str, Options]:
    """Which side a tar command is, with the letters of `tar czf` read as options."""
    words = list(words)
    if words and not words[0].text.startswith("-"):
        rest = words[1:]
        bundle: list[Word] = []
        for letter in words[0].text:
            bundle.append(Word("-" + letter))
            if letter in _TAR_VALUE:
                if not rest:
                    raise NotUnderstood(f"tar: {letter} needs a value")
                bundle[-1] = Word("-" + letter + rest.pop(0).text)
        words = bundle + rest
    given = options(words, _TAR_VALUE, _TAR_LONG_VALUE)
    if given.has("-c", "--create"):
        return _CREATE, given
    if given.has("-x", "--extract", "--get"):
        return _EXTRACT, given
    return "", given


def tar(create: list[Word] | None, extract: list[Word] | None, root: bool) -> Loss:
    loss = Loss("tar", root=root)
    lost = loss.lost
    sides = {}
    for side, words in ((_CREATE, create), (_EXTRACT, extract)):
        if words is None:
            words = [Word("-cf"), Word("a.tar"), Word("folder")]
            if side == _EXTRACT:
                words = [Word("-xf"), Word("a.tar")]
                loss.notes.append("assumed-tar-extract")
            else:
                loss.notes.append("assumed-tar-create")
        sides[side] = _tar_side(words)[1]

    if (
        create
        and extract
        and all(_through_a_pipe(given) for given in sides.values())
        and sides[_CREATE].has(*_PACKERS)
        and not sides[_EXTRACT].has(*_PACKERS)
    ):
        loss.nothing = (
            "from a pipe, tar does not unpack a compressed archive without -z or the like"
        )
        return loss

    acl: dict[str, bool] = {}
    xattr: dict[str, bool] = {}
    include: dict[str, list[str]] = {}
    for side, given in sides.items():
        acl[side] = xattr[side] = False
        include[side] = []
        for name, value in given.flags:
            if name in ("--acls", "--no-acls"):
                acl[side] = name == "--acls"
            elif name in ("--xattrs", "--no-xattrs"):
                xattr[side] = name == "--xattrs"
            elif name == "--xattrs-include":
                xattr[side] = True
                include[side].append(value)

    made = sides[_CREATE]
    form = "gnu"
    follow = hard = sparse = False
    for name, value in made.flags:
        if name in ("-H", "--format", "--posix", "--old-archive", "--portability", "-o"):
            form = {"--posix": "posix", "-H": value, "--format": value}.get(name, "v7")
            form = {"pax": "posix"}.get(form, form)
            if form not in ("gnu", "posix"):
                raise _unknown("tar", f"the {form} format")
        elif name in ("-h", "--dereference"):
            follow = True
        elif name == "--hard-dereference":
            hard = True
        elif name in ("-S", "--sparse"):
            sparse = True
        elif name in _TAR_SKIPS:
            if "skips" not in loss.notes:
                loss.notes.append("skips")
        elif name in ("--acls", "--xattrs", "--xattrs-include"):
            form = "posix"
        elif name in ("--no-acls", "--no-xattrs"):
            pass
        elif name in _TAR_QUIET or name in {"-" + c for c in "cfCzjJavvbTPlIpWV"}:
            pass
        else:
            raise _unknown("tar", name)
    if form == "gnu" and (acl[_CREATE] or xattr[_CREATE]):
        loss.nothing = "tar refuses --acls and --xattrs when --format=gnu comes after them"
        return loss
    if _glob(made.operands):
        lost.add("hidden")

    taken = sides[_EXTRACT]
    keep_mode: bool | None = None
    keep_owner = root
    touch = False
    for name, _ in taken.flags:
        if name in ("-p", "--preserve-permissions", "--same-permissions"):
            keep_mode = True
        elif name == "--no-same-permissions":
            keep_mode = False
        elif name == "--same-owner":
            keep_owner = True
        elif name in ("--no-same-owner", "-o"):
            keep_owner = False
        elif name in ("-m", "--touch"):
            touch = True
        elif name in ("--acls", "--no-acls", "--xattrs", "--no-xattrs", "--xattrs-include"):
            pass
        elif name in _TAR_QUIET or name in {"-" + c for c in "xfCzjJavbTPkUwIS"}:
            pass
        else:
            raise _unknown("tar", name)

    if keep_mode is None:
        keep_mode = root
    if follow:
        lost |= {"link", "dangling"}
    if hard:
        lost.add("hardlink")
    if not keep_mode:
        lost |= {"setuid", "setgid"}
        if not acl[_EXTRACT]:  # --acls puts the plain permissions back as well
            lost.add("mode")
    if not keep_owner:
        lost |= {"owner", "group"}
    if not root:
        lost |= {"owner", "capability"}
    if form != "posix":
        lost.add("fraction")
    if touch:
        lost |= {"time", "fraction", "foldertime"}

    def stored(name: str) -> bool:
        """Does an attribute of this name get into the archive and out again?"""
        for side in (_CREATE, _EXTRACT):
            if not xattr[side]:
                return False
            patterns = include[side] or (["user.*"] if side == _EXTRACT else ["*"])
            if not any(_match(pattern, name) for pattern in patterns):
                return False
        return True

    # an ACL travels in its own field, or as one more attribute; asked for the field and
    # finding none, tar takes the ACL off again
    if not (acl[_CREATE] if acl[_EXTRACT] else stored("system.posix_acl_access")):
        lost.add("acl")
    if not stored("user.copyloss"):
        lost.add("xattr")
    if not stored("security.capability"):
        lost.add("capability")
    if not sparse:
        lost.add("sparse")
    return loss


# ---------------------------------------------------------------- zip

_ZIP_QUIET = set("qv0123456789uTogePtnbxi")
_UNZIP_QUIET = set("qondPxuC")


def zip_(create: list[Word] | None, extract: list[Word] | None, root: bool) -> Loss:
    loss = Loss("zip", root=root)
    if create is None:
        create = [Word("-r"), Word("a.zip"), Word("folder")]
        loss.notes.append("assumed-zip-create")
    if extract is None:
        extract = [Word("a.zip")]
        loss.notes.append("assumed-zip-extract")
    made = options(create, "Ptnbxi", ())
    taken = options(extract, "dPx", ())
    for name, _ in made.flags:
        if name.startswith("--") and name not in ("--quiet", "--recurse-paths", "--symlinks"):
            raise _unknown("zip", name)
        if name[1:] not in _ZIP_QUIET | set("ryXD") and not name.startswith("--"):
            raise _unknown("zip", name)
    for name, _ in taken.flags:
        if name[1:] not in _UNZIP_QUIET | set("XKD"):
            raise _unknown("unzip", name)
    if not made.has("-r", "--recurse-paths"):
        loss.nothing = "zip leaves what is inside a folder out unless it is told -r"
        return loss
    if made.has("-x", "-i"):
        loss.notes.append("skips")
    if _glob(made.operands[1:]):
        loss.lost.add("hidden")
    loss.lost |= {
        "hardlink", "fraction", "acl", "xattr", "capability", "sparse", "pipe", "name",
    }  # fmt: skip
    if not made.has("-y", "--symlinks"):
        loss.lost |= {"link", "dangling"}
    if not taken.has("-K"):
        loss.lost |= {"setuid", "setgid"}
    if made.has("-X") or not taken.has("-X"):
        loss.lost |= {"owner", "group"}
    if not root:
        loss.lost.add("owner")
    if made.has("-X"):
        loss.lost |= {
            "time",
            "foldertime",
        }  # what is left is the DOS time: even seconds, no time zone
    if made.has("-D"):
        loss.lost |= {"empty", "foldertime", "setgid"}
    times = sum(name == "-D" for name, _ in taken.flags)
    if times:
        loss.lost.add("foldertime")
    if times > 1:
        loss.lost.add("time")
    return loss
