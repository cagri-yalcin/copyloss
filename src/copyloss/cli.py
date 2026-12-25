"""The command line."""

from __future__ import annotations

import argparse
import json
import os
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path

from . import TRAITS, Loss, NotUnderstood, __version__, count, explain, folder
from .words import BETTER, MEANING, NOTES


def _admin() -> bool:
    return sys.platform != "win32" and os.geteuid() == 0


def _linux_only(what: str) -> None:
    if not hasattr(os, "listxattr"):
        raise NotUnderstood(f"{what} works on Linux only")


def _paint(text: str, code: str) -> str:
    on = sys.stdout.isatty() and "NO_COLOR" not in os.environ
    return f"\033[{code}m{text}\033[0m" if on else text


def _wrap(text: str, indent: int) -> str:
    lines, line = [], ""
    for word in text.split():
        if line and len(line) + len(word) + 1 > 84 - indent:
            lines.append(line)
            line = ""
        line = f"{line} {word}".strip()
    return ("\n" + " " * indent).join([*lines, line])


def _told(lost: list[str]) -> list[str]:
    """With the date gone, its fraction is not worth a line of its own."""
    return [trait for trait in lost if trait != "fraction" or "time" not in lost]


def _show(lost: list[str], there: dict[str, int] | None) -> None:
    for trait in lost:
        name, meaning = MEANING[trait]
        amount = f"  ({there[trait]:,} here)" if there is not None else ""
        print("  " + _paint(name, "1") + amount)
        print("      " + _wrap(meaning, 6))


def _explain(line: str, root: bool, inside: Path | None, as_json: bool) -> int:
    loss: Loss = explain(line, root=root)
    lost = [trait for trait in TRAITS if trait in loss.lost]
    there = None
    if inside is not None:
        _linux_only("--in")
        if not inside.is_dir():
            raise NotUnderstood(f"{inside} is not a folder")
        there = dict.fromkeys(TRAITS, 0) | count.count(inside)
    if as_json:
        answer: dict[str, object] = {
            "command": line,
            "run_by": "root" if loss.root else "user",
            "copies_nothing": loss.nothing,
            "lost": lost,
            "kept": [] if loss.nothing else [t for t in TRAITS if t not in loss.lost],
            "notes": [NOTES[note] for note in loss.notes],
        }
        if there is not None:
            answer["here"] = {trait: there[trait] for trait in lost}
        print(json.dumps(answer, indent=2))
        return 1 if lost or loss.nothing else 0
    root = loss.root
    who = "root" if root else "an ordinary user"
    print(f"{line}\nrun by {who}\n")
    if loss.nothing:
        print(_paint("Nothing useful is copied: ", "31;1") + loss.nothing + ".")
        return 1
    absent = [trait for trait in lost if there is not None and not there[trait]]
    shown = _told([trait for trait in lost if trait not in absent])
    if shown:
        print(_paint(f"Left behind ({len(shown)})", "31;1"))
        _show(shown, there)
    elif lost:
        print(_paint(f"Nothing in {inside} would be left behind.", "32;1"))
    else:
        print(_paint("Nothing on the list is left behind.", "32;1"))
    if absent:
        print(f"\nAlso lost, but there is none in {inside}:")
        print("  " + _wrap(", ".join(MEANING[t][0] for t in absent), 2))
    if there is not None and there.get("unread"):
        print(f"\n{there['unread']:,} places in {inside} could not be read and are not counted.")
    for note in loss.notes:
        print("\n" + NOTES[note])
    better = BETTER[loss.tool]
    if shown and set(lost) != set(better_loss(loss.tool, root)):
        print(f"\n{_paint('Keeps more', '32;1')}")
        for part in better.split("\n"):
            print("  " + part)
        rest = [trait for trait in TRAITS if trait in better_loss(loss.tool, root)]
        if rest:
            print("  still leaves behind: " + ", ".join(MEANING[t][0] for t in rest))
    return 1 if shown or (lost and there is None) else 0


def better_loss(tool: str, root: bool) -> set[str]:
    better = BETTER[tool]
    return explain(better.replace("\n", " && "), root=root or "sudo" in better).lost


def _try(line: str) -> int:
    """Run a command of the person's on a folder made for it, and look at the copy."""
    _linux_only("try")
    if "{src}" not in line or "{dst}" not in line:
        raise NotUnderstood("write {src} and {dst} where the two folders go")
    with tempfile.TemporaryDirectory(prefix="copyloss-") as base:
        source, copy = Path(base, "src"), Path(base, "dst")
        untested = folder.make(source)
        ready = line.replace("{src}", shlex.quote(str(source))).replace(
            "{dst}", shlex.quote(str(copy))
        )
        print(f"$ {line}", flush=True)
        done = subprocess.run(["bash", "-c", ready], stdin=subprocess.DEVNULL, check=False)
        if not copy.is_dir():
            raise NotUnderstood(f"no folder at {{dst}} afterwards (exit {done.returncode})")
        there = folder.look(source, copy)
    lost = [trait for trait in TRAITS if not there[trait] and trait not in untested]
    print()
    if done.returncode:
        print(f"The command ended with exit code {done.returncode}.\n")
    if lost:
        print(_paint(f"Left behind ({len(lost)} of {len(TRAITS) - len(untested)})", "31;1"))
        _show(_told(lost), None)
    else:
        print(_paint(f"All {len(TRAITS) - len(untested)} arrived.", "32;1"))
    if untested:
        print("\nNot tried here:")
        for trait, reason in untested.items():
            print(f"  {MEANING[trait][0]}: {reason}")
        if not _admin():
            print("  (sudo tries them all)")
    return 1 if lost else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="copyloss",
        description="What does this copy command leave behind? Reads cp, rsync, scp, tar and zip.",
        epilog="copyloss try 'COMMAND {src} {dst}' runs any command on a sample folder and looks.",
    )
    parser.add_argument("command", nargs="+", metavar="COMMAND", help="the command, in quotes")
    who = parser.add_mutually_exclusive_group()
    who.add_argument("--root", action="store_true", help="root runs it (default if you are root)")
    who.add_argument("--user", action="store_true", help="an ordinary user runs it")
    parser.add_argument(
        "--in",
        dest="inside",
        type=Path,
        metavar="FOLDER",
        help="count what of it is in this folder",
    )
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--version", action="version", version=f"copyloss {__version__}")
    given = parser.parse_args(argv)
    root = given.root or (_admin() and not given.user) or None
    try:
        if given.command[0] == "try" and len(given.command) == 2:
            return _try(given.command[1])
        if len(given.command) > 1:
            raise NotUnderstood("put the command in quotes: copyloss 'rsync -a src/ dst/'")
        line = given.command[0].strip()
        if root is None:
            root = line.startswith("sudo ") and not given.user
        code = _explain(line, bool(root), given.inside, given.json)
        sys.stdout.flush()
        return code
    except BrokenPipeError:  # `copyloss ... | head` has read enough
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        return 1
    except NotUnderstood as problem:
        print(f"copyloss: {problem}", file=sys.stderr)
        return 2
