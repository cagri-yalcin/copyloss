// The same rules as src/copyloss/{shell,tools,__init__}.py. tests/ and bench/ hold the two
// against each other on thousands of commands.

export const TRAITS = [
  "hidden", "empty", "link", "dangling", "hardlink", "mode", "setuid", "setgid", "owner",
  "group", "time", "fraction", "foldertime", "acl", "xattr", "capability", "sparse", "pipe",
  "name",
];

export class NotUnderstood extends Error {}

const words = (text) => new Set(text.split(" "));
const letters = (text) => new Set(text);

export function split(line) {
  const commands = [[]];
  let text = "", started = false, glob = false, quote = "", i = 0;
  const end = () => {
    if (started) commands.at(-1).push({ text, glob });
    text = ""; started = false; glob = false;
  };
  while (i < line.length) {
    const c = line[i];
    if (quote) {
      if (c === quote) quote = "";
      else if (c === "\\" && quote === '"' && i + 1 < line.length && '"\\$`'.includes(line[i + 1])) text += line[++i];
      else text += c;
    } else if (c === "'" || c === '"') {
      quote = c; started = true;
    } else if (c === "\\") {
      i++;
      if (line[i] !== "\n") { text += line[i] ?? ""; started = true; }
    } else if (c === "#" && !started) {
      while (i < line.length && line[i] !== "\n") i++;
      continue;
    } else if (" \t\r()".includes(c)) {
      end();
    } else if ("|&;\n".includes(c) && !(c === "&" && text.endsWith(">"))) {
      end();
      if (["&&", "||"].includes(line.slice(i, i + 2))) i++;
      commands.push([]);
    } else if (c === "<" || c === ">") {
      if (/^\d+$/.test(text)) { text = ""; started = false; }
      end();
      while (i < line.length && "<>&".includes(line[i])) i++;
      while (line[i] === " ") i++;
      while (i < line.length && !" \t\r()|&;\n<>".includes(line[i])) i++;
      continue;
    } else {
      glob ||= c === "*";
      text += c; started = true;
    }
    i++;
  }
  if (quote) throw new NotUnderstood("a quotation mark is not closed");
  end();
  return commands.filter((command) => command.length);
}

function options(list, short, long) {
  const flags = [], operands = [];
  let i = 0;
  while (i < list.length) {
    const word = list[i++];
    const t = word.text;
    if (t === "--") { operands.push(...list.slice(i)); break; }
    if (t.startsWith("--")) {
      const at = t.indexOf("=");
      const name = at < 0 ? t : t.slice(0, at);
      let value = at < 0 ? "" : t.slice(at + 1);
      if (at < 0 && long.has(name)) {
        if (i >= list.length) throw new NotUnderstood(`${name} needs a value`);
        value = list[i++].text;
      }
      flags.push([name, value]);
    } else if (t.startsWith("-") && t.length > 1) {
      let rest = [...t.slice(1)];
      while (rest.length) {
        const letter = rest.shift();
        if (short.includes(letter)) {
          let value = rest.join("");
          if (!value) {
            if (i >= list.length) throw new NotUnderstood(`-${letter} needs a value`);
            value = list[i++].text;
          }
          flags.push(["-" + letter, value.replace(/^=/, "")]);
          rest = [];
        } else flags.push(["-" + letter, ""]);
      }
    } else operands.push(word);
  }
  return {
    flags, operands,
    has: (...names) => flags.some(([name]) => names.includes(name)),
    values: (...names) => flags.filter(([name]) => names.includes(name)).map(([, value]) => value),
  };
}

const unknown = (tool, name) => new NotUnderstood(`${tool}: I cannot answer for ${name}`);
const fresh = (tool, root) => ({ tool, lost: new Set(), notes: [], nothing: "", root });
const lose = (loss, ...traits) => traits.forEach((trait) => loss.lost.add(trait));
const starred = (sources) => {
  const last = sources.filter((w) => w.glob).map((w) => w.text.split("/").at(-1));
  return last.some((name) => name.startsWith("*")) && !last.some((name) => name.startsWith("."));
};

