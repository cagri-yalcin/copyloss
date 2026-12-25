"""What does this copy command leave behind?"""

from __future__ import annotations

import re
from collections.abc import Iterator

from . import tools
from .shell import NotUnderstood, Word, split
from .tools import TRAITS, Loss
from .words import BETTER

__version__ = "0.2.0"
__all__ = ["TRAITS", "Loss", "NotUnderstood", "better", "explain"]

_TOOLS = {"cp", "rsync", "scp", "tar", "gtar", "zip", "unzip"}
_BEFORE = {"time", "nice", "ionice", "nohup", "env", "command", "exec"}
_SHELL = {"do", "then", "else", "elif", "if", "while", "until", "!", "{"}
_SSH_VALUE = "BbcDEeFIiJLlmOoPpQRSWw"
_CRON = re.compile(r"[0-9*][0-9*,/-]*|[A-Za-z]{3}([,-][A-Za-z]{3})*")


def _name(word: Word) -> str:
    return word.text.rsplit("/", 1)[-1]


def _without_time(words: list[Word]) -> tuple[list[Word], bool | None]:
    """A line of a crontab without its first five fields, and without the user behind them."""
    if words[0].text.startswith("@") and len(words) > 1:
        rest = words[1:]
    elif (
        len(words) > 5
        and words[0].text[0] in "0123456789*"
        and all(_CRON.fullmatch(word.text) for word in words[:5])
    ):
        rest = words[5:]
    else:
        return words, None
    if len(rest) > 1 and _name(rest[0]) not in _TOOLS and _name(rest[1]) in _TOOLS:
        return rest[1:], rest[0].text == "root"
    return rest, None


def _commands(line: str) -> Iterator[tuple[str, list[Word], bool | None, str]]:
    """Every command: its name, its words, whether root runs it (None: not said), and why."""
    prompt = re.match(r"\s*([$#%>])\s+(?=(\S+))", line)
    asked: bool | None = None
    if prompt and (prompt[1] != "#" or prompt[2].rsplit("/", 1)[-1] in _TOOLS | {"sudo"}):
        line = line[prompt.end() :]
        asked = True if prompt[1] == "#" else None
    for words in split(line):
        words, root = _without_time(words)
        root = asked if root is None else root
        why = ""
        while words:
            text = words[0].text
            name = _name(words[0])
            if name in ("sudo", "doas"):
                root, why = True, "sudo"
                words = words[1:]
                while words and words[0].text.startswith("-"):
                    flag, words = words[0].text, words[1:]
                    if flag in ("-u", "--user", "-g", "-C", "-p") and words:
                        if flag in ("-u", "--user"):
                            root = words[0].text == "root"
                            why = "sudo" if root else ""
                        words = words[1:]
            elif name in _BEFORE:
                words = words[1:]
                while words and words[0].text.startswith("-"):
                    flag, words = words[0].text, words[1:]
                    if flag in ("-n", "-u", "-c", "-g") and words:
                        words = words[1:]
            elif text in _SHELL or (
                "=" in text and not text.startswith("-") and "/" not in text.split("=")[0]
            ):
                words = words[1:]
            else:
                break
        if not words:
            continue
        if name != "ssh":
            yield name, words[1:], root, why
            continue
        words = words[1:]
        user = ""
        while words and words[0].text.startswith("-"):
            flag, words = words[0].text, words[1:]
            if flag[-1] in _SSH_VALUE and words:
                user = words[0].text if flag == "-l" else user
                words = words[1:]
        if len(words) < 2:
            continue
        host = words[0].text
        user = host.rsplit("@", 1)[0] if "@" in host else user
        for name, rest, there, reason in _commands(" ".join(word.text for word in words[1:])):
            if there is None and user:
                there, reason = user == "root", "far-root" if user == "root" else "far-user"
            yield name, rest, there, reason


def explain(line: str, root: bool = True) -> Loss:
    """What the first copy in `line` leaves behind. `root`: who runs it, or unpacks it, where
    the line itself does not say so with sudo, ssh me@host or the like."""
    pack: dict[str, tuple[list[Word], bool | None, str]] = {}
    alone = {"cp": tools.cp, "rsync": tools.rsync, "scp": tools.scp}

    def told(loss: Loss, why: str) -> Loss:
        if why and not any(note.startswith("far-") for note in loss.notes):
            loss.notes.append(why)
        return loss

    for name, rest, who, why in _commands(line):
        if name in alone and not pack:
            return told(alone[name](rest, root if who is None else who), why)
        if name in ("tar", "gtar"):
            side, _ = tools._tar_side(rest)
            if side:
                pack.setdefault("tar " + side, (rest, who, why))
        elif name in ("zip", "unzip"):
            pack.setdefault(name, (rest, who, why))
    for first, second, tool in (
        ("tar create", "tar extract", tools.tar),
        ("zip", "unzip", tools.zip_),
    ):
        if first in pack or second in pack:
            made, taken = pack.get(first), pack.get(second)
            _, who, why = taken or made or ([], None, "")  # whoever unpacks counts
            who = root if who is None else who
            return told(tool(made and made[0], taken and taken[0], who), why)
    raise NotUnderstood("I see no cp, rsync, scp, tar or zip in it")


def _corrected(line: str, tool: str, hidden: bool) -> str:
    """The same command with the options that keep everything."""
    keep, drop = ("aHAXS", "rlptgoDaHAXS") if tool == "rsync" else ("a", "rRpda")
    line = re.sub(r"^\s*[$#%>]\s+", "", line.strip())
    found = re.search(rf"(?:^|[\s;&|/\\(])({tool})(?:\s+-([A-Za-z]+)(?=\s))?(?=\s)", line)
    if not found:
        return line
    rest = "".join(letter for letter in found[2] or "" if letter not in drop)
    tail = line[found.end() :]
    if hidden:  # `src/*` misses hidden files; `src/.` is the same folder with them
        tail = re.sub(r"(?<=/)\*(?=\s)", "." if tool == "cp" else "", tail)
        tail = re.sub(r"(?<=\s)\*(?=\s)", "." if tool == "cp" else "./", tail)
    return f"{line[: found.end(1)]} -{keep}{rest}{tail}"


def better(line: str, root: bool = True) -> tuple[str, set[str]]:
    """A command that keeps more, and what it still loses: the person's own command with
    other options where that is enough, else a pattern to fill in."""
    loss = explain(line, root)
    pattern = BETTER[loss.tool]
    best = explain(pattern.replace("\n", " && "), loss.root).lost
    if loss.tool in ("cp", "rsync"):
        own = _corrected(line, loss.tool, "hidden" in loss.lost)
        try:
            new = explain(own, root)
        except NotUnderstood:
            return pattern, best
        if not new.nothing and new.tool == loss.tool and new.lost <= best:
            return own, new.lost
    return pattern, best
