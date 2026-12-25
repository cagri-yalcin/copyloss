"""Random commands, run by the real programs, against what copyloss says about them.

    sudo python bench/compare.py [COMMANDS] [SEED] [TOOL ...]

Every command is run on a folder that was made for it, once as root and once as an
ordinary user (uid 1000 with a second group), and the copy is looked at.
"""

from __future__ import annotations

import collections
import concurrent.futures
import os
import random
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))
from copyloss import better, explain, folder  # noqa: E402

PERSON = (1000, 1000, 2000)
AS_PERSON = ["setpriv", "--reuid=1000", "--regid=1000", "--groups=2000"]
SSH = """#!/bin/bash
# stands in for ssh: runs what scp wants to run on the other side here, without a network
while [ $# -gt 0 ]; do case "$1" in
  -s) sub=1; shift;; -o|-l|-p|-i|-c|-F|-J) shift 2;; -*) shift;; *) break;; esac; done
shift
[ "$1" = sftp ] && exec /usr/lib/openssh/sftp-server
exec bash -c "$*"
"""


def pick(rng: random.Random, choices: list[str], most: int) -> list[str]:
    return rng.sample(choices, rng.randint(0, most))


def bundle(rng: random.Random, letters: str, must: str = "") -> str:
    chosen = [c for c in letters if rng.random() < 0.4] + list(must)
    rng.shuffle(chosen)
    return "-" + "".join(chosen) if chosen else ""


def command(tool: str, rng: random.Random) -> str:
    if tool == "cp":
        kinds = ["mode", "ownership", "timestamps", "links", "xattr", "all"]
        some = ",".join(rng.sample(kinds, rng.randint(1, 3)))
        words = [rng.choice(["-r", "-a", "-R", "-rp", "-dR"]), bundle(rng, "pdLPvfu")]
        words += pick(
            rng,
            [
                f"--preserve={some}",
                f"--no-preserve={rng.choice(kinds[:5])}",
                "--preserve",
                f"--sparse={rng.choice(['always', 'never', 'auto'])}",
                "-a",
                "-L",
            ],
            2,
        )
        if rng.random() < 0.15:
            return "mkdir out; cp " + " ".join(filter(None, words)) + " ../src/* out/"
        return (
            "cp " + " ".join(filter(None, words)) + rng.choice([" ../src", " -T ../src"]) + " out"
        )
    if tool == "rsync":
        words = [rng.choice(["-r", "-a", "-a", "-av"]), bundle(rng, "lptgoDHAXSOLvzhcu")]
        words += pick(
            rng,
            [
                "--no-perms",
                "--no-p",
                "--no-o",
                "--no-g",
                "--no-t",
                "--no-links",
                "--no-specials",
                "--numeric-ids",
                "--delete",
                "--inplace",
                "--acls",
                "--xattrs",
                "--hard-links",
                "--sparse",
                "--safe-links",
                "--partial",
                "--no-D",
                "--exclude=nothing-here",
                rng.choice(["--chown=40001:40002", "--chown=:40002", "--chown=40001"]),
                "--chmod=D755,F644",
                "--chmod=750",
                "--chmod=F755",
                "-e ssh",
            ],
            3,
        )
        source = " ../src/* out/" if rng.random() < 0.15 else " ../src/ out/"
        return "rsync " + " ".join(filter(None, words)) + source
    if tool == "scp":
        words = [bundle(rng, "pqCO", "r")]
        return "scp " + " ".join(words) + " ../src there:$PWD/out"
    attributes = [
        "--xattrs",
        "--acls",
        "--xattrs-include='*'",
        "--xattrs-include='user.*'",
        "--xattrs-include='security.capability'",
        "--no-xattrs",
        "--no-acls",
    ]
    if tool == "tar":
        made = pick(
            rng,
            [
                *attributes,
                "-S",
                "-h",
                "--hard-dereference",
                "--format=posix",
                "--format=gnu",
                "-z",
                "--numeric-owner",
                "-H pax",
                "--one-file-system",
            ],
            4,
        )
        taken = pick(
            rng,
            [
                *attributes,
                "-p",
                "--same-owner",
                "--no-same-owner",
                "--no-same-permissions",
                "-m",
                "--numeric-owner",
                "--same-permissions",
                "-S",
            ],
            4,
        )
        if rng.random() < 0.2:
            return (
                "mkdir out; tar "
                + " ".join(["-cf -", *made, "-C ../src ."])
                + " | tar "
                + " ".join(["xf -", *taken, "-C out"])
            )
        return (
            "tar "
            + " ".join([*made, "-cf a.tar -C ../src ."])
            + "; mkdir out && tar "
            + " ".join([*taken, "-xf a.tar -C out"])
        )
    if tool == "zip":
        return (
            "here=$PWD; cd ../src; zip " + bundle(rng, "yXDq9", "r") + " $here/a.zip . ; cd $here; "
            "unzip "
            + " ".join(filter(None, [bundle(rng, "XKqoD"), rng.choice(["", "-DD"])]))
            + " a.zip -d out"
        )
    raise SystemExit(f"no such tool: {tool}")


