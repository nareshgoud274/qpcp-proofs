#!/usr/bin/env python3
"""The volumes ledger (scripts/volumes_ledger.py), its formal entries in the feed (build_status.py
"volumesFormal") and its page (docs/volumes-ledger.html).

  1. The committed ledger.csv and ledger.json regenerate byte for byte (volumes_ledger.py --check), carry
     the PDF's SHA-256 (the published PDF's own hash), and Git stores them without text conversion. They
     have 213 rows, unique canonical ids "<volume>:<number>" (the form of derivedFrom's item), the four
     assertion kinds only, numeric order, and no formal column. Any byte change, reorder, other hash or
     other schema is refused. Building from an inventory keeps only the assertions, whatever its order and
     line endings, and refuses one whose formal columns are filled in.
  2. Every derivedFrom on main names a ledger row of an assertion kind, whose heading page is among its PDF
     pages; S108 to S112 read as their admission records' scopes (full claim, part, special case, core).
  3. The feed lists them as volumesFormal, each with its step's own status, and nothing else changes:
     counts, steps, people and programs are equal with and without them (as #231's tests do).
  4. Positive controls: a proved full statement of the whole item, and only that, gives the full-claim
     line; a proved part, special case or algebraic core gives "proved — this does not verify the source
     claim".
  5. Forgeries never give the full-claim line: an invalid derivedFrom, another hash, an unknown ledger id,
     a relation relabelled "full claim", a step that is not proved, a feed entry naming a step that does not
     exist, a proof file on main that the record does not list (or lists with another blob), a ledger
     the page refuses (another hash or schema), and feed-level edits (proved without a verified step, a scope field, a string "true"). The
     rule is checked exhaustively over relations, parts and step states. These are the listed forgeries,
     not every forgery: a relabel within derivedFrom's vocabulary (S112 to a full statement of the whole
     item) or another valid ledger id is accepted by derivation_of. Correspondence to the source is
     reviewed metadata, not checked by Lean or by these tests; the scope table in 2 only makes such a change
     a visible, reviewed edit.
  6. The page mirrors the rule exactly (the same words, relations and part pattern), labels every row
     "agent-written; unverified; not reviewed by a specialist" and the status "document-stated status
     (unverified)", has no percentage, total, count or "verified" wording, inserts text only (no
     innerHTML), applies the site's verified-file rule, links nothing unpinned, and is linked from the
     Research volumes page (under it, like the decision page).
"""
import copy
import csv
import importlib.util
import io
import json
import random
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
import hermetic_git  # noqa: E402

hermetic_git.isolate("qpcp-volumes-ledger-")


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


bs = load("build_status", ROOT / "scripts" / "build_status.py")
vl = load("volumes_ledger", ROOT / "scripts" / "volumes_ledger.py")
fails = 0


def check(desc, okay, detail=""):
    global fails
    fails += not okay
    print(f"  {'ok  ' if okay else 'FAIL'}  {desc}" + ("" if okay else f": {str(detail)[:600]}"))


def git(*a):
    return subprocess.run(["git", "-C", str(ROOT), *a], capture_output=True, text=True).stdout.strip()


FULL = bs.VOLUMES_FULL_PROVED
CSV_B = (ROOT / "docs" / "volumes" / "ledger.csv").read_bytes()
JSON_B = (ROOT / "docs" / "volumes" / "ledger.json").read_bytes()
LEDGER = json.loads(JSON_B)
ROWS = LEDGER["rows"]
IDS = [r["id"] for r in ROWS]

# 1. the ledger files
r = subprocess.run([sys.executable, "-I", str(ROOT / "scripts" / "volumes_ledger.py"), "--check"],
                   capture_output=True, text=True)