function farSide(given, root, loss) {
  const target = given.operands.at(-1)?.text ?? "";
  const colon = target.indexOf(":");
  const before = target.slice(0, Math.max(colon, 0));
  if (colon < 0 || before.includes("/")) return root;
  if (given.values("--rsync-path").some((value) => value.includes("sudo"))) root = true;
  else if (before.includes("@")) root = before.slice(0, before.lastIndexOf("@")) === "root";
  else return root;
  loss.notes.push(root ? "far-root" : "far-user");
  loss.root = root;
  return root;
}

// cp
const CP_QUIET = words("--backup --debug --force --interactive --keep-directory-symlink --no-clobber --no-target-directory --one-file-system --parents --reflink --remove-destination --strip-trailing-slashes --suffix --target-directory --update --verbose -S -T -b -f -i -n -t -u -v -x");
const CP_KINDS = ["mode", "ownership", "timestamps", "links", "context", "xattr"];

function cp(list, root) {
  const given = options(list, "tS", words("--target-directory --suffix --no-preserve --sparse"));
  const loss = fresh("cp", root);
  let recursive = false, follow = false, sparse = "auto";
  const keep = new Set();
  const kinds = (value) => value.split(",").flatMap((kind) => {
    if (kind === "all") return CP_KINDS;
    if (CP_KINDS.includes(kind)) return [kind];
    throw unknown("cp", `--preserve=${kind}`);
  });
  const add = (names) => names.forEach((name) => keep.add(name));
  for (const [name, value] of given.flags) {
    if (["-r", "-R", "--recursive"].includes(name)) recursive = true;
    else if (["-a", "--archive"].includes(name)) { recursive = true; follow = false; add(CP_KINDS); }
    else if (name === "-p" || (name === "--preserve" && !value)) add(["mode", "ownership", "timestamps"]);
    else if (name === "--preserve") add(kinds(value));
    else if (name === "--no-preserve") kinds(value).forEach((kind) => keep.delete(kind));
    else if (name === "-d") { follow = false; add(["links"]); }
    else if (["-P", "--no-dereference", "-H"].includes(name)) follow = false;
    else if (["-L", "--dereference"].includes(name)) follow = true;
    else if (name === "--sparse") sparse = value;
    else if (!CP_QUIET.has(name)) throw unknown("cp", name);
  }
  if (!recursive) {
    loss.nothing = "cp leaves every folder out unless it is told -r or -a";
    return loss;
  }
  if (starred(given.has("-t", "--target-directory") ? given.operands : given.operands.slice(0, -1))) lose(loss, "hidden");
  if (follow) lose(loss, "link", "dangling");
  if (!keep.has("links")) lose(loss, "hardlink");
  if (!keep.has("mode")) lose(loss, "mode", "setuid", "setgid", "acl");
  if (!keep.has("ownership")) lose(loss, "owner", "group");
  if (!keep.has("timestamps")) lose(loss, "time", "fraction", "foldertime");
  if (!keep.has("xattr")) lose(loss, "xattr", "capability");
  if (sparse === "never") lose(loss, "sparse");
  if (!root) lose(loss, "owner", "capability");
  return loss;
}

// rsync
const RSYNC_LETTERS = {
  r: "recursive", l: "links", L: "copy-links", p: "perms", t: "times", g: "group", o: "owner",
  H: "hard-links", A: "acls", X: "xattrs", S: "sparse", O: "omit-dir-times", n: "dry-run",
};
const RSYNC_KNOWN = new Set([...Object.values(RSYNC_LETTERS), "specials"]);
const RSYNC_QUIET_LETTERS = letters("046BCEFJKMNPRTUWbcefhikmqsuvxyz");
const RSYNC_VALUE = words("--chown --chmod --address --backup-dir --block-size --bwlimit --checksum-choice --compare-dest --compress-choice --compress-level --contimeout --copy-dest --debug --exclude --exclude-from --files-from --filter --iconv --include --include-from --info --link-dest --log-file --log-file-format --max-delete --max-size --min-size --modify-window --out-format --outbuf --partial-dir --password-file --port --remote-option --rsh --rsync-path --skip-compress --sockopts --stop-after --suffix --temp-dir --timeout");
const RSYNC_QUIET = words("--8-bit-output --append --append-verify --atimes --backup --blocking-io --checksum --compress --copy-dirlinks --copy-unsafe-links --crtimes --cvs-exclude --delay-updates --devices --executability --force --fsync --fuzzy --human-readable --ignore-errors --ignore-existing --ignore-times --inplace --ipv4 --ipv6 --itemize-changes --keep-dirlinks --mkpath --msgs2stderr --no-compress --no-devices --no-human-readable --no-implied-dirs --no-inc-recursive --no-motd --no-relative --no-whole-file --numeric-ids --old-args --omit-link-times --one-file-system --open-noatime --partial --progress --protect-args --prune-empty-dirs --quiet --relative --remove-source-files --safe-links --secluded-args --size-only --stats --update --verbose --whole-file");
const RSYNC_SKIPS = words("--cvs-exclude --exclude --exclude-from --files-from --filter --include --include-from --max-size --min-size -C -F -f");

