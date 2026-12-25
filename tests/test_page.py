"""The page has its own copy of the rules, in JavaScript. It has to give the same answers."""

from __future__ import annotations

import json
import random
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from copyloss import TRAITS, NotUnderstood, better, explain
from copyloss.words import BETTER, MEANING, NOTES

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / "bench"))
from compare import command  # noqa: E402

ODD = [
    "", "ls", "cp a b", "cp -r a", "cp -r 'a b' c", "cp -r 'a b", "cp --preserve=nonsense -r a b",
    "sudo nice -n 19 rsync -a a/ b/", "A=1 cp -a a b", "/usr/bin/cp -r a/* b", "cp -r a/'*' b",
    "rsync -a a/ me@host:/b", "rsync -a a/ root@host:/b", "rsync -a me@host:/a b", "rsync -avn a b",
    "rsync -a --rsync-path='sudo rsync' a me@host:b", "rsync --chmod=D755 -a a b", "rsync -e", "tar",
    "rsync -a --exclude '*.log' a/ b/ > log 2>&1 # nightly", "rsync -am a b", "scp -r a b:c",
    "scp a b:c", "scp -rP 22 a me@b:c", "tar czf a.tgz b/*", "tar xzf a.tgz", "tar -tf a.tar",
    "tar c a | ssh me@host 'tar x -C /b'", "tar --format=ustar -cf a b", "tar cf", "zip a.zip b",
    "zip -r a.zip b", "unzip a.zip", "zip -rj a b", "zip -r a . -x '*.git*'; unzip -DD a -d b",
    "cp -t b -r a/*", "cp -r a/.* b", "cp -r a\\ b c", "cp \\\n -r a b", 'cp -r "a\\"b" c',
    "tar --xattrs --xattrs-include='[u]*' -cf a b", "ls && cp -a a b", "mysqldump x | gzip > y",
]  # fmt: skip


def python(line: str, root: bool) -> dict[str, object]:
    try:
        loss = explain(line, root)
    except NotUnderstood as problem:
        return {"problem": str(problem)}
    return {
        "tool": loss.tool, "lost": sorted(loss.lost), "notes": loss.notes,
        "nothing": loss.nothing, "root": loss.root,
        "better": better(line, root)[0], "still": sorted(better(line, root)[1]),
    }  # fmt: skip


@pytest.mark.skipif(not shutil.which("node"), reason="needs Node")
def test_the_page_says_the_same():
    rng = random.Random(7)
    lines = (
        ODD
        + (HERE / "typed.txt").read_text().splitlines()
        + [command(t, rng) for t in ("cp", "rsync", "scp", "tar", "zip") for _ in range(2000)]
    )
    asked = [(line, root) for line in lines for root in (True, False)]
    script = f"""
      import {{ better, explain, NotUnderstood, TRAITS, MEANING, BETTER, NOTES }} from "{(HERE.parent / "site/copyloss.js").as_uri()}";
      let text = ""; for await (const part of process.stdin) text += part;
      const answer = JSON.parse(text).map(([line, root]) => {{
        try {{ const l = explain(line, root);
          return {{ tool: l.tool, lost: [...l.lost].sort(), notes: l.notes, nothing: l.nothing, root: l.root,
            better: better(line, root)[0], still: [...better(line, root)[1]].sort() }};
        }} catch (e) {{ if (!(e instanceof NotUnderstood)) throw e; return {{ problem: e.message }}; }}
      }});
      console.log(JSON.stringify({{ answer, TRAITS, MEANING, BETTER, NOTES }}));
    """
    done = subprocess.run(
        ["node", "--input-type=module", "-e", script],
        input=json.dumps(asked), capture_output=True, text=True, check=True,
    )  # fmt: skip
    page = json.loads(done.stdout)
    for (line, root), said in zip(asked, page["answer"], strict=True):
        assert said == python(line, root), (line, root)
    assert page["TRAITS"] == list(TRAITS) == list(MEANING)
    assert page["MEANING"] == {trait: list(pair) for trait, pair in MEANING.items()}
    assert (page["BETTER"], page["NOTES"]) == (BETTER, NOTES)