check("1. volumes_ledger.py --check passes on the committed files", r.returncode == 0, r.stdout + r.stderr)
check("1. both files are byte-identical to their regeneration", vl.render(vl.read_csv(CSV_B)) == (CSV_B, JSON_B))
check("1. ledger.json is bound to the schema and the PDF's SHA-256 (build_status.VOLUMES_SHA256)",
      LEDGER["schema"] == "qpcp-volumes-ledger/1" and LEDGER["pdfSha256"] == bs.VOLUMES_SHA256
      == "56f53f74d186443429985a00a8aa06a3ff08c3ccf0d5e925005d3339c47ed9dc" and list(LEDGER) == ["schema", "pdfSha256", "rows"])
pdf = ROOT / "docs" / "volumes" / vl.PDF.name
if pdf.is_file():
    import hashlib
    check("1. the published PDF's SHA-256 is the ledger's", hashlib.sha256(pdf.read_bytes()).hexdigest() == LEDGER["pdfSha256"])
for f in ("docs/volumes/ledger.csv", "docs/volumes/ledger.json"):
    blob = git("ls-files", "-s", f).split()
    check(f"1. Git stores {f} as is: no text conversion, index blob == hash-object",
          "text: unset" in git("check-attr", "text", f) and len(blob) >= 2 and blob[1] == git("hash-object", f),
          (git("check-attr", "text", f), blob))
check("1. 213 rows, unique ids", len(ROWS) == 213 and len(set(IDS)) == 213, (len(ROWS), len(set(IDS))))
check("1. kinds are only Proposition, Lemma, Theorem, Corollary",
      {x["kind"] for x in ROWS} == {"Proposition", "Lemma", "Theorem", "Corollary"})
check("1. every id is '<volume>:<number>', agrees with its volume and number, and is a derivedFrom item form",
      all(x["id"] == f"{x['volume']}:{x['number']}" and bs.VOLUME_ITEM.fullmatch(x["id"]) for x in ROWS))
check("1. rows have exactly the published fields, and no formal column",
      all(list(x) == list(vl.COLUMNS) for x in ROWS) and CSV_B.split(b"\n", 1)[0] == ",".join(vl.COLUMNS).encode())
check("1. rows are in ledger order: volume I to VII, then number numerically (VI:10.9 before VI:10.10)",
      IDS == [x["id"] for x in sorted(ROWS, key=vl.sort_key)] and IDS.index("VI:10.9") < IDS.index("VI:10.10"))
check("1. the canonical id mapping", vl.ledger_id("VI", "18.1") == "VI:18.1" and vl.ledger_id("VII", "31.4") == "VII:31.4")
bad_ids = []
for v, n in (("VIII", "1.1"), ("vi", "18.1"), ("VI", "Lemma 18.1"), ("VI", "0.1"), ("VI", "18.01"), ("", "1"), ("VI", "")):
    try:
        vl.ledger_id(v, n)
        bad_ids.append((v, n))
    except ValueError:
        pass
check("1. a malformed volume or number has no ledger id", not bad_ids, bad_ids)
s181 = next(x for x in ROWS if x["id"] == "VI:18.1")
check("1. VI:18.1 is the Lemma on PDF page 152, printed page 56",
      (s181["kind"], s181["pdfPage"], s181["printedPage"]) == ("Lemma", 152, 56), s181)


def check_in(tmp_files):
    d = Path(tempfile.mkdtemp())
    (d / "docs" / "volumes").mkdir(parents=True)
    for name, data in tmp_files.items():
        (d / "docs" / "volumes" / name).write_bytes(data)
    return vl.check(d)