function chosenBy(name, value) {
  if (name === "--chown") {
    const at = value.indexOf(":");
    const user = at < 0 ? value : value.slice(0, at);
    const group = at < 0 ? "" : value.slice(at + 1);
    return [...(user ? ["owner", "names"] : []), ...(group ? ["group"] : [])];
  }
  return value.split(",").flatMap((part) => {
    if (!/^[DF]?[0-7]{3}$/.test(part)) throw unknown("rsync", `--chmod=${value}`);
    if (part[0] !== "F" && part.at(-3) !== "7") throw unknown("rsync", `--chmod=${value}, which locks the folders`);
    return [...(part[0] === "D" ? [] : ["mode", "setuid", "acl"]), ...(part[0] === "F" ? [] : ["setgid"])];
  });
}

function rsync(list, root) {
  const given = options(list, "efBTM", RSYNC_VALUE);
  const loss = fresh("rsync", root);
  root = farSide(given, root, loss);
  const on = {};
  const chosen = [];
  for (const [name, value] of given.flags) {
    const bare = name.slice(name.startsWith("--") ? 2 : 1);
    const off = name.startsWith("--no-") ? name.slice(5) : "";
    if (name === "-a" || name === "--archive") {
      for (const part of ["recursive", "links", "perms", "times", "group", "owner", "specials"]) on[part] = true;
    } else if (name === "-D") on.specials = true;
    else if (name === "--no-D") on.specials = false;
    else if (off in RSYNC_LETTERS) on[RSYNC_LETTERS[off]] = false;
    else if (RSYNC_KNOWN.has(off)) on[off] = false;
    else if (name.startsWith("--") && RSYNC_KNOWN.has(bare)) on[bare] = true;
    else if (!name.startsWith("--") && bare in RSYNC_LETTERS) on[RSYNC_LETTERS[bare]] = true;
    else if (name === "--chown" || name === "--chmod") chosen.push(...chosenBy(name, value));
    else if (name.startsWith("--delete") || RSYNC_QUIET.has(name) || RSYNC_VALUE.has(name)) { /* changes nothing here */ }
    else if (name.startsWith("--") || !RSYNC_QUIET_LETTERS.has(bare)) throw unknown("rsync", name + (value ? `=${value}` : ""));
    if (name === "--acls" || name === "-A") on.perms = true;
  }
  if (on["dry-run"]) {
    loss.nothing = "with -n rsync only says what it would do";
    return loss;
  }
  if (!on.recursive && !given.has("--files-from")) {
    loss.nothing = "rsync leaves every folder out unless it is told -r or -a";
    return loss;
  }
  if (given.flags.some(([name]) => RSYNC_SKIPS.has(name))) loss.notes.push("skips");
  if (starred(given.operands.slice(0, -1))) lose(loss, "hidden");
  if (on["copy-links"] || !on.links) lose(loss, "link", "dangling");
  if (!on["hard-links"]) lose(loss, "hardlink");
  if (!on.perms) lose(loss, "mode", "setuid", "setgid");
  if (!on.owner || !root) lose(loss, "owner");
  if (!on.group) lose(loss, "group");
  if (!on.times) lose(loss, "time", "fraction", "foldertime");
  if (on["omit-dir-times"]) lose(loss, "foldertime");
  if (!on.acls) lose(loss, "acl");
  if (!on.xattrs) lose(loss, "xattr", "capability");
  if (!root) lose(loss, "capability");
  if (!on.sparse) lose(loss, "sparse");
  if (!on.specials) lose(loss, "pipe");
  if (given.has("-m", "--prune-empty-dirs")) lose(loss, "empty");
  if (chosen.length) {
    if (chosen.includes("names") && !given.has("--numeric-ids")) lose(loss, "acl");
    lose(loss, ...chosen.filter((trait) => trait !== "names"));
    loss.notes.push("chosen");
  }
  return loss;
}