def also_better(line: str) -> str:
    """The corrected command in place of the first one, to see that it keeps what we promise."""
    own = better(line)[0]
    return line if "SRC" in own else own


def run(line: str, root: bool) -> tuple[set[str], str]:
    """The traits that did not arrive, with what the program had to say."""
    base = Path(
        tempfile.mkdtemp(prefix="copyloss-", dir=os.environ.get("COPYLOSS_TMP", "/var/tmp"))
    )
    try:
        os.chmod(base, 0o755)
        missing = folder.make(base / "src", None if root else PERSON)
        assert not missing, missing
        work = base / "work"
        work.mkdir()
        os.chmod(work, 0o777)
        ssh = base / "ssh"
        ssh.write_text(SSH)
        os.chmod(ssh, 0o755)
        done = subprocess.run(
            [*([] if root else AS_PERSON), "bash", "-c", "umask 022\n" + line.replace("scp ", f"scp -S {ssh} ")],
            cwd=work, stdin=subprocess.DEVNULL, capture_output=True, timeout=60,
            env={**os.environ, "HOME": str(work), "LC_ALL": "C.UTF-8"},
        )  # fmt: skip
        there = folder.look(base / "src", work / "out")
        said = (done.stdout[-300:] + done.stderr[-700:]).decode(errors="replace")
        return {trait for trait, kept in there.items() if not kept}, said
    finally:
        shutil.rmtree(base)


def old_cp() -> bool:
    said = subprocess.run(["cp", "--version"], capture_output=True, text=True, check=True).stdout
    return int(said.split("\n")[0].split()[-1].split(".")[0]) < 9


def main() -> int:
    if os.geteuid() != 0:
        raise SystemExit("this needs root: it makes files that belong to other people")
    numbers = [int(a) for a in sys.argv[1:] if a.isdigit()]
    count, seed = (numbers + [40, 1][len(numbers) :])[:2]
    tools = [a for a in sys.argv[1:] if not a.isdigit()] or ["cp", "rsync", "scp", "tar", "zip"]
    wrong = 0
    old = old_cp()
    for tool in tools:
        rng = random.Random(f"{tool} {seed}")
        lines = [command(tool, rng) for _ in range(count)]
        lines = [also_better(line) if n % 4 == 3 else line for n, line in enumerate(lines)]
        tries = [(line, root) for line in lines for root in (True, False)]
        apart: collections.Counter[str] = collections.Counter()
        shown = 0
        with concurrent.futures.ThreadPoolExecutor(os.cpu_count() or 2) as pool:
            for (line, root), (lost, said) in zip(
                tries, pool.map(lambda t: run(*t), tries), strict=True
            ):
                answer = explain(line, root=root)
                if old and tool == "cp" and answer.lost - lost == {"mode"} and "owner" in line:
                    answer.lost.discard("mode")  # README, Limits: cp before version 9
                if answer.nothing:
                    answer.lost = set(folder.look(Path("/nowhere"), Path("/nowhere")))
                if answer.lost != lost:
                    wrong += 1
                    apart.update(answer.lost ^ lost)
                    if shown < 6:
                        shown += 1
                        print(f"  {'root' if root else 'user'}: {line}")
                        print(
                            f"    only said {sorted(answer.lost - lost)}, only real {sorted(lost - answer.lost)}"
                        )
                        print("    " + said.strip()[-200:].replace("\n", " / "))
        print(
            f"{tool:6} {len(tries)} runs, {sum(apart.values()) and 'different: ' + str(dict(apart)) or '0 different'}",
            flush=True,
        )
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