lines = CSV_B.decode().split("\n")
other = json.loads(JSON_B)
other["pdfSha256"] = "0" * 64
schema2 = json.loads(JSON_B)
schema2["schema"] = "qpcp-volumes-ledger/2"
dropped = "\n".join(lines[:5] + lines[6:]).encode()
tampers = {
    "unchanged": check_in({"ledger.csv": CSV_B, "ledger.json": JSON_B}),
    "a byte of ledger.json": check_in({"ledger.csv": CSV_B, "ledger.json": JSON_B.replace(b"Tensor amplification", b"Tensor amplificatioN", 1)}),
    "a byte of ledger.csv": check_in({"ledger.csv": CSV_B.replace(b"Tensor amplification", b"Tensor amplificatioN", 1), "ledger.json": JSON_B}),
    "two rows swapped": check_in({"ledger.csv": "\n".join([lines[0], lines[2], lines[1]] + lines[3:]).encode(), "ledger.json": JSON_B}),
    "a row dropped from both": check_in({"ledger.csv": dropped, "ledger.json": JSON_B}),
    "another hash": check_in({"ledger.csv": CSV_B, "ledger.json": (json.dumps(other, ensure_ascii=False, indent=1) + "\n").encode()}),
    "another schema": check_in({"ledger.csv": CSV_B, "ledger.json": (json.dumps(schema2, ensure_ascii=False, indent=1) + "\n").encode()}),
    "CRLF line endings": check_in({"ledger.csv": CSV_B.replace(b"\n", b"\r\n"), "ledger.json": JSON_B}),
    "ledger.json missing": check_in({"ledger.csv": CSV_B}),
}
check("1. --check accepts the committed files and refuses every change",
      tampers["unchanged"] == [] and all(v for k, v in tampers.items() if k != "unchanged"),
      {k: v for k, v in tampers.items() if (k == "unchanged") == bool(v)})

# Building from an inventory: assertions only, whatever the order and line endings.
inv = Path(tempfile.mkdtemp()) / "inventory.csv"
INV_COLS = ["volume", "number", "kind", "title", "pdf_page", "printed_page", "document_status", "formal_statement",
            "machine_checked_proof"]
src = [{"volume": x["volume"], "number": x["number"], "kind": x["kind"], "title": x["title"], "pdf_page": str(x["pdfPage"]),
        "printed_page": str(x["printedPage"]), "document_status": x["documentStatus"], "formal_statement": "",
        "machine_checked_proof": ""} for x in ROWS]
src += [{"volume": "VI", "number": f"{90 + k}.1", "kind": kind, "title": "Not an assertion", "pdf_page": "1",
         "printed_page": "1", "document_status": "x", "formal_statement": "", "machine_checked_proof": ""}
        for k, kind in enumerate(["Remark"] * 11 + ["Definition"] * 2 + ["Hypothesis", "Example"])]
random.Random(265).shuffle(src)


def write_inv(rows):
    buf = io.StringIO()
    w = csv.DictWriter(buf, INV_COLS, lineterminator="\r\n")
    w.writeheader()
    w.writerows(rows)
    inv.write_bytes(buf.getvalue().encode())


write_inv(src)
check("1. an inventory of 228 items, shuffled and with CRLF, builds exactly the committed files",
      len(src) == 228 and vl.render(vl.from_inventory(inv)) == (CSV_B, JSON_B))
filled = copy.deepcopy(src)
filled[0]["formal_statement"] = "S108"
write_inv(filled)
try:
    vl.from_inventory(inv)
    refused = False
except ValueError:
    refused = True
check("1. an inventory with a formal column filled in is refused (the ledger has no formal column)", refused)

# 2. derivedFrom on main names ledger rows
tree = bs.read_tree(ROOT)
by_row = {x["id"]: x for x in ROWS}
derived = {s["id"]: bs.derivation_of(s) for s in tree["steps"] if "derivedFrom" in s}
check("2. every derivedFrom on main is valid and names a ledger row whose heading page is among its PDF pages",
      derived and all(d and d["item"] in by_row and by_row[d["item"]]["pdfPage"] in d["pdfPages"] for d in derived.values()),
      derived)
bs_src = (ROOT / "scripts" / "build_status.py").read_text()
check("2. the feed never names the volumes' folder, the ledger file or a PDF (it reads steps.json and the record only)",
      "docs/volumes" not in bs_src and "ledger.json" not in bs_src and ".pdf" not in bs_src)