// scp
const SCP_QUIET = letters("346ABCDFJOPRSTXciloqsv");

function scp(list, root) {
  const given = options(list, "cDFiJloPSX", new Set());
  const loss = fresh("scp", root);
  root = farSide(given, root, loss);
  for (const [name] of given.flags) {
    if (name !== "-r" && name !== "-p" && !SCP_QUIET.has(name.slice(1))) throw unknown("scp", name);
  }
  if (!given.has("-r")) {
    loss.nothing = "scp leaves every folder out unless it is told -r";
    return loss;
  }
  if (starred(given.operands.slice(0, -1))) lose(loss, "hidden");
  lose(loss, "link", "dangling", "hardlink", "owner", "group", "fraction", "acl", "xattr", "capability", "sparse", "pipe");
  if (!given.has("-p")) lose(loss, "mode", "setuid", "setgid", "time", "foldertime");
  if (!given.has("-O")) lose(loss, "setuid", "setgid");
  else if (!root) lose(loss, "setuid");
  return loss;
}

// tar
const TAR_VALUE = "fCbTXHgKNVFLI";
const TAR_LONG_VALUE = words("--blocking-factor --checkpoint-action --directory --exclude --exclude-from --file --files-from --format --hole-detection --label --level --listed-incremental --newer --sort --strip-components --transform --use-compress-program --warning --xattrs-exclude --xattrs-include");
const TAR_QUIET = words("--absolute-names --anchored --auto-compress --blocking-factor --bzip2 --checkpoint --checkpoint-action --create --directory --exclude --exclude-caches --exclude-from --exclude-vcs --extract --file --files-from --get --gzip --hole-detection --ignore-failed-read --keep-newer-files --keep-old-files --label --lz4 --lzma --lzop --no-auto-compress --no-selinux --null --numeric-owner --occurrence --one-file-system --overwrite --preserve-order --same-order --selinux --skip-old-files --sort --strip-components --totals --unlink-first --use-compress-program --verbose --verify --warning --wildcards --xz --zstd");
const TAR_SKIPS = words("--exclude --exclude-caches --exclude-from --exclude-vcs -X");
const ATTRIBUTES = ["--acls", "--no-acls", "--xattrs", "--no-xattrs", "--xattrs-include"];

function match(pattern, name) {
  if (pattern.includes("[")) throw unknown("tar", `--xattrs-include=${pattern}`);
  if (!pattern) return !name;
  if (pattern[0] === "*") return match(pattern.slice(1), name) || (!!name && match(pattern, name.slice(1)));
  return !!name && (pattern[0] === "?" || pattern[0] === name[0]) && match(pattern.slice(1), name.slice(1));
}

const PACKERS = words("-z -j -J -I --gzip --bzip2 --xz --zstd --lzma --lz4 --lzop --use-compress-program");
const throughPipe = (given) => (given.values("-f", "--file").at(-1) ?? "-") === "-";
const packs = (given) => given.flags.some(([name]) => PACKERS.has(name));

function tarSide(list) {
  let all = list;
  if (all.length && !all[0].text.startsWith("-")) {
    const rest = all.slice(1);
    const bundle = [...all[0].text].map((letter) => {
      if (!TAR_VALUE.includes(letter)) return { text: "-" + letter };
      if (!rest.length) throw new NotUnderstood(`tar: ${letter} needs a value`);
      return { text: "-" + letter + rest.shift().text };
    });
    all = [...bundle, ...rest];
  }
  const given = options(all, TAR_VALUE, TAR_LONG_VALUE);
  if (given.has("-c", "--create")) return ["create", given];
  if (given.has("-x", "--extract", "--get")) return ["extract", given];
  return ["", given];
}

