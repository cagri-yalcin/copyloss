"""What does this copy command leave behind?"""

from __future__ import annotations

from . import tools
from .shell import NotUnderstood, Word, split
from .tools import TRAITS, Loss

__version__ = "0.1.0"
__all__ = ["TRAITS", "Loss", "NotUnderstood", "explain"]

_BEFORE = {"sudo", "time", "nice", "ionice", "nohup", "env", "command", "exec", "doas"}


def _bare(words: list[Word]) -> tuple[str, list[Word]]:
    """The program's name and its words, without sudo, nice -n 19 or A=b in front."""
    words = list(words)
    while words:
        text = words[0].text
        if text.rsplit("/", 1)[-1] in _BEFORE:
            words.pop(0)
            while words and words[0].text.startswith("-"):
                flag = words.pop(0).text
                if flag in ("-n", "-u", "-c", "-g") and words:
                    words.pop(0)
        elif "=" in text and not text.startswith("-") and "/" not in text.split("=")[0]:
            words.pop(0)
        else:
            return text.rsplit("/", 1)[-1], words[1:]
    return "", []


def explain(line: str, root: bool = True) -> Loss:
    """What the first copy in `line` leaves behind. `root`: who runs it, or unpacks it."""
    pack: dict[str, list[Word] | None] = {}
    for words in split(line):
        name, rest = _bare(words)
        if name == "cp" and not pack:
            return tools.cp(rest, root)
        if name == "rsync" and not pack:
            return tools.rsync(rest, root)
        if name == "scp" and not pack:
            return tools.scp(rest, root)
        if name in ("tar", "gtar"):
            side, _ = tools._tar_side(rest)
            if side:
                pack.setdefault("tar " + side, rest)
        elif name in ("zip", "unzip"):
            pack.setdefault(name, rest)
    if "tar create" in pack or "tar extract" in pack:
        return tools.tar(pack.get("tar create"), pack.get("tar extract"), root)
    if "zip" in pack or "unzip" in pack:
        return tools.zip_(pack.get("zip"), pack.get("unzip"), root)
    raise NotUnderstood("I see no cp, rsync, scp, tar or zip in it")