SCOPES = {"S108": ("full claim", "full source claim"), "S109": ("part: inequality", "a part of the source claim"),
          "S110": ("full claim", "full source claim"), "S111": ("special case", "special case"),
          "S112": ("algebraic core", "algebraic core")}
# A relabel within derivedFrom's vocabulary (e.g. S112 to a full statement of the whole item) is valid
# data, so the defence is this pinned table: every derivedFrom on main must appear here, with its scope.
check("2. every derivedFrom on main is pinned in this test's scope table (no unpinned relabel)",
      sorted(derived) == sorted(SCOPES), sorted(derived))
for sid, (scope, words) in SCOPES.items():
    rec = (ROOT / "admissions" / f"{sid}.md").read_text() if (ROOT / "admissions" / f"{sid}.md").is_file() else ""
    d = derived.get(sid) or {}
    check(f"2. {sid} reads '{scope}', its admission record's scope ('{words}')",
          bs.volumes_scope(d.get("relation"), d.get("part")) == scope and words in rec, d)

# 3. the feed, and nothing else changes
COMMIT = "d" * 40
with_v = bs.assemble(dict(tree, commit=COMMIT), [], [], [], [], record=None, repo="o/r")
bare = copy.deepcopy(tree)
for s in bare["steps"]:
    s.pop("derivedFrom", None)
without = bs.assemble(dict(bare, commit=COMMIT), [], [], [], [], record=None, repo="o/r")
check("3. main's feed lists each derivedFrom as a volumesFormal entry with its step's own status",
      [(e["ledgerId"], e["step"]) for e in with_v["volumesFormal"]]
      == sorted(((d["item"], i) for i, d in derived.items()), key=lambda t: t[1])
      and all(set(e) == {"ledgerId", "step", "part", "relation", "proved"} for e in with_v["volumesFormal"])
      and all(e["proved"] == ({x["id"]: x["status"] for x in with_v["steps"]}[e["step"]] == "proved")
              for e in with_v["volumesFormal"]), with_v["volumesFormal"])
check("3. without derivedFrom there are no entries", without["volumesFormal"] == [])
same = {k: (with_v[k] == without[k]) for k in with_v if k not in ("volumesFormal", "generated_at")}
check("3. counts, steps, people, programs and every other field are equal with and without the volumes",
      all(same.values()) and with_v["count"] == without["count"] and with_v["people"] == without["people"]
      and with_v["programs"] == without["programs"], [k for k, v in same.items() if not v])
check("3. no count carries anything about the volumes", "volume" not in json.dumps(with_v["count"]).lower())

# 4 and 5. a fixture: S108 to S112 proved by a record, so only the forgery decides.
V = ["S108", "S109", "S110", "S111", "S112"]


def proved_fixture(ids=V, record_blob="b", main_blob="b"):
    t = copy.deepcopy(tree)
    t["commit"] = COMMIT
    t["proofs"] = dict(t["proofs"])
    items = []
    for sid in ids:
        path = f"QPCP/Proofs/{sid}.lean"
        t["proofs"][sid] = {"path": path, "blob": main_blob * 40}
        items.append({"kind": "proof", "id": sid, "verdict": "ACCEPTED", "path": path, "blob": record_blob * 40,
                      "declaration": f"QPCP.Proof.{sid}", "statementPath": "QPCP/Statements.lean", "statementLine": 1,
                      "statementDigest": "e" * 64, "dependsOn": []})
    record = {"evidence": {"commit": COMMIT, "items": items}, "run": {"url": "u", "attempt": 1}}
    return t, record


def feed_of(t, record=None):
    return bs.assemble(t, [], [], [], [], record=record, repo="o/r")


