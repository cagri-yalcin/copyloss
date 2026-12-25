# CopyLoss

**What does your copy command leave behind?** Paste a `cp`, `rsync`, `scp`, `tar` or `zip` command and see what does not arrive in the copy.

![tests](https://github.com/cagri-yalcin/copyloss/actions/workflows/tests.yml/badge.svg)
![license](https://img.shields.io/badge/license-MIT-blue)

**[Try it in your browser](https://cagri-yalcin.github.io/copyloss/)** (nothing to install, the command is not sent anywhere)

![The page: a folder on the left, its copy on the right, with what got lost in red](docs/demo.png)

The `a` in `rsync -a` stands for archive. It still leaves five things behind, and says nothing about it:

```console
$ copyloss --root 'rsync -a src/ /backup/src/'
rsync -a src/ /backup/src/
run by root

Left behind (5)
  hard links
      two names of one file become two files: more space, and a change to one no
      longer shows in the other
  access lists (ACL)
      people who were let in one by one are locked out, and `ls -l` does not show
      why
  extended attributes
      labels that programs keep on files are gone
  capabilities
      a web server allowed to use port 80 without being root is not allowed any more
  holes in sparse files
      a disk image or database file that takes 1 GB can take its full 100 GB

Keeps more
  rsync -aHAXS src/ /backup/src/
```

## Install

Python 3.10 or newer, no other packages:

```console
$ pipx install git+https://github.com/cagri-yalcin/copyloss
```

## Use

Paste the line as it is: with `sudo`, out of a crontab, or as `tar … | ssh host tar …`. Where it can, CopyLoss gives your own command back, corrected.

| | |
|---|---|
| `copyloss 'COMMAND'` | what the command loses |
| `copyloss --user 'COMMAND'` | the same, run by an ordinary user (`--root` for root; a `sudo` in the command counts too) |
| `copyloss --in /srv 'COMMAND'` | how many files in `/srv` that touches; no file is opened |
| `copyloss try 'COMMAND {src} {dst}'` | runs **any** command on a small sample folder and looks at the copy |
| `copyloss --json 'COMMAND'` | for scripts |

The exit code is 0 when nothing is lost, 1 when something is, 2 when there is no answer.

`try` is for programs CopyLoss does not know. It really runs what you give it:

```console
$ sudo copyloss try 'busybox cp -a {src} {dst}'
```

## Things that surprised me

- **`tar --xattrs` on both sides still loses capabilities.** Unpacking puts back `user.*` only; it takes `--xattrs-include='*'` as well.
- **`cp -a src/* dst` loses `.env`**, though `-a` keeps everything else. The shell's `*` skips names that start with a dot.
- **`rsync -a … me@host:` does not keep the owner,** even when root runs it here. The account on the other side writes the files.
- **`zip -X` changes file dates.** What is left is the DOS date, which knows even seconds only and no time zone. On a machine set to Istanbul time, a file from the winter of 2001 came back a whole hour off.

## How it is checked

The rules were not copied from manuals. `bench/compare.py` makes a folder with one of each of the 19 things, writes random commands, runs the real programs as root and as an ordinary user, looks at every copy, and compares that with what CopyLoss said.

```console
$ sudo python bench/compare.py 500 20261227
cp     1000 runs, 0 different
rsync  1000 runs, 0 different
scp    1000 runs, 0 different
tar    1000 runs, 0 different
zip    1000 runs, 0 different
```

That is Ubuntu 24.04 (coreutils 9.4, rsync 3.2.8, tar 1.35, OpenSSH 9.6, zip 3.0). The same runs with new commands on every push, on Ubuntu 22.04 too (its `scp` is left out, see below). `scp` is the real one with the real SFTP server, joined without a network. The page has its own copy of the rules in JavaScript; a test compares over 20,000 answers of the two.

## Limits

- It counts on Linux on both sides and on a disk that can hold all of this (ext4, xfs, btrfs). FAT, exFAT, NTFS and many network shares lose more.
- It counts on GNU `cp` and `tar` and on a umask of 022. Before version 9, `cp --preserve=ownership` kept the permissions as well; the answer is for the newer one. macOS and BusyBox have programs with the same names that behave differently.
- An option it does not know (`cp --copy-contents`, `tar --transform`) gets no answer instead of a guess.
- `scp` is counted as OpenSSH 9.0 and later do it, over SFTP; `-O` asks for the old way.
- Not on the list, because hardly any program keeps them: creation dates, `chattr` flags. SELinux labels are not on it either.
- What `--exclude` leaves out is mentioned, not worked out.

## Before this

[Backup Bouncer](https://github.com/n8gray/Backup-Bouncer) (2007) tests copy programs on a Mac, and the author of [dar](http://dar.linux.free.fr/doc/benchmark.html) keeps a table of what backup programs restore. CopyLoss answers for the options in *your* command, before you run it.

## Türkçe özet

Bir kopyalama ya da yedekleme komutunun neyi sessizce kaybettiğini gösterir. Komutu [sayfaya](https://cagri-yalcin.github.io/copyloss/) yapıştırın; solda klasörü, sağda kopyasını, kaybolanları kırmızıyla görürsünüz. Cevaplar, gerçek programlarla yapılan binlerce rastgele denemeyle karşılaştırıldı.

---

Developed with Claude (AI); every claim above is backed by a test or by a command you can run. MIT licence.
