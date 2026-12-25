"""What copyloss says about commands people really type. bench/compare.py checks the rules
themselves against the real programs."""

from __future__ import annotations

import json
import os
import subprocess
import sys

import pytest

from copyloss import TRAITS, NotUnderstood, better, count, explain, folder
from copyloss.cli import main
from copyloss.words import BETTER

linux = pytest.mark.skipif(not hasattr(os, "listxattr"), reason="Linux only")
ALWAYS_LOST_BY_A = {"hardlink", "acl", "xattr", "capability", "sparse"}


def test_rsync_archive_is_not_everything():
    assert explain("rsync -a a/ b/").lost == ALWAYS_LOST_BY_A
    assert explain("rsync -aHAXS a/ b/").lost == set()


def test_the_account_on_the_far_side_counts():
    assert "owner" in explain("rsync -a a/ me@host:/b", root=True).lost
    assert "owner" not in explain("rsync -a a/ root@host:/b", root=False).lost
    assert "owner" not in explain("rsync -a me@host:/a b", root=True).lost


def test_a_star_leaves_hidden_files_out():
    assert explain("cp -a a/* b").lost == {"hidden"}
    assert explain("cp -a 'a/*' b").lost == set()
    assert explain("cp -a a/. b").lost == set()


def test_tar_needs_the_option_on_both_sides():
    both = "tar --acls -cf t a && tar --acls -xf t"
    assert "acl" not in explain(both).lost
    assert "acl" in explain("tar --acls -cf t a && tar -xf t").lost
    assert "capability" in explain("tar --xattrs -cf t a && tar --xattrs -xf t").lost


def test_the_command_is_found_in_a_line():
    assert explain("cd /x && sudo nice -n 19 rsync -a a b >/dev/null 2>&1").tool == "rsync"
    assert explain("0 3 * * * root /usr/bin/rsync -a a/ b/ >> /log 2>&1", root=False).root
    assert explain("for d in a b; do cp -r $d /x; done").tool == "cp"
    assert explain("$ cp -r a b").tool == "cp"
    assert explain("# nightly\ncp -a a b").lost == set()


def test_who_runs_it_is_read_from_the_line():
    assert explain("sudo cp -a a b", root=False).lost == set()
    assert explain("sudo cp -a a b", root=False).notes == ["sudo"]
    assert "owner" in explain("sudo -u bob cp -a a b", root=True).lost
    assert "owner" in explain("tar cf - a | ssh me@host 'tar xf -'", root=True).lost
    assert "owner" not in explain("tar cf - a | ssh me@host 'sudo tar xf -'", root=False).lost
    assert "owner" not in explain("tar cf - a | sudo tar xf -", root=False).lost


def test_tar_does_not_unpack_everything_from_a_pipe():
    assert explain("tar czf - a | ssh host tar xf -").nothing
    assert not explain("tar czf - a | ssh host tar xzf -").nothing
    assert not explain("tar czf a.tgz a && tar xf a.tgz").nothing


def test_chown_and_chmod_replace_what_was_there():
    assert {"owner", "group"} <= explain("rsync -a --chown=www:www a b").lost
    assert explain("rsync -aHAXS --chmod=D755,F644 a b").lost == {"mode", "setuid", "setgid", "acl"}


@pytest.mark.parametrize(
    ("line", "own"),
    [
        ("rsync -avz src/ me@host:/b/", "rsync -aHAXSvz src/ me@host:/b/"),
        ("cp -r src/* dst/", "cp -a src/. dst/"),
        ("rsync -a src/* dst/", "rsync -aHAXS src/ dst/"),
        ("cp -rv 'a b' c", "cp -av 'a b' c"),
        ("0 3 * * * rsync -a * /b", "0 3 * * * rsync -aHAXS ./ /b"),
        ("cp a b", "cp -a a b"),
        ("rsync -a --no-perms a/ b/", BETTER["rsync"]),
        ("scp -r a h:b", BETTER["scp"]),
    ],
)
def test_the_command_is_corrected(line, own):
    assert better(line)[0] == own


@pytest.mark.parametrize(
    "line", ["cp a b", "rsync a b", "scp a b:", "zip a.zip b", "rsync -an a b"]
)
def test_commands_that_copy_no_folder(line):
    assert explain(line).nothing


@pytest.mark.parametrize(
    "line",
    [
        "",
        "ls",
        "rsync --chmod=u+w -a a b",
        "rsync --chmod=600 -a a b",
        "cp -Z a b",
        "cp 'a",
        "tar tf a",
    ],
)
def test_no_answer_is_better_than_a_guess(line):
    with pytest.raises(NotUnderstood):
        explain(line)


@pytest.mark.parametrize("tool", BETTER)
def test_the_advice_is_better(tool):
    assert explain(BETTER[tool].replace("\n", " && ").replace("SRC/", "a/")).lost == set()


def test_command_line(capsys, tmp_path):
    assert main(["--root", "rsync -a a/ b/"]) == 1
    said = capsys.readouterr().out
    assert "Left behind (5)" in said and "rsync -aHAXS a/ b/" in said
    assert main(["--root", "cp -a a b"]) == 0
    assert "Nothing on the list is left behind." in capsys.readouterr().out
    assert main(["cp", "x"]) == 2
    assert main(["--json", "--user", "cp -r a b"]) == 1
    capsys.readouterr()
    assert main(["--json", "--root", "zip -r a.zip b"]) == 1
    answer = json.loads(capsys.readouterr().out)
    assert set(answer["lost"]) | set(answer["kept"]) == set(TRAITS)
    assert main(["--in", str(tmp_path / "none"), "cp -r a b"]) == 2
    capsys.readouterr()
    assert main(["--root", "rsync -a a me@host:b"]) == 1
    assert "run by an ordinary user" in capsys.readouterr().out
    assert main(["cp a b"]) == 1
    assert "Nothing useful is copied" in capsys.readouterr().out


@linux
def test_counting_a_folder(capsys, tmp_path):
    there = tmp_path / "a"
    there.mkdir()
    (there / "one").write_text("1")
    os.link(there / "one", there / "two")
    (there / ".env").write_text("x")
    (there / "logs").mkdir()
    found = count.count(there)
    assert (found["hardlink"], found["hidden"], found["empty"]) == (2, 1, 1)
    assert main(["--root", "--in", str(there), "rsync -a a/ b/"]) == 1
    said = capsys.readouterr().out
    assert "hard links  (2 here)" in said and "Also lost, but there is none" in said
    os.unlink(there / "two")
    assert main(["--root", "--in", str(there), "rsync -a a/ b/"]) == 0


@linux
def test_the_sample_folder_sees_a_perfect_and_an_empty_copy(tmp_path):
    folder.make(tmp_path / "a")
    assert not any(folder.look(tmp_path / "a", tmp_path / "none").values())


@linux
def test_try_runs_a_real_command(capsys):
    assert main(["try", "cp -r {src} {dst}"]) == 1
    said = capsys.readouterr().out
    assert "hard links" in said and "the date of a file" in said and "empty folders" not in said
    assert main(["try", "cp -r a b"]) == 2
    assert main(["try", "true {src} {dst}"]) == 2


@linux
def test_try_with_archive_keeps_all(capsys):
    assert main(["try", "cp -a {src} {dst}"]) == 0


@linux
def test_a_reader_that_stops_early():
    line = f"{sys.executable} -u -m copyloss 'cp -r a b' | head -1"
    done = subprocess.run(["bash", "-c", line], capture_output=True, text=True, check=True)
    assert done.stdout == "cp -r a b\n" and not done.stderr
