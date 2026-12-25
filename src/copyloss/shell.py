"""Reading a command line: words, the parts between | && ; and option parsing."""

from __future__ import annotations

from dataclasses import dataclass, field

BREAKS = ("&&", "||", "|", ";", "&", "\n")


class NotUnderstood(ValueError):
    """The command holds something this program cannot answer for."""


@dataclass
class Word:
    text: str
    glob: bool = False  # holds a * that the shell would expand


@dataclass
class Options:
    flags: list[tuple[str, str]] = field(default_factory=list)  # in the order given
    operands: list[Word] = field(default_factory=list)

    def has(self, *names: str) -> bool:
        return any(name in names for name, _ in self.flags)

    def values(self, *names: str) -> list[str]:
        return [value for name, value in self.flags if name in names]


def split(line: str) -> list[list[Word]]:
    """The commands in a line, each one as a list of words."""
    commands: list[list[Word]] = [[]]
    text, started, glob = "", False, False
    quote = ""
    i = 0

    def end() -> None:
        nonlocal text, started, glob
        if started:
            commands[-1].append(Word(text, glob))
        text, started, glob = "", False, False

    while i < len(line):
        c = line[i]
        if quote:
            if c == quote:
                quote = ""
            elif c == "\\" and quote == '"' and line[i + 1 : i + 2] in ('"', "\\", "$", "`"):
                i += 1
                text += line[i]
            else:
                text += c
        elif c in "'\"":
            quote, started = c, True
        elif c == "\\":
            i += 1
            if line[i : i + 1] != "\n":
                text += line[i : i + 1]
                started = True
        elif c == "#" and not started:
            while i < len(line) and line[i] != "\n":
                i += 1
            continue
        elif c in " \t\r()":
            end()
        elif c in "|&;\n" and not (c == "&" and text.endswith(">")):
            end()
            if line[i : i + 2] in BREAKS:
                i += 1
            commands.append([])
        elif c in "<>":
            # a redirection: leave out the sign, a number before it and the file behind it
            if text.isdigit():
                text, started = "", False
            end()
            while line[i : i + 1] in ("<", ">", "&"):
                i += 1
            while line[i : i + 1] == " ":
                i += 1
            while i < len(line) and line[i] not in " \t\r()|&;\n<>":
                i += 1
            continue
        else:
            glob = glob or c == "*"
            text += c
            started = True
        i += 1
    if quote:
        raise NotUnderstood("a quotation mark is not closed")
    end()
    return [command for command in commands if command]


def options(
    words: list[Word],
    short_with_value: str,
    long_with_value: tuple[str, ...],
    short_optional: str = "",
) -> Options:
    """Options as getopt reads them: bundled letters, --name=value, -- as the end."""
    found = Options()
    i = 0
    while i < len(words):
        word = words[i]
        text = word.text
        i += 1
        if text == "--":
            found.operands += words[i:]
            break
        if text.startswith("--"):
            name, equals, value = text.partition("=")
            if not equals and name in long_with_value:
                if i >= len(words):
                    raise NotUnderstood(f"{name} needs a value")
                value = words[i].text
                i += 1
            found.flags.append((name, value))
        elif text.startswith("-") and len(text) > 1:
            letters = text[1:]
            while letters:
                letter, letters = letters[0], letters[1:]
                if letter in short_optional:
                    found.flags.append(("-" + letter, letters))
                    letters = ""
                elif letter in short_with_value:
                    if not letters:
                        if i >= len(words):
                            raise NotUnderstood(f"-{letter} needs a value")
                        letters = words[i].text
                        i += 1
                    found.flags.append(("-" + letter, letters.removeprefix("=")))
                    letters = ""
                else:
                    found.flags.append(("-" + letter, ""))
        else:
            found.operands.append(word)
    return found
