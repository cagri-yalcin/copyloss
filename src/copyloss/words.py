"""The sentences a person reads. The page carries the same ones (tests compare them)."""

from __future__ import annotations

# trait: (what it is, what it means when it is gone)
MEANING = {
    "hidden": ("hidden files", "`*` does not match names that start with a dot, so .env and .git stay behind"),
    "empty": ("empty folders", "a program that expects its logs/ or tmp/ folder does not start"),
    "link": ("symbolic links", "each link becomes a full copy of its file, or is missing"),
    "dangling": ("links to something that is not there", "the link is missing from the copy"),
    "hardlink": ("hard links", "two names of one file become two files: more space, and a change to one no longer shows in the other"),
    "mode": ("permissions", "group write and the like are cut down to your umask"),
    "setuid": ("the setuid bit", "programs such as sudo or passwd stop working for ordinary users"),
    "setgid": ("the setgid bit on folders", "new files in a shared folder no longer belong to the group"),
    "owner": ("the owner", "every file belongs to whoever made the copy"),
    "group": ("the group", "every file gets the group of whoever made the copy"),
    "time": ("the date of a file", "the file is dated at the copy, or its date is off by a bit"),
    "fraction": ("the fraction of a second in the date", "the date is cut to whole seconds, so a tool that compares dates can see every file as changed"),
    "foldertime": ("the date of a folder", "every folder is dated at the copy"),
    "acl": ("access lists (ACL)", "people who were let in one by one are locked out, and `ls -l` does not show why"),
    "xattr": ("extended attributes", "labels that programs keep on files are gone"),
    "capability": ("capabilities", "a web server allowed to use port 80 without being root is not allowed any more"),
    "sparse": ("holes in sparse files", "a disk image or database file that takes 1 GB can take its full 100 GB"),
    "pipe": ("named pipes", "the pipe is missing from the copy"),
    "name": ("names that are not UTF-8", "the file arrives under another name"),
}  # fmt: skip

# The page and the command line first try to correct the command itself, see better()
BETTER = {
    "cp": "cp -a SRC DST",
    "rsync": "rsync -aHAXS SRC/ DST/",
    "scp": "rsync -aHAXS SRC/ HOST:DST/",
    "tar": "tar --acls --xattrs --xattrs-include='*' -cSf a.tar SRC\n"
    "sudo tar --acls --xattrs --xattrs-include='*' -xpf a.tar",
    "zip": "tar --acls --xattrs --xattrs-include='*' -cSf a.tar SRC\n"
    "sudo tar --acls --xattrs --xattrs-include='*' -xpf a.tar",
}

NOTES = {
    "skips": "What your --exclude or --include leaves out comes on top of this.",
    "sudo": "Counted as root, because of the sudo.",
    "chosen": "What --chown and --chmod set is counted as lost: it is no longer as it was in SRC.",
    "far-user": "The files are written by the account in front of the @, and that one is not root.",
    "far-root": "The files are written by root on the other side.",
    "assumed-tar-extract": "You gave no command that unpacks, so this counts on `tar -xf a.tar`.",
    "assumed-tar-create": "You gave no command that packs, so this counts on `tar -cf a.tar SRC`.",
    "assumed-zip-extract": "You gave no command that unpacks, so this counts on `unzip a.zip`.",
    "assumed-zip-create": "You gave no command that packs, so this counts on `zip -r a.zip SRC`.",
}