def page_ledger_ids(doc):
    """The ledger ids the page shows: as the page does, only a ledger with its schema and the PDF hash."""
    ok = (isinstance(doc, dict) and doc.get("schema") == "qpcp-volumes-ledger/1"
          and doc.get("pdfSha256") == bs.VOLUMES_SHA256 and isinstance(doc.get("rows"), list))
    return [r["id"] for r in doc["rows"]] if ok else []


def lines_of(feed, ids=None):
    """What the page shows per ledger row: the feed's entries joined with the ledger's rows by id."""
    shown = set(IDS if ids is None else ids)
    steps = {s["id"]: s for s in feed["steps"]}
    out = {}
    for e in feed.get("volumesFormal", []):
        line = bs.volumes_formal_line(e, steps)
        if line is not None and e.get("ledgerId") in shown:
            out.setdefault(e["ledgerId"], []).append(line)
    return out


def full_lines(feed):
    return [text for v in lines_of(feed).values() for text in v if FULL in text or "full claim formalised" in text]


t, rec = proved_fixture()
good = feed_of(t, rec)
gl = lines_of(good)
check("4. positive control: the fixture proves S108 to S112 (verified files)",
      all(s["status"] == "proved" and s["verified"] for s in good["steps"] if s["id"] in V))
check("4. positive control: a proved full statement of the whole item reads 'full claim formalised and proved'",
      gl.get("VI:18.1") == [f"S108 — {FULL}"] and gl.get("VI:2.3") == [f"S110 — {FULL}"], gl)
check("4. a proved part, special case or algebraic core never reads as the full claim",
      gl.get("VII:21.1") == ["S109 (part: inequality) proved — this does not verify the source claim"]
      and gl.get("I:3.5") == ["S111 (special case) proved — this does not verify the source claim"]
      and gl.get("VII:31.4") == ["S112 (algebraic core) proved — this does not verify the source claim"], gl)
check("4. on main today, nothing reads as proved", all(text.endswith("— not proved") for v in lines_of(with_v).values() for text in v),
      lines_of(with_v))


def forged(edit, record_ids=V, record_blob="b", main_blob="b"):
    t, rec = proved_fixture(record_blob=record_blob, main_blob=main_blob)
    rec["evidence"]["items"] = [i for i in rec["evidence"]["items"] if i["id"] in record_ids]
    edit(t)
    return feed_of(t, rec)


def on(sid, **kw):
    def edit(t):
        s = next(x for x in t["steps"] if x["id"] == sid)
        for k, v in kw.items():
            if v is KeyError:
                s["derivedFrom"].pop(k, None)
            else:
                s["derivedFrom"][k] = v
    return edit


def also(*edits):
    def edit(t):
        for e in edits:
            e(t)
    return edit


cases = {
    "invalid schema: an extra key": forged(on("S108", note="full claim")),
    "invalid schema: a missing key": forged(on("S108", part=KeyError)),
    "invalid schema: derivedFrom a string": forged(lambda t: next(x for x in t["steps"] if x["id"] == "S108").__setitem__("derivedFrom", "VI:18.1")),
    "another hash": forged(on("S108", sha256="0" * 64)),
    "another source": forged(on("S108", source="arxiv")),
    "an unknown ledger id": forged(on("S108", item="VII:99.9")),
    "an id in the ledger's form with a kind": forged(on("S108", item="VI-Lemma-18.1")),
    "relation relabelled 'full claim' (S112)": forged(on("S112", relation="full claim")),
    "relation relabelled 'full claim' (S108)": forged(on("S108", relation="full claim")),
    "a part relabelled 'whole claim'": forged(on("S109", part="whole claim")),
    "a full statement of a named part": forged(on("S108", part="inequality")),
    "a step not proved on main (no record entry)": forged(lambda t: None, record_ids=[]),
    "a proof file on main the record does not list": forged(on("S108"), record_ids=["S109", "S110", "S111", "S112"]),
    "a proof file on main with another blob than the record's": forged(lambda t: None, record_blob="b", main_blob="c"),
    "a retired step": forged(lambda t: next(x for x in t["steps"] if x["id"] == "S108").__setitem__("retired", True)),
}
leaks = {k: full_lines(f) for k, f in cases.items()}
touches_s108 = {"invalid schema: an extra key", "invalid schema: a missing key", "invalid schema: derivedFrom a string",
                 "another hash", "another source", "an unknown ledger id", "an id in the ledger's form with a kind",
                 "relation relabelled 'full claim' (S108)", "a full statement of a named part",
                 "a proof file on main the record does not list", "a retired step"}