function tar(create, extract, root) {
  const both = Boolean(create?.length && extract?.length);
  const loss = fresh("tar", root);
  if (!create) { create = [{ text: "-cf" }, { text: "a.tar" }, { text: "folder" }]; loss.notes.push("assumed-tar-create"); }
  if (!extract) { extract = [{ text: "-xf" }, { text: "a.tar" }]; loss.notes.push("assumed-tar-extract"); }
  const read = (list) => {
    const given = tarSide(list)[1];
    const side = { given, acl: false, xattr: false, include: [] };
    for (const [name, value] of given.flags) {
      if (name === "--acls" || name === "--no-acls") side.acl = name === "--acls";
      else if (name === "--xattrs" || name === "--no-xattrs") side.xattr = name === "--xattrs";
      else if (name === "--xattrs-include") { side.xattr = true; side.include.push(value); }
    }
    return side;
  };
  const made = read(create), taken = read(extract);
  if (both && throughPipe(made.given) && throughPipe(taken.given) && packs(made.given) && !packs(taken.given)) {
    loss.nothing = "from a pipe, tar does not unpack a compressed archive without -z or the like";
    return loss;
  }
  let form = "gnu", follow = false, hard = false, sparse = false;
  for (const [name, value] of made.given.flags) {
    if (["-H", "--format", "--posix", "--old-archive", "--portability", "-o"].includes(name)) {
      form = name === "--posix" ? "posix" : name === "-H" || name === "--format" ? value : "v7";
      if (form === "pax") form = "posix";
      if (form !== "gnu" && form !== "posix") throw unknown("tar", `the ${form} format`);
    } else if (name === "-h" || name === "--dereference") follow = true;
    else if (name === "--hard-dereference") hard = true;
    else if (name === "-S" || name === "--sparse") sparse = true;
    else if (TAR_SKIPS.has(name)) { if (!loss.notes.includes("skips")) loss.notes.push("skips"); }
    else if (["--acls", "--xattrs", "--xattrs-include"].includes(name)) form = "posix";
    else if (name === "--no-acls" || name === "--no-xattrs") { /* read above */ }
    else if (!TAR_QUIET.has(name) && !(name.length === 2 && "cfCzjJavbTPlIpWV".includes(name[1]))) throw unknown("tar", name);
  }
  if (form === "gnu" && (made.acl || made.xattr)) {
    loss.nothing = "tar refuses --acls and --xattrs when --format=gnu comes after them";
    return loss;
  }
  if (starred(made.given.operands)) lose(loss, "hidden");
  let keepMode = root, keepOwner = root, touch = false;
  for (const [name] of taken.given.flags) {
    if (["-p", "--preserve-permissions", "--same-permissions"].includes(name)) keepMode = true;
    else if (name === "--no-same-permissions") keepMode = false;
    else if (name === "--same-owner") keepOwner = true;
    else if (name === "--no-same-owner" || name === "-o") keepOwner = false;
    else if (name === "-m" || name === "--touch") touch = true;
    else if (ATTRIBUTES.includes(name) || TAR_QUIET.has(name)) { /* read above */ }
    else if (!(name.length === 2 && "xfCzjJavbTPkUwIS".includes(name[1]))) throw unknown("tar", name);
  }
  if (follow) lose(loss, "link", "dangling");
  if (hard) lose(loss, "hardlink");
  if (!keepMode) {
    lose(loss, "setuid", "setgid");
    if (!taken.acl) lose(loss, "mode");
  }
  if (!keepOwner) lose(loss, "owner", "group");
  if (!root) lose(loss, "owner", "capability");
  if (form !== "posix") lose(loss, "fraction");
  if (touch) lose(loss, "time", "fraction", "foldertime");
  const passes = (side, otherwise, name) =>
    side.xattr && (side.include.length ? side.include : [otherwise]).some((pattern) => match(pattern, name));
  const stored = (name) => passes(made, "*", name) && passes(taken, "user.*", name);
  if (!(taken.acl ? made.acl : stored("system.posix_acl_access"))) lose(loss, "acl");
  if (!stored("user.copyloss")) lose(loss, "xattr");
  if (!stored("security.capability")) lose(loss, "capability");
  if (!sparse) lose(loss, "sparse");
  return loss;
}

