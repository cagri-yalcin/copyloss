import { BETTER, MEANING, NOTES, NotUnderstood, TRAITS, explain } from "./copyloss.js";

const $ = (id) => document.getElementById(id);

// One line of `ls -l` for each thing that can get lost.
const FILES = [
  { name: ".env", more: "hidden", mode: "-rw-------", gone: "hidden" },
  { name: "logs/", more: "empty folder", mode: "drwxr-xr-x", folder: true, gone: "empty" },
  { name: "current -> v7", mode: "lrwxrwxrwx", link: "link", full: "-rw-r--r--", as: "current" },
  { name: "old -> v1", more: "v1 is not there", mode: "lrwxrwxrwx", gone: "dangling" },
  { name: "photo.jpg", more: "same as album.jpg", mode: "-rw-r--r--", trait: "hardlink", otherwise: "2 files now" },
  { name: "plan.odt", mode: "-rw-rw----", cut: "-rw-r-----" },
  { name: "helper", mode: "-rwsr-xr-x", plain: "-rwxr-xr-x", bit: "setuid" },
  { name: "team/", mode: "drwxrwsr-x", plain: "drwxrwxr-x", bit: "setgid", folder: true, cut: "drwxr-sr-x" },
  { name: "bill.pdf", mode: "-rw-r--r--", owner: "maria" },
  { name: "taxes.ods", mode: "-rw-r--r--", group: "office" },
  { name: "notes.txt", more: "at 9:05:06.123", mode: "-rw-r--r--", exact: true, trait: "fraction", otherwise: "at 9:05:06" },
  { name: "salary.ods", more: "maria may read", mode: "-rw-r-----", trait: "acl" },
  { name: "setup.iso", more: "label: from web", mode: "-rw-r--r--", trait: "xattr" },
  { name: "webserver", more: "may use port 80", mode: "-rwxr-xr-x", trait: "capability" },
  { name: "disk.img", more: "1 of 100 GB used", mode: "-rw-r--r--", trait: "sparse", otherwise: "100 GB used" },
  { name: "queue", more: "named pipe", mode: "prw-r--r--", gone: "pipe" },
  { name: "r\\351sum\\351", more: "not UTF-8", mode: "-rw-r--r--", bad: "r_sum_" },
];

function cell(row, text, lost, was = "") {
  const td = row.insertCell();
  if (lost) td.className = "lost";
  if (was) td.append(Object.assign(document.createElement("s"), { textContent: was }));
  else td.textContent = text;
}

function listing(table, lost) {
  table.replaceChildren();
  const head = table.createTHead().insertRow();
  for (const title of ["name", "about it", "mode", "owner", "group", "date"]) {
    head.append(Object.assign(document.createElement("th"), { scope: "col", textContent: title }));
  }
  const body = table.createTBody();
  for (const file of FILES) {
    const row = body.insertRow();
    const gone = file.gone && lost.has(file.gone);
    if (gone) row.className = "gone";
    const is = (trait) => !gone && trait && lost.has(trait);
    const flat = is(file.link);
    const renamed = file.bad && is("name");
    cell(row, renamed ? file.bad : flat ? file.as : file.name, renamed || flat);

    if (gone) cell(row, "not in the copy", true);
    else if (flat) cell(row, "a file of its own", true);
    else if (file.exact && is("time")) cell(row, "", true, file.more);
    else if (is(file.trait)) cell(row, file.otherwise, true, file.otherwise ? "" : file.more);
    else cell(row, file.more ?? "", false);

    const bit = is(file.bit), cut = file.cut && is("mode");
    let mode = flat ? file.full : cut ? file.cut : file.mode;
    if (bit) mode = cut ? mode.replace("s", "x") : file.plain;
    cell(row, mode, flat || bit || cut);
    for (const kind of ["owner", "group"]) {
      const changed = file[kind] && is(kind);
      cell(row, changed ? "you" : file[kind] ?? "you", changed);
    }
    const dated = is(file.folder ? "foldertime" : "time");
    cell(row, dated ? "today" : "2001", dated);
  }
}