untouched = {"relation relabelled 'full claim' (S112)", "a part relabelled 'whole claim'"}
want_leak = {k: (sorted([f"S110 — {FULL}"] + ([f"S108 — {FULL}"] if k in untouched else []))
                 if k in touches_s108 | untouched else []) for k in cases}
check("5. no forgery gives its target a full-claim line; only untouched, proved full statements keep theirs",
      all(sorted(v) == want_leak[k] for k, v in leaks.items()),
      {k: v for k, v in leaks.items() if sorted(v) != want_leak[k]})
for k in ("invalid schema: an extra key", "another hash", "relation relabelled 'full claim' (S108)",
          "invalid schema: a missing key"):
    check(f"5. {k}: S108 is not listed at all", "S108" not in [e["step"] for e in cases[k]["volumesFormal"]],
          cases[k]["volumesFormal"])
check("5. a relabelled S112 is not listed; a part relabelled 'whole claim' reads as a part",
      "S112" not in [e["step"] for e in cases["relation relabelled 'full claim' (S112)"]["volumesFormal"]]
      and lines_of(cases["a part relabelled 'whole claim'"]).get("VII:21.1")
      == ["S109 (part: whole claim) proved — this does not verify the source claim"])
for k in ("a step not proved on main (no record entry)", "a proof file on main the record does not list",
          "a proof file on main with another blob than the record's"):
    st = {s["id"]: s["status"] for s in cases[k]["steps"]}
    check(f"5. {k}: S108 is pending, its entry is not proved, and it reads 'not proved'",
          st["S108"] == "pending" and lines_of(cases[k]).get("VI:18.1") == ["S108 — full claim — not proved"]
          and [e["proved"] for e in cases[k]["volumesFormal"] if e["step"] == "S108"] == [False], (st["S108"], lines_of(cases[k])))
check("5. an unknown ledger id is shown on no row (the page joins by the ledger's ids)",
      all("S108" not in " ".join(v) for v in lines_of(cases["an unknown ledger id"]).values())
      and "VII:99.9" not in IDS)
for name, change in (("another hash", lambda d: d.__setitem__("pdfSha256", "0" * 64)),
                     ("another schema", lambda d: d.__setitem__("schema", "x")),
                     ("no rows list", lambda d: d.__setitem__("rows", {}))):
    doc = json.loads(JSON_B)
    change(doc)
    check(f"5. a ledger with {name} is refused by the page, so nothing is shown",
          page_ledger_ids(doc) == [] and lines_of(good, page_ledger_ids(doc)) == {})
check("5. the committed ledger is accepted", page_ledger_ids(json.loads(JSON_B)) == IDS)