// zip
const ZIP_QUIET = letters("0123456789PTbeginoqtuvx");
const UNZIP_QUIET = letters("CPdnoqux");

function zip(create, extract, root) {
  const loss = fresh("zip", root);
  if (!create) { create = [{ text: "-r" }, { text: "a.zip" }, { text: "folder" }]; loss.notes.push("assumed-zip-create"); }
  if (!extract) { extract = [{ text: "a.zip" }]; loss.notes.push("assumed-zip-extract"); }
  const made = options(create, "Ptnbxi", new Set());
  const taken = options(extract, "dPx", new Set());
  for (const [name] of made.flags) {
    const known = name.startsWith("--")
      ? ["--quiet", "--recurse-paths", "--symlinks"].includes(name)
      : ZIP_QUIET.has(name.slice(1)) || "ryXD".includes(name.slice(1));
    if (!known) throw unknown("zip", name);
  }
  for (const [name] of taken.flags) {
    const letter = name.slice(1);
    if (!UNZIP_QUIET.has(letter) && !["X", "K", "D"].includes(letter)) throw unknown("unzip", name);
  }
  if (!made.has("-r", "--recurse-paths")) {
    loss.nothing = "zip leaves what is inside a folder out unless it is told -r";
    return loss;
  }
  if (made.has("-x", "-i")) loss.notes.push("skips");
  if (starred(made.operands.slice(1))) lose(loss, "hidden");
  lose(loss, "hardlink", "fraction", "acl", "xattr", "capability", "sparse", "pipe", "name");
  if (!made.has("-y", "--symlinks")) lose(loss, "link", "dangling");
  if (!taken.has("-K")) lose(loss, "setuid", "setgid");
  if (made.has("-X") || !taken.has("-X")) lose(loss, "owner", "group");
  if (!root) lose(loss, "owner");
  if (made.has("-X")) lose(loss, "time", "foldertime");
  if (made.has("-D")) lose(loss, "empty", "foldertime", "setgid");
  const times = taken.flags.filter(([name]) => name === "-D").length;
  if (times) lose(loss, "foldertime");
  if (times > 1) lose(loss, "time");
  return loss;
}

// the line
const TOOLS = words("cp rsync scp tar gtar zip unzip");
const BEFORE = words("time nice ionice nohup env command exec");
const SHELL = words("do then else elif if while until ! {");
const SSH_VALUE = "BbcDEeFIiJLlmOoPpQRSWw";
const CRON = /^(?:[0-9*][0-9*,/-]*|[A-Za-z]{3}([,-][A-Za-z]{3})*)$/;
const base = (word) => word.text.split("/").at(-1);

function withoutTime(list) {
  let rest;
  if (list[0].text.startsWith("@") && list.length > 1) rest = list.slice(1);
  else if (list.length > 5 && /^[0-9*]/.test(list[0].text) && list.slice(0, 5).every((w) => CRON.test(w.text))) rest = list.slice(5);
  else return [list, null];
  if (rest.length > 1 && !TOOLS.has(base(rest[0])) && TOOLS.has(base(rest[1]))) return [rest.slice(1), rest[0].text === "root"];
  return [rest, null];
}