const told = (lost) => TRAITS.filter((t) => lost.has(t) && !(t === "fraction" && lost.has("time")));
const names = (list) => list.map((t) => MEANING[t][0]).join(", ");
const upper = (text) => text[0].toUpperCase() + text.slice(1);

let others = [];

function show() {
  const line = $("line").value;
  const root = document.querySelector("[name=who]:checked").value === "root";
  const answer = $("answer");
  const parts = ["sheets", "told", "better"].map($);
  history.replaceState(null, "", "#" + new URLSearchParams({ run: line, by: root ? "root" : "user" }));
  document.querySelector(".who").textContent = root ? "root" : "an ordinary user";
  $("others").tBodies[0].replaceChildren(...others.map((entry) => {
    const row = document.createElement("tr");
    const th = document.createElement("th");
    const how = document.createElement("span");
    const list = told(new Set(entry[root ? "root" : "user"]));
    th.scope = "row";
    how.textContent = entry.command;
    th.append(entry.name, how);
    row.append(th);
    row.insertCell().textContent = names(list);
    return row;
  }));
  let loss;
  try {
    loss = explain(line, root);
  } catch (problem) {
    if (!(problem instanceof NotUnderstood)) throw problem;
    answer.className = "";
    answer.textContent = line.trim() ? `No answer: ${problem.message}.` : "Paste a command to see what it loses.";
    parts.forEach((part) => { part.hidden = true; });
    return;
  }
  const lost = told(loss.lost);
  answer.className = lost.length || loss.nothing ? "bad" : "";
  answer.textContent = loss.nothing
    ? `Nothing useful is copied: ${loss.nothing}.`
    : lost.length
      ? `${lost.length} ${lost.length === 1 ? "thing does" : "things do"} not arrive: ${names(lost)}.`
      : "Everything on the list arrives.";
  $("sheets").hidden = $("told").hidden = Boolean(loss.nothing);
  listing($("source"), new Set());
  listing($("copy"), loss.lost);
  $("meanings").replaceChildren(...lost.map((trait) => {
    const pair = document.createElement("div");
    const dt = document.createElement("dt");
    const dd = document.createElement("dd");
    dt.textContent = upper(MEANING[trait][0]);
    dd.textContent = upper(MEANING[trait][1]).replaceAll("`", "") + ".";
    pair.append(dt, dd);
    return pair;
  }));
  $("notes").replaceChildren(...loss.notes.map((note) => {
    const li = document.createElement("li");
    li.textContent = NOTES[note].replaceAll("`", "");
    return li;
  }));
  $("told").hidden ||= !lost.length && !loss.notes.length;
  const best = explain(BETTER[loss.tool].replace("\n", " && "), loss.root || BETTER[loss.tool].includes("sudo"));
  const rest = TRAITS.filter((trait) => best.lost.has(trait));
  $("better").hidden = !loss.nothing && rest.length >= loss.lost.size;
  $("command").textContent = BETTER[loss.tool];
  $("rest").textContent = rest.length ? `Still lost: ${names(rest)}. Only root can bring those over.` : "Nothing on the list is lost with it.";
}

$("ask").addEventListener("submit", (event) => event.preventDefault());
$("ask").addEventListener("input", show);
document.querySelector(".examples").addEventListener("click", (event) => {
  if (event.target.tagName !== "BUTTON") return;
  $("line").value = event.target.textContent;
  show();
});
$("take").addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText($("command").textContent);
    $("take").textContent = "Copied";
  } catch {
    getSelection().selectAllChildren($("command"));
    $("take").textContent = "Selected: press Ctrl+C";
  }
  setTimeout(() => { $("take").textContent = "Copy the command"; }, 2000);
});

const asked = new URLSearchParams(location.hash.slice(1));
if (asked.get("run")) $("line").value = asked.get("run");
if (asked.get("by") === "user") document.querySelector("[value=user]").checked = true;
$("total").textContent = TRAITS.length;
show();
fetch("others.json").then((reply) => reply.json()).then((list) => { others = list; show(); });