# Feed-level forgeries: the page's rule (volumes_formal_line) checks the step in the same feed.
steps = {s["id"]: s for s in good["steps"]}
open_steps = {s["id"]: s for s in with_v["steps"]}
ok_entry = next(e for e in good["volumesFormal"] if e["step"] == "S108")
unverified = copy.deepcopy(steps)
unverified["S108"]["verified"] = None
feed_forgeries = {
    "a step id that does not exist": (dict(ok_entry, step="S999"), steps),
    "a step id that is a lemma, not in the steps": (dict(ok_entry, step="L1"), steps),
    "proved: true for a step that is open": (ok_entry, open_steps),
    "proved: true, status proved, but no verified file": (ok_entry, unverified),
    "proved: 'true' as a string": (dict(ok_entry, proved="true"), steps),
    "proved: 1": (dict(ok_entry, proved=1), steps),
    "relation 'full claim'": (dict(ok_entry, relation="full claim"), steps),
    "a scope field claiming the full claim on S112": (dict(next(e for e in good["volumesFormal"] if e["step"] == "S112"),
                                                          scope="full claim"), steps),
    "part 'whole ' (trailing space)": (dict(ok_entry, part="whole "), steps),
    "no step field": ({k: v for k, v in ok_entry.items() if k != "step"}, steps),
    "not a dict": ("S108 full claim", steps),
}
fl = {k: bs.volumes_formal_line(e, s) for k, (e, s) in feed_forgeries.items()}
check("5. feed-level forgeries never read as the full claim proved",
      not any(v and FULL in v for v in fl.values()), fl)
check("5. feed-level forgeries: unknown steps and malformed entries show nothing; unproved ones say 'not proved'",
      fl["a step id that does not exist"] is None and fl["a step id that is a lemma, not in the steps"] is None
      and fl["relation 'full claim'"] is None
      and fl["part 'whole ' (trailing space)"] == "S108 (part: whole ) proved — this does not verify the source claim"
      and fl["no step field"] is None and fl["not a dict"] is None
      and fl["proved: true for a step that is open"] == "S108 — full claim — not proved"
      and fl["proved: true, status proved, but no verified file"] == "S108 — full claim — not proved"
      and fl["proved: 'true' as a string"] == "S108 — full claim — not proved"
      and fl["a scope field claiming the full claim on S112"] == "S112 (algebraic core) proved — this does not verify the source claim",
      fl)

# Exhaustive: the full-claim line iff a full statement of the whole item, proved, by a verified step.
bad = []
for relation in (*bs.DERIVED_RELATIONS, "full claim", "Full statement", None):
    for part in ("whole", "inequality", "sharpness", "whole claim", "Whole", "", None):
        for proved in (True, False, "true", None):
            for status in ("proved", "pending", "open", "claimed", "refuted", "retired", "unknown"):
                for verified in ({"path": "p", "blob": "b"}, {"path": "", "blob": "b"}, None):
                    line = bs.volumes_formal_line({"step": "S108", "relation": relation, "part": part, "proved": proved},
                                                  {"S108": {"status": status, "verified": verified}})
                    want = (relation == "full statement" and part == "whole" and proved is True and status == "proved"
                            and verified is not None and verified["path"] != "")
                    if (line is not None and FULL in line) != want:
                        bad.append((relation, part, proved, status, verified, line))
                    if line and "proved — this does not verify" in line and not (proved is True and status == "proved"):
                        bad.append(("part proved without a proof", relation, part, proved, status, line))
check("5. exhaustive: the full-claim line exactly when a full statement of the whole item is proved and verified",
      not bad, bad[:5])

# 6. the page
page = (ROOT / "docs" / "volumes-ledger.html").read_text()
script = page[page.index("<script>"):]
vols = (ROOT / "docs" / "volumes.html").read_text()
site = (ROOT / "docs" / "assets" / "site.js").read_text()


def js_str(name):
    m = re.search(rf'var {name} = "([^"]*)";', page)
    return m.group(1) if m else None


check("6. the page uses exactly build_status's words for proved lines",
      js_str("FULL_PROVED") == bs.VOLUMES_FULL_PROVED and js_str("PART_PROVED") == bs.VOLUMES_PART_PROVED)
m = re.search(r"var RELATIONS = \[([^\]]*)\];", page)
check("6. the page's relations and part pattern are build_status's",
      m and json.loads("[" + m.group(1) + "]") == list(bs.DERIVED_RELATIONS)
      and f"var PART = /^{bs.DERIVED_PART.pattern}$/;" in page)