// [name, words, does root run it (null: not said), why]
function commands(line) {
  const out = [];
  const prompt = /^\s*([$#%>])\s+(?=(\S+))/.exec(line);
  let asked = null;
  if (prompt && (prompt[1] !== "#" || TOOLS.has(prompt[2].split("/").at(-1)) || prompt[2].split("/").at(-1) === "sudo")) {
    line = line.slice(prompt[0].length);
    asked = prompt[1] === "#" ? true : null;
  }
  for (const all of split(line)) {
    let [rest, root] = withoutTime(all);
    root ??= asked;
    let why = "", name = "";
    while (rest.length) {
      const t = rest[0].text;
      name = base(rest[0]);
      if (name === "sudo" || name === "doas") {
        root = true; why = "sudo";
        rest = rest.slice(1);
        while (rest.length && rest[0].text.startsWith("-")) {
          const flag = rest[0].text;
          rest = rest.slice(1);
          if (["-u", "--user", "-g", "-C", "-p"].includes(flag) && rest.length) {
            if (flag === "-u" || flag === "--user") { root = rest[0].text === "root"; why = root ? "sudo" : ""; }
            rest = rest.slice(1);
          }
        }
      } else if (BEFORE.has(name)) {
        rest = rest.slice(1);
        while (rest.length && rest[0].text.startsWith("-")) {
          const flag = rest[0].text;
          rest = rest.slice(1);
          if (["-n", "-u", "-c", "-g"].includes(flag)) rest = rest.slice(1);
        }
      } else if (SHELL.has(t) || (t.includes("=") && !t.startsWith("-") && !t.split("=")[0].includes("/"))) {
        rest = rest.slice(1);
      } else break;
    }
    if (!rest.length) continue;
    rest = rest.slice(1);
    if (name !== "ssh") { out.push([name, rest, root, why]); continue; }
    let user = "";
    while (rest.length && rest[0].text.startsWith("-")) {
      const flag = rest[0].text;
      rest = rest.slice(1);
      if (SSH_VALUE.includes(flag.at(-1)) && rest.length) {
        if (flag === "-l") user = rest[0].text;
        rest = rest.slice(1);
      }
    }
    if (rest.length < 2) continue;
    const host = rest[0].text;
    if (host.includes("@")) user = host.slice(0, host.lastIndexOf("@"));
    for (const inner of commands(rest.slice(1).map((w) => w.text).join(" "))) {
      if (inner[2] === null && user) { inner[2] = user === "root"; inner[3] = user === "root" ? "far-root" : "far-user"; }
      out.push(inner);
    }
  }
  return out;
}

export function explain(line, root = true) {
  const pack = {};
  const told = (loss, why) => {
    if (why && !loss.notes.some((note) => note.startsWith("far-"))) loss.notes.push(why);
    return loss;
  };
  for (const [name, rest, who, why] of commands(line)) {
    const alone = name === "cp" ? cp : name === "rsync" ? rsync : name === "scp" ? scp : null;
    if (alone && !Object.keys(pack).length) return told(alone(rest, who ?? root), why);
    if (name === "tar" || name === "gtar") {
      const [side] = tarSide(rest);
      if (side) pack["tar " + side] ??= [rest, who, why];
    } else if (name === "zip" || name === "unzip") pack[name] ??= [rest, who, why];
  }
  for (const [first, second, tool] of [["tar create", "tar extract", tar], ["zip", "unzip", zip]]) {
    const made = pack[first], taken = pack[second];
    if (!made && !taken) continue;
    const [, who, why] = taken ?? made; // whoever unpacks counts
    return told(tool(made?.[0], taken?.[0], who ?? root), why);
  }
  throw new NotUnderstood("I see no cp, rsync, scp, tar or zip in it");
}

function corrected(line, tool, hidden) {
  const [keep, drop] = tool === "rsync" ? ["aHAXS", "rlptgoDaHAXS"] : ["a", "rRpda"];
  line = line.trim().replace(/^\s*[$#%>]\s+/, "");
  const found = new RegExp(`(^|[\\s;&|/\\\\(])${tool}(?:\\s+-([A-Za-z]+)(?=\\s))?(?=\\s)`).exec(line);
  if (!found) return line;
  const rest = [...(found[2] ?? "")].filter((letter) => !drop.includes(letter)).join("");
  let tail = line.slice(found.index + found[0].length);
  // `src/*` misses hidden files; `src/.` is the same folder with them
  if (hidden) {
    tail = tail.replace(/(?<=\/)\*(?=\s)/g, tool === "cp" ? "." : "");
    tail = tail.replace(/(?<=\s)\*(?=\s)/g, tool === "cp" ? "." : "./");
  }
  return `${line.slice(0, found.index + found[1].length)}${tool} -${keep}${rest}${tail}`;
}

// A command that keeps more, and what it still loses.
export function better(line, root = true) {
  const loss = explain(line, root);
  const pattern = BETTER[loss.tool];
  const best = explain(pattern.replace("\n", " && "), loss.root).lost;
  if (loss.tool === "cp" || loss.tool === "rsync") {
    const own = corrected(line, loss.tool, loss.lost.has("hidden"));
    try {
      const now = explain(own, root);
      if (!now.nothing && now.tool === loss.tool && [...now.lost].every((trait) => best.has(trait))) return [own, now.lost];
    } catch (problem) {
      if (!(problem instanceof NotUnderstood)) throw problem;
    }
  }
  return [pattern, best];
}

// what a person reads, from src/copyloss/words.py
export const MEANING = {
  "hidden": [
    "hidden files",
    "`*` does not match names that start with a dot, so .env and .git stay behind"
  ],
  "empty": [
    "empty folders",
    "a program that expects its logs/ or tmp/ folder does not start"
  ],
  "link": [
    "symbolic links",
    "each link becomes a full copy of its file, or is missing"
  ],
  "dangling": [
    "links to something that is not there",
    "the link is missing from the copy"
  ],
  "hardlink": [
    "hard links",
    "two names of one file become two files: more space, and a change to one no longer shows in the other"
  ],
  "mode": [
    "permissions",
    "group write and the like are cut down to your umask"
  ],
  "setuid": [
    "the setuid bit",
    "programs such as sudo or passwd stop working for ordinary users"
  ],
  "setgid": [
    "the setgid bit on folders",
    "new files in a shared folder no longer belong to the group"
  ],
  "owner": [
    "the owner",
    "every file belongs to whoever made the copy"
  ],
  "group": [
    "the group",
    "every file gets the group of whoever made the copy"
  ],
  "time": [
    "the date of a file",
    "the file is dated at the copy, or its date is off by a bit"
  ],
  "fraction": [
    "the fraction of a second in the date",
    "the date is cut to whole seconds, so a tool that compares dates can see every file as changed"
  ],
  "foldertime": [
    "the date of a folder",
    "every folder is dated at the copy"
  ],
  "acl": [
    "access lists (ACL)",
    "people who were let in one by one are locked out, and `ls -l` does not show why"
  ],
  "xattr": [
    "extended attributes",
    "labels that programs keep on files are gone"
  ],
  "capability": [
    "capabilities",
    "a web server allowed to use port 80 without being root is not allowed any more"
  ],
  "sparse": [
    "holes in sparse files",
    "a disk image or database file that takes 1 GB can take its full 100 GB"
  ],
  "pipe": [
    "named pipes",
    "the pipe is missing from the copy"
  ],
  "name": [
    "names that are not UTF-8",
    "the file arrives under another name"
  ]
};
export const BETTER = {
  "cp": "cp -a SRC DST",
  "rsync": "rsync -aHAXS SRC/ DST/",
  "scp": "rsync -aHAXS SRC/ HOST:DST/",
  "tar": "tar --acls --xattrs --xattrs-include='*' -cSf a.tar SRC\nsudo tar --acls --xattrs --xattrs-include='*' -xpf a.tar",
  "zip": "tar --acls --xattrs --xattrs-include='*' -cSf a.tar SRC\nsudo tar --acls --xattrs --xattrs-include='*' -xpf a.tar"
};
export const NOTES = {
  "skips": "What your --exclude or --include leaves out comes on top of this.",
  "sudo": "Counted as root, because of the sudo.",
  "chosen": "What --chown and --chmod set is counted as lost: it is no longer as it was in SRC.",
  "far-user": "The files are written by the account in front of the @, and that one is not root.",
  "far-root": "The files are written by root on the other side.",
  "assumed-tar-extract": "You gave no command that unpacks, so this counts on `tar -xf a.tar`.",
  "assumed-tar-create": "You gave no command that packs, so this counts on `tar -cf a.tar SRC`.",
  "assumed-zip-extract": "You gave no command that unpacks, so this counts on `unzip a.zip`.",
  "assumed-zip-create": "You gave no command that packs, so this counts on `zip -r a.zip SRC`."
};