check("6. the full-claim words appear once, behind the proved test, and 'full claim' only as a scope",
      page.count("FULL_PROVED") == 2 and page.count(bs.VOLUMES_FULL_PROVED) == 1
      and 'var proved = f.proved === true && st.status === "proved" && !!v && !!v.path && !!v.blob;' in page
      and 'if (!proved) return f.step + " — " + scope + " — not proved";' in page
      and 'if (scope === "full claim") return f.step + " — " + FULL_PROVED;' in page
      and page.index("if (!proved)") < page.index('if (scope === "full claim") return')
      and page.count('"full claim"') == 2 and "f.scope" not in page)
check("6. a feed without volumesFormal shows formal statements as unavailable; an empty cell says no mapping is recorded",
      "var known = !!feed && Array.isArray(feed.volumesFormal);" in script
      and 'known ? "no formal mapping recorded" : "formal statements unavailable"' in script)
check("6. the page applies the site's verified-file rule to the feed (site.js loadVerifiedStatus)",
      "Q.loadVerifiedStatus()" in script
      and "loadVerifiedStatus: function (maxAgeMs) { return loadStatus(maxAgeMs).then(enforceVerified); }" in site)
check("6. every row is labelled 'agent-written; unverified; not reviewed by a specialist'",
      'var ROW_LABEL = "agent-written; unverified; not reviewed by a specialist";' in page
      and 'el("span", { class: "muted", text: ROW_LABEL })' in script and "ledger.rows.forEach" in script)
check("6. the status is labelled 'document-stated status (unverified)'",
      page.count("document-stated status (unverified)") >= 1 and "Document-stated status (unverified)" in page
      and "text: r.documentStatus" in script)
# What a reader can see: the HTML outside the script, and the script's string and regex literals.
words = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", page[:page.index("<script")]) + " "
               + " ".join(re.findall(r'"([^"\n]*)"', script)))
check("6. no percentage, total, count or 'verified' wording anywhere on the page",
      not re.search(r"%|percent|\btotals?\b|\bcount(s|ed|ing)?\b|\bcovered\b|\bcoverage\b|\bverified\b", words, re.I),
      re.findall(r".{30}(?:%|percent|\btotals?\b|\bcount(?:s|ed|ing)?\b|\bcovered\b|\bcoverage\b|\bverified\b).{30}",
                 words, re.I))
check("6. the page shows no number of rows or entries (no .length is displayed)",
      not re.search(r"text:[^}]*\.length|\.length\s*\+\s*\"|\"\s*\+\s*[\w.]*\.length", script))
check("6. fields are inserted as text (no innerHTML, outerHTML, insertAdjacentHTML or document.write)",
      not re.search(r"innerHTML|outerHTML|insertAdjacentHTML|document\.write", page))
check("6. nothing is linked unpinned: no /blob/main/ or raw main URL; the ledger and PDF come with the page",
      "/blob/main/" not in page and "Q.raw" not in page and 'Q.getJson("volumes/ledger.json"' in script
      and 'var PDF = "volumes/quantum_pcp_research_volumes_I_VII_openai_agents.pdf";' in script)
check("6. the page checks the ledger's schema and hash before showing it",
      'ledger.schema !== "qpcp-volumes-ledger/1" || ledger.pdfSha256 !== SHA' in script
      and f'var SHA = "{bs.VOLUMES_SHA256}";' in script)
check("6. linked from the Research volumes page and shown under it, like the decision page (no nav entry of its own)",
      'href="volumes-ledger.html"' in vols and 'Q.chrome("volumes.html")' in script and "volumes-ledger.html" not in site)
check("6. no email address and no account or personal name on the page",
      not re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", re.sub(r"<[^>]+>", " ", page)) and "nareshgoud274" not in page)
check("6. the ledger's data has no percentage", not any("%" in x["title"] + x["documentStatus"] for x in ROWS))

hermetic_git.self_check(Path(__file__).resolve(), check)
print(f"{'FAILED' if fails else 'passed'}: {fails} failure(s)")
sys.exit(1 if fails else 0)
