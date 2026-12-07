#!/usr/bin/env python3
"""The volumes ledgers (scripts/volumes_ledger.py), one per PDF, their formal entries in the feed
(build_status.py "volumesFormal") and their page (docs/volumes-ledger.html).

  1. Two sources, each configured explicitly (files, PDF and hash, volumes and id grammar, rows, formal
     mapping): Volumes I-VII (ledger.csv/json, 213 rows, build_status's hash and derivedFrom grammar, formal
     mapping allowed) and Volume VIII (ledger-viii.csv/json, 121 rows, its own hash and navigation grammar
     VIII:<section>.<n> / VIII:<letter>.<n>, numbered sections before appendices, no formal mapping). The
     I-VII files are unchanged byte for byte (pinned hashes); the VIII files are the reviewed revision. Both
     regenerate byte for byte (--check; VIII also from its committed inventory), carry their own PDF's
     SHA-256, and Git stores them without text conversion. --check runs on the root it is given and refuses,
     naming the source: any byte change, reorder, other hash or schema, the two sources' hashes or files
     swapped, a row of the other source, a duplicate id, and a PDF that is missing, not a regular file,
     unreadable or of other bytes. Building from an inventory keeps only the assertions, whatever its order
     and line endings, and refuses one whose formal columns are filled in or whose ids are the other
     source's.
  2. Every derivedFrom on main names a ledger row of an assertion kind, whose heading page is among its PDF
     pages; S108 to S117 read as their admission records' scopes (full claim, part, special case, core,
     conditional statement).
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
     Research volumes page (under it, like the decision page). Its source list is the generator's; it checks
     each ledger against its own source before showing a row, shows an error (and no rows) for a source that
     fails, and joins formal lines only for Volumes I-VII. Volume VIII has its own heading ("Volume VIII —
     separate continuation PDF") and links the overlap decision. A Python mirror of the page's rule (the
     script itself is not executed: there is no JavaScript runtime in this test) shows VIII:21.1 beside
     VII:21.1 with only VII:21.1 carrying S109 and different PDF targets, even when the feed names VIII ids.
  7. Volume VIII stays outside derivedFrom (grammar and source unchanged), the feed (no VIII id, hash or
     file), volumesFormal (S108 to S117 only), the counts (96 steps; proved = proof files the record
     accepts) and every step record except the C461 admission record (admissions/S119.md), which names its row
     VIII:46.1 in words under the Volume VIII admissions decision, and no other VIII row. Negative controls, on
     in-memory copies: a context row in another record, a second row in S119's, S119 without its row, and
     steps.json naming a row.
"""
import copy
import csv
import hashlib
import importlib.util
import io
import json
import os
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

# 1. the ledger files (one ledger per PDF, each against its own source configuration)
I7, V8 = vl.SOURCES["I-VII"], vl.SOURCES["VIII"]
# The Volumes I-VII files as they were before Volume VIII was indexed (main ebb6f49): unchanged byte for byte.
I7_CSV_SHA = "ebb07ca0137f1f21ed1624f9b12639b479c9c822fd978ae82d4c31389fc52b7c"
I7_JSON_SHA = "f70ed5f82b0f2db0b7af1d83735d0f84d946d466aea293e0eaddb32c66daaeb6"
# The reviewed Volume VIII index revision and its PDF.
V8_PDF_SHA = "fbae2dcce6a0600b845e02cd4fce8d9fa8bc356621265ba50f65a031ed28c35b"
V8_CSV_SHA = "1902a804d0d0d91f99675effae2d8ffe7df761c7fe224a87a1db1553b00c9943"
V8_JSON_SHA = "ddb66818fbe36d5a132c16176f49ccc7df8e07318e48d3353ceb21295ef047ed"
V8_INV_SHA = "6fe7d3018ce91b4223729fbdd2e68aefdf0f3433669da210f1ac3a49b1892e10"
V8_CSV_B = (ROOT / V8["csv"]).read_bytes()
V8_JSON_B = (ROOT / V8["json"]).read_bytes()
V8_LEDGER = json.loads(V8_JSON_B)
V8_ROWS = V8_LEDGER["rows"]
V8_IDS = [r["id"] for r in V8_ROWS]


def sha(b):
    return hashlib.sha256(b).hexdigest()


r = subprocess.run([sys.executable, "-I", str(ROOT / "scripts" / "volumes_ledger.py"), "--check"],
                   capture_output=True, text=True)
check("1. volumes_ledger.py --check passes on the committed files", r.returncode == 0, r.stdout + r.stderr)
check("1. the sources are configured explicitly: files, PDF, hash, volumes, grammar, rows, formal mapping",
      list(vl.SOURCES) == ["I-VII", "VIII"]
      and (I7["csv"], I7["json"], I7["pdf"]) == ("docs/volumes/ledger.csv", "docs/volumes/ledger.json",
                                                 "docs/volumes/quantum_pcp_research_volumes_I_VII_openai_agents.pdf")
      and (V8["csv"], V8["json"], V8["pdf"]) == ("docs/volumes/ledger-viii.csv", "docs/volumes/ledger-viii.json",
                                                 "docs/volumes/quantum_pcp_continuation_VIII_openai_agents.pdf")
      and I7["sha256"] == bs.VOLUMES_SHA256 and I7["item"] is bs.VOLUME_ITEM and V8["sha256"] == V8_PDF_SHA
      and (I7["rows"], V8["rows"]) == (213, 121) and (I7["formal"], V8["formal"]) == (True, False)
      and I7["volumes"] == ("I", "II", "III", "IV", "V", "VI", "VII") and V8["volumes"] == ("VIII",)
      and V8["item"].pattern == r"VIII:(?:[1-9][0-9]*|[A-Z])\.[1-9][0-9]*" and vl.config_problems() == [])
check("1. the Volumes I-VII files are unchanged byte for byte (their hashes before Volume VIII was indexed)",
      (sha(CSV_B), sha(JSON_B)) == (I7_CSV_SHA, I7_JSON_SHA), (sha(CSV_B), sha(JSON_B)))
check("1. the Volume VIII files are the reviewed index revision, and its inventory the reviewed input",
      (sha(V8_CSV_B), sha(V8_JSON_B), sha((ROOT / V8["inventory"]).read_bytes())) == (V8_CSV_SHA, V8_JSON_SHA, V8_INV_SHA))
check("1. Volumes I-VII: both files are byte-identical to their regeneration",
      vl.render("I-VII", vl.read_csv(CSV_B)) == (CSV_B, JSON_B))
check("1. Volume VIII: both files are byte-identical to their regeneration from ledger-viii.csv and from the inventory",
      vl.render("VIII", vl.read_csv(V8_CSV_B)) == (V8_CSV_B, V8_JSON_B)
      and vl.render("VIII", vl.from_inventory("VIII", ROOT / V8["inventory"])) == (V8_CSV_B, V8_JSON_B))
check("1. ledger.json is bound to the schema and the I-VII PDF's SHA-256 (build_status.VOLUMES_SHA256)",
      LEDGER["schema"] == "qpcp-volumes-ledger/1" and LEDGER["pdfSha256"] == bs.VOLUMES_SHA256
      == "56f53f74d186443429985a00a8aa06a3ff08c3ccf0d5e925005d3339c47ed9dc" and list(LEDGER) == ["schema", "pdfSha256", "rows"])
check("1. ledger-viii.json is bound to the same schema and the Volume VIII PDF's SHA-256",
      V8_LEDGER["schema"] == "qpcp-volumes-ledger/1" and V8_LEDGER["pdfSha256"] == V8_PDF_SHA
      and list(V8_LEDGER) == ["schema", "pdfSha256", "rows"])
for key in vl.SOURCES:
    check(f"1. {key}: the published PDF is present and its SHA-256 is the ledger's",
          vl.pdf_problem(ROOT, key) is None and sha((ROOT / vl.SOURCES[key]["pdf"]).read_bytes()) == vl.SOURCES[key]["sha256"])
for f in ("docs/volumes/ledger.csv", "docs/volumes/ledger.json", "docs/volumes/ledger-viii.csv",
          "docs/volumes/ledger-viii.json", "scripts/volumes_ledger_viii_inventory.csv"):
    blob = git("ls-files", "-s", f).split()
    check(f"1. Git stores {f} as is: no text conversion, index blob == hash-object",
          "text: unset" in git("check-attr", "text", f) and len(blob) >= 2 and blob[1] == git("hash-object", f),
          (git("check-attr", "text", f), blob))
attrs = (ROOT / ".gitattributes").read_text().splitlines()
check("1. .gitattributes names each ledger file explicitly (no broad pattern)",
      all(f"{f} -text" in attrs for f in ("docs/volumes/ledger.csv", "docs/volumes/ledger.json", "docs/volumes/ledger-viii.csv",
                                           "docs/volumes/ledger-viii.json", "scripts/volumes_ledger_viii_inventory.csv"))
      and not any("*" in a and "ledger" in a for a in attrs), attrs)
check("1. 213 rows, unique ids", len(ROWS) == 213 and len(set(IDS)) == 213, (len(ROWS), len(set(IDS))))
check("1. Volume VIII: 121 rows, unique ids, disjoint from the Volumes I-VII ids",
      len(V8_ROWS) == 121 and len(set(V8_IDS)) == 121 and not set(V8_IDS) & set(IDS))
check("1. kinds are only Proposition, Lemma, Theorem, Corollary (both ledgers)",
      {x["kind"] for x in ROWS} == {x["kind"] for x in V8_ROWS} == {"Proposition", "Lemma", "Theorem", "Corollary"})
check("1. every I-VII id is '<volume>:<number>', agrees with its volume and number, and is a derivedFrom item form",
      all(x["id"] == f"{x['volume']}:{x['number']}" and bs.VOLUME_ITEM.fullmatch(x["id"]) for x in ROWS))
check("1. every Volume VIII id is 'VIII:<number>' in its own navigation grammar, and none is a derivedFrom item form",
      all(x["id"] == f"VIII:{x['number']}" and x["volume"] == "VIII" and V8["item"].fullmatch(x["id"])
          and not bs.VOLUME_ITEM.fullmatch(x["id"]) for x in V8_ROWS))
check("1. rows have exactly the published fields, and no formal column (both ledgers)",
      all(list(x) == list(vl.COLUMNS) for x in ROWS + V8_ROWS) and CSV_B.split(b"\n", 1)[0] == ",".join(vl.COLUMNS).encode()
      and V8_CSV_B.split(b"\n", 1)[0] == ",".join(vl.COLUMNS).encode())
check("1. rows are in ledger order: volume I to VII, then number numerically (VI:10.9 before VI:10.10)",
      IDS == [x["id"] for x in sorted(ROWS, key=lambda x: vl.sort_key("I-VII", x))] and IDS.index("VI:10.9") < IDS.index("VI:10.10"))
check("1. Volume VIII order: numbered sections first, then appendix letters; numbers numerically",
      V8_IDS == [x["id"] for x in sorted(V8_ROWS, key=lambda x: vl.sort_key("VIII", x))]
      and V8_IDS[0] == "VIII:1.1" and V8_IDS[72] == "VIII:53.1" and V8_IDS[73] == "VIII:A.1" and V8_IDS[-1] == "VIII:P.4"
      and V8_IDS.index("VIII:9.3") < V8_IDS.index("VIII:10.1") and V8_IDS.index("VIII:J.6") < V8_IDS.index("VIII:K.1"))
check("1. the canonical id mapping", vl.ledger_id("I-VII", "VI", "18.1") == "VI:18.1"
      and vl.ledger_id("I-VII", "VII", "31.4") == "VII:31.4" and vl.ledger_id("VIII", "VIII", "21.1") == "VIII:21.1"
      and vl.ledger_id("VIII", "VIII", "A.1") == "VIII:A.1" and vl.ledger_id("VIII", "VIII", "P.4") == "VIII:P.4")
bad_ids = []
for s_, v, n in (("I-VII", "VIII", "1.1"), ("I-VII", "VII", "A.1"), ("I-VII", "vi", "18.1"), ("I-VII", "VI", "Lemma 18.1"),
                 ("I-VII", "VI", "0.1"), ("I-VII", "VI", "18.01"), ("I-VII", "", "1"), ("I-VII", "VI", ""),
                 ("VIII", "VII", "21.1"), ("VIII", "VIII", "21"), ("VIII", "VIII", "App.A.1"), ("VIII", "VIII", "a.1"),
                 ("VIII", "VIII", "AB.1"), ("VIII", "VIII", "A.0"), ("VIII", "VIII", "0.1"), ("VIII", "VIII", "21.1.1"),
                 ("VIII", "viii", "1.1"), ("VII", "VII", "21.1"), ("IX", "VIII", "1.1")):
    try:
        vl.ledger_id(s_, v, n)
        bad_ids.append((s_, v, n))
    except ValueError:
        pass
check("1. a malformed volume or number, or one of the other source, has no ledger id", not bad_ids, bad_ids)
s181 = next(x for x in ROWS if x["id"] == "VI:18.1")
check("1. VI:18.1 is the Lemma on PDF page 152, printed page 56",
      (s181["kind"], s181["pdfPage"], s181["printedPage"]) == ("Lemma", 152, 56), s181)
v211, v721 = next(x for x in V8_ROWS if x["id"] == "VIII:21.1"), next(x for x in ROWS if x["id"] == "VII:21.1")
check("1. VIII:21.1 (Exact output compression, page 56 of the VIII file) and VII:21.1 (A positive repair inequality, "
      "PDF page 227, printed 50) are different rows",
      (v211["kind"], v211["title"], v211["pdfPage"], v211["printedPage"]) == ("Lemma", "Exact output compression", 56, 56)
      and (v721["title"], v721["pdfPage"], v721["printedPage"]) == ("A positive repair inequality", 227, 50), (v211, v721))
check("1. Volume VIII kinds: 42 Theorems, 46 Lemmas, 19 Propositions, 14 Corollaries; 73 main-body and 48 appendix rows",
      [sum(x["kind"] == k for x in V8_ROWS) for k in ("Theorem", "Lemma", "Proposition", "Corollary")] == [42, 46, 19, 14]
      and sum(x["number"].split(".")[0].isdigit() for x in V8_ROWS) == 73)
FALLBACK = {"no per-result label; volume-level (p.1): ": 51, "no per-result label; appendix-level (pp.10–11): ": 41,
            "no per-result label; front matter on ": 4}
check("1. Volume VIII keeps its explicit fallback scope labels: 51 volume-level, 41 appendix plus volume-level, "
      "4 section-level",
      all(sum(x["documentStatus"].startswith(p) for x in V8_ROWS) == n for p, n in FALLBACK.items()),
      {p: sum(x["documentStatus"].startswith(p) for x in V8_ROWS) for p in FALLBACK})

# --check on a fixture tree: every committed file and both PDFs, copied (never linked) under a temporary root.
FILES = {s_[k]: (ROOT / s_[k]).read_bytes() for s_ in vl.SOURCES.values() for k in ("csv", "json")}
FILES[V8["inventory"]] = (ROOT / V8["inventory"]).read_bytes()
PDFS = {s_["pdf"]: ROOT / s_["pdf"] for s_ in vl.SOURCES.values()}
DIRECTORY = object()


def check_in(changes=None, pdfs=None):
    """vl.check on a fresh root holding the committed ledger files and PDFs, with `changes` (path -> bytes,
    or None for absent) and `pdfs` (path -> a source Path, bytes, None for absent, or DIRECTORY)."""
    d = Path(tempfile.mkdtemp(prefix="qpcp-ledger-check-"))
    files = dict(FILES, **(changes or {}))
    for rel, data in files.items():
        if data is not None:
            (d / rel).parent.mkdir(parents=True, exist_ok=True)
            (d / rel).write_bytes(data)
    for rel, src_ in dict(PDFS, **(pdfs or {})).items():
        p = d / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        if src_ is DIRECTORY:
            p.mkdir()
        elif isinstance(src_, bytes):
            p.write_bytes(src_)
        elif src_ is not None:
            shutil.copyfile(src_, p)
    try:
        return vl.check(d)
    finally:
        for p in d.rglob("*"):
            if p.is_file():
                p.chmod(0o644)
        shutil.rmtree(d)


def dump(doc):
    return (json.dumps(doc, ensure_ascii=False, indent=1) + "\n").encode()


lines = CSV_B.decode().split("\n")
v8_lines = V8_CSV_B.decode().split("\n")
other = json.loads(JSON_B)
other["pdfSha256"] = "0" * 64
schema2 = json.loads(JSON_B)
schema2["schema"] = "qpcp-volumes-ledger/2"
dropped = "\n".join(lines[:5] + lines[6:]).encode()
i7_with_v8_hash, v8_with_i7_hash = json.loads(JSON_B), json.loads(V8_JSON_B)
i7_with_v8_hash["pdfSha256"], v8_with_i7_hash["pdfSha256"] = V8_PDF_SHA, bs.VOLUMES_SHA256
# Cross-source rows: a VII row inside the Volume VIII ledger, and a VIII row inside the I-VII ledger, each with
# its JSON rebuilt to match its CSV, so only the source rules decide.
v8_cross_rows = copy.deepcopy(V8_ROWS)
v8_cross_rows[33] = dict(next(x for x in ROWS if x["id"] == "VII:21.1"))
i7_cross_rows = copy.deepcopy(ROWS)
i7_cross_rows[-1] = dict(v211)


def raw_files(rows, sha_):
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(vl.COLUMNS)
    for x in rows:
        w.writerow([x[k] for k in vl.COLUMNS])
    return buf.getvalue().encode(), dump({"schema": "qpcp-volumes-ledger/1", "pdfSha256": sha_, "rows": rows})


v8x_csv, v8x_json = raw_files(v8_cross_rows, V8_PDF_SHA)
i7x_csv, i7x_json = raw_files(i7_cross_rows, bs.VOLUMES_SHA256)
v8_dup_rows = copy.deepcopy(V8_ROWS)
v8_dup_rows[1] = dict(v8_dup_rows[0])
v8d_csv, v8d_json = raw_files(v8_dup_rows, V8_PDF_SHA)
i7_dup_rows = copy.deepcopy(ROWS)
i7_dup_rows[1] = dict(i7_dup_rows[0])
i7d_csv, i7d_json = raw_files(i7_dup_rows, bs.VOLUMES_SHA256)
L, LJ, V, VJ, INV = I7["csv"], I7["json"], V8["csv"], V8["json"], V8["inventory"]
P7, P8 = I7["pdf"], V8["pdf"]
can_lock = hasattr(os, "geteuid") and os.geteuid() != 0
tampers = {
    "unchanged": (check_in(), None),
    # Volumes I-VII, as before
    "a byte of ledger.json": (check_in({LJ: JSON_B.replace(b"Tensor amplification", b"Tensor amplificatioN", 1)}), "I-VII"),
    "a byte of ledger.csv": (check_in({L: CSV_B.replace(b"Tensor amplification", b"Tensor amplificatioN", 1)}), "I-VII"),
    "two rows swapped": (check_in({L: "\n".join([lines[0], lines[2], lines[1]] + lines[3:]).encode()}), "I-VII"),
    "a row dropped from both": (check_in({L: dropped}), "I-VII"),
    "another hash": (check_in({LJ: dump(other)}), "I-VII"),
    "another schema": (check_in({LJ: dump(schema2)}), "I-VII"),
    "CRLF line endings": (check_in({L: CSV_B.replace(b"\n", b"\r\n")}), "I-VII"),
    "ledger.json missing": (check_in({LJ: None}), "I-VII"),
    # Volume VIII
    "a byte of ledger-viii.json": (check_in({VJ: V8_JSON_B.replace(b"Exact output compression", b"Exact output compressioN", 1)}), "VIII"),
    "a byte of ledger-viii.csv": (check_in({V: V8_CSV_B.replace(b"Exact output compression", b"Exact output compressioN", 1)}), "VIII"),
    "two VIII rows swapped": (check_in({V: "\n".join([v8_lines[0], v8_lines[2], v8_lines[1]] + v8_lines[3:]).encode()}), "VIII"),
    "a VIII row dropped from the CSV": (check_in({V: "\n".join(v8_lines[:5] + v8_lines[6:]).encode()}), "VIII"),
    "VIII CRLF line endings": (check_in({V: V8_CSV_B.replace(b"\n", b"\r\n")}), "VIII"),
    "ledger-viii.json missing": (check_in({VJ: None}), "VIII"),
    "ledger-viii.csv missing": (check_in({V: None}), "VIII"),
    "the VIII inventory changed": (check_in({INV: FILES[INV].replace(b"Exact output compression", b"Exact output compressioN", 1)}), "VIII"),
    "the VIII inventory missing": (check_in({INV: None}), "VIII"),
    # hashes swapped: each JSON with the other source's hash
    "ledger.json with the VIII hash": (check_in({LJ: dump(i7_with_v8_hash)}), "I-VII"),
    "ledger-viii.json with the I-VII hash": (check_in({VJ: dump(v8_with_i7_hash)}), "VIII"),
    # whole ledgers swapped between the sources' paths
    "the two ledgers' files swapped": (check_in({L: V8_CSV_B, LJ: V8_JSON_B, V: CSV_B, VJ: JSON_B}), "both"),
    "the I-VII ledger at the VIII paths": (check_in({V: CSV_B, VJ: JSON_B}), "VIII"),
    "the VIII ledger at the I-VII paths": (check_in({L: V8_CSV_B, LJ: V8_JSON_B}), "I-VII"),
    # cross-source rows and duplicate ids
    "a VII row inside ledger-viii": (check_in({V: v8x_csv, VJ: v8x_json}), "VIII"),
    "a VIII row inside ledger": (check_in({L: i7x_csv, LJ: i7x_json}), "I-VII"),
    "a duplicate VIII id": (check_in({V: v8d_csv, VJ: v8d_json}), "VIII"),
    "a duplicate I-VII id": (check_in({L: i7d_csv, LJ: i7d_json}), "I-VII"),
    # the PDFs: missing, not a regular file, wrong bytes, swapped
    "the I-VII PDF missing": (check_in(pdfs={P7: None}), "I-VII"),
    "the VIII PDF missing": (check_in(pdfs={P8: None}), "VIII"),
    "the I-VII PDF a directory": (check_in(pdfs={P7: DIRECTORY}), "I-VII"),
    "the VIII PDF a directory": (check_in(pdfs={P8: DIRECTORY}), "VIII"),
    "the I-VII PDF truncated": (check_in(pdfs={P7: PDFS[P7].read_bytes()[:-1]}), "I-VII"),
    "the VIII PDF with a byte appended": (check_in(pdfs={P8: PDFS[P8].read_bytes() + b"\n"}), "VIII"),
    "the two PDFs swapped": (check_in(pdfs={P7: PDFS[P8], P8: PDFS[P7]}), "both"),
}
if can_lock:
    def locked(rel):
        def go():
            d = Path(tempfile.mkdtemp(prefix="qpcp-ledger-check-"))
            for r_, data in FILES.items():
                (d / r_).parent.mkdir(parents=True, exist_ok=True)
                (d / r_).write_bytes(data)
            for r_, p in PDFS.items():
                shutil.copyfile(p, d / r_)
            (d / rel).chmod(0)
            try:
                return vl.check(d)
            finally:
                (d / rel).chmod(0o644)
                shutil.rmtree(d)
        return go()
    tampers["the I-VII PDF unreadable"] = (locked(P7), "I-VII")
    tampers["the VIII PDF unreadable"] = (locked(P8), "VIII")
else:
    print("  note  running as root: the unreadable-PDF cases are covered by the directory cases only")


def names_only(problems, want):
    srcs = {p.split(":", 1)[0] for p in problems}
    return srcs == ({"I-VII", "VIII"} if want == "both" else {want})


check("1. --check accepts the committed files and refuses every change, naming only the changed source",
      tampers["unchanged"][0] == [] and all(v and names_only(v, w) for k, (v, w) in tampers.items() if k != "unchanged"),
      {k: v for k, (v, w) in tampers.items() if (k == "unchanged") == bool(v) or (v and not names_only(v, w))})
pdf_words = {"missing": "is missing", "a directory": "is not a regular file", "truncated": "does not hash",
             "appended": "does not hash", "swapped": "does not hash", "unreadable": "cannot be read"}
check("1. a missing, non-regular, unreadable or wrong PDF is reported as such for its own source (never skipped)",
      all(any(word in p for p in v) for k, (v, w) in tampers.items() if "PDF" in k
          for tag, word in pdf_words.items() if tag in k), {k: v for k, (v, w) in tampers.items() if "PDF" in k})
saved = copy.deepcopy({k: dict(v) for k, v in vl.SOURCES.items()})
cfg_bad = {}
for name, edit in (("the VIII source with the I-VII hash", lambda: vl.SOURCES["VIII"].__setitem__("sha256", bs.VOLUMES_SHA256)),
                   ("the VIII source allowing formal mapping", lambda: vl.SOURCES["VIII"].__setitem__("formal", True)),
                   ("a volume in both sources", lambda: vl.SOURCES["VIII"].__setitem__("volumes", ("VII", "VIII"))),
                   ("both sources at one PDF path", lambda: vl.SOURCES["VIII"].__setitem__("pdf", I7["pdf"]))):
    edit()
    cfg_bad[name] = vl.config_problems()
    for k in vl.SOURCES:
        vl.SOURCES[k].clear()
        vl.SOURCES[k].update(saved[k])
check("1. a configuration with shared hashes, paths or volumes, or a formal Volume VIII, is refused",
      all(cfg_bad.values()) and vl.config_problems() == [], cfg_bad)
empty = check_in({k: None for k in FILES}, {P7: None, P8: None})
check("1. the check uses the supplied root: a fixture root with no files reports every source's files missing",
      all(any(p.startswith(y) for p in empty) for y in ("I-VII: its PDF", "VIII: its PDF", "I-VII: cannot regenerate",
                                                       "VIII: cannot regenerate")), empty)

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
      len(src) == 228 and vl.render("I-VII", vl.from_inventory("I-VII", inv)) == (CSV_B, JSON_B))
filled = copy.deepcopy(src)
filled[0]["formal_statement"] = "S108"
write_inv(filled)
try:
    vl.from_inventory("I-VII", inv)
    refused = False
except ValueError:
    refused = True
check("1. an inventory with a formal column filled in is refused (the ledger has no formal column)", refused)
with open(ROOT / V8["inventory"], newline="", encoding="utf-8") as f_:
    v8_src = list(csv.DictReader(f_))
check("1. the VIII inventory has 121 assertions and both formal columns empty",
      len(v8_src) == 121 and all(not x["formal_statement"] and not x["machine_checked_proof"] for x in v8_src))
random.Random(8).shuffle(v8_src)
write_inv(v8_src)
check("1. the VIII inventory, shuffled and with CRLF, builds exactly the committed Volume VIII files",
      vl.render("VIII", vl.from_inventory("VIII", inv)) == (V8_CSV_B, V8_JSON_B))
for name, s_, rows_ in (("the VIII inventory as Volumes I-VII", "I-VII", v8_src), ("the I-VII inventory as Volume VIII", "VIII", src)):
    write_inv(rows_)
    try:
        vl.from_inventory(s_, inv)
        took = True
    except ValueError:
        took = False
    check(f"1. {name} is refused (the other source's ids)", not took)
v8_filled = copy.deepcopy(v8_src)
v8_filled[0]["formal_statement"] = "S108"
write_inv(v8_filled)
try:
    vl.from_inventory("VIII", inv)
    refused = False
except ValueError:
    refused = True
check("1. a VIII inventory with a formal column filled in is refused", refused)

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
          "S112": ("algebraic core", "algebraic core"),
          "S113": ("algebraic core, part: energy bound", "algebraic core"),
          "S114": ("part: inequality (76)", "a part of the source claim"),
          "S115": ("conditional statement, part: separation (24)", "conditional statement"),
          "S116": ("part: bound (29)", "a part of the source claim"),
          "S117": ("algebraic core", "algebraic core")}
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


def page_accept(key, doc, seen):
    """As the page's accept(): the rows of a ledger that passes its own source's checks, or None."""
    s = vl.SOURCES[key]
    if not (isinstance(doc, dict) and doc.get("schema") == "qpcp-volumes-ledger/1" and doc.get("pdfSha256") == s["sha256"]
            and isinstance(doc.get("rows"), list) and len(doc["rows"]) == s["rows"]):
        return None
    ids = set()
    for r in doc["rows"]:
        if not (isinstance(r, dict) and isinstance(r.get("id"), str) and isinstance(r.get("number"), str)
                and r.get("volume") in s["volumes"] and r["id"] == f"{r['volume']}:{r['number']}"
                and s["item"].fullmatch(r["id"]) and r["id"] not in ids and r["id"] not in seen
                and all(type(r.get(k)) is int and r[k] >= 1 for k in ("pdfPage", "printedPage"))
                and all(isinstance(r.get(k), str) for k in ("kind", "title", "documentStatus"))):
            return None
        ids.add(r["id"])
    seen.update(ids)
    return doc["rows"]


def page_ledger_ids(doc, key="I-VII"):
    """The ledger ids the page shows for one source: only a ledger with its schema, hash, volumes and ids."""
    rows = page_accept(key, doc, set())
    return [r["id"] for r in rows] if rows is not None else []


def page_view(docs, feed):
    """What the page shows, per row id: (source, PDF link, formal lines), for docs {source: ledger doc}, and the
    sources it shows an error for. Formal lines are joined only for a source that allows formal mapping."""
    seen, view, failed = set(), {}, []
    steps = {s["id"]: s for s in feed["steps"]} if feed else {}
    for key, s in vl.SOURCES.items():
        rows = page_accept(key, docs.get(key), seen)
        if rows is None:
            failed.append(key)
            continue
        for r in rows:
            lines = []
            if s["formal"] and feed and isinstance(feed.get("volumesFormal"), list):
                lines = [text_ for e in feed["volumesFormal"] if isinstance(e, dict) and e.get("ledgerId") == r["id"]
                         for text_ in [bs.volumes_formal_line(e, steps)] if text_ is not None]
            view[r["id"]] = (key, "volumes/" + Path(s["pdf"]).name + "#page=" + str(r["pdfPage"]), lines)
    return view, failed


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
      and 'el("span", { class: "muted", text: ROW_LABEL })' in script and "rows.forEach(function (r) {" in script
      and "render(src, accepted[i], feed)" in script)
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
check("6. nothing is linked unpinned: no /blob/main/ or raw main URL; the ledgers and PDFs come with the page",
      "/blob/main/" not in page and "Q.raw" not in page and "Q.getJson(src.json, 600000)" in script
      and 'Q.link(src.pdf + "#page=" + r.pdfPage, "PDF p. " + r.pdfPage)' in script and "var PDF" not in script)
SRC_RE = re.compile(r'\{ key: "([^"]+)", json: "([^"]+)", pdf: "([^"]+)",\s*sha: "([0-9a-f]{64})",\s*volumes: \[([^\]]*)\], '
                    r'item: /\^(.*?)\$/,\s*rows: (\d+), formal: (true|false), perVolume: (true|false) \}')
page_sources = {m.group(1): m for m in SRC_RE.finditer(script)}
check("6. the page's sources are the generator's configuration (files, PDF, hash, volumes, grammar, rows, formal)",
      list(page_sources) == list(vl.SOURCES) and all(
          m.group(2) == "volumes/" + Path(vl.SOURCES[k]["json"]).name and m.group(3) == "volumes/" + Path(vl.SOURCES[k]["pdf"]).name
          and m.group(4) == vl.SOURCES[k]["sha256"] and json.loads("[" + m.group(5) + "]") == list(vl.SOURCES[k]["volumes"])
          and m.group(6) == vl.SOURCES[k]["item"].pattern and int(m.group(7)) == vl.SOURCES[k]["rows"]
          and (m.group(8) == "true") == vl.SOURCES[k]["formal"] for k, m in page_sources.items())
      and page_sources["I-VII"].group(6) == bs.VOLUME_ITEM.pattern, {k: m.groups() for k, m in page_sources.items()})
check("6. the page checks each ledger's schema, own hash, size, volumes, id grammar and ids before showing any row",
      'ledger.schema !== "qpcp-volumes-ledger/1" || ledger.pdfSha256 !== src.sha' in script
      and "ledger.rows.length !== src.rows" in script
      and "src.volumes.indexOf(r.volume) < 0" in script and 'r.id !== r.volume + ":" + r.number' in script
      and "!src.item.test(r.id) || ids[r.id] || seen[r.id]" in script
      and "if (accepted[i]) render(src, accepted[i], feed); else sourceFailed(src);" in script)
check("6. a source that fails shows its own error and no rows; the other source is unaffected",
      'var SOURCE_FAILED = "This ledger could not be loaded or did not pass its checks' in script
      and 'document.getElementById("error-" + src.key)' in script and 'id="error-I-VII"' in page and 'id="error-VIII"' in page
      and 'return Q.getJson(src.json, 600000).then(function (doc) { return doc; }, function () { return null; });' in script)
check("6. a source without formal mapping never joins the feed: Volume VIII rows say they have no formal mapping",
      "var formal = src.formal && known ? formalOf(feed) : {};" in script
      and "if (!src.formal) {\n        cell = el(\"span\", { class: \"muted\", text: NO_FORMAL });" in script
      and js_str("NO_FORMAL") == "no machine-readable formal mapping (Volume VIII is indexed for navigation only; "
                                 "a step admitted from it names its source in its admission record)")
viii_html = page[page.index('<section id="source-VIII">'):page.index("</section>", page.index('<section id="source-VIII">'))]
check("6. Volume VIII has its own heading, 'Volume VIII — separate continuation PDF', after the I-VII section",
      '<h2 id="volume-VIII">Volume VIII — separate continuation PDF</h2>' in viii_html
      and page.index('<section id="source-I-VII">') < page.index('<section id="source-VIII">'))
viii_words = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", viii_html))
check("6. the Volume VIII section links the overlap decision and says it records near-proofs and partial overlap",
      'href="volumes-viii-decision.html"' in viii_html and "records near-proofs of S108 and S109, two steps that were "
      "open at that decision (Dec 3, 2026), and partial overlap with S043, S096 and S097" in viii_words
      and 'href="volumes-viii-ledger-decision.html"' in viii_html and "VIII:21.1 is not VII:21.1" in viii_words)
check("6. the Volume VIII section does not call S108 or S109 open now: it dates them to the decision and links the map",
      "the open steps S108" not in viii_words and "the open step S10" not in viii_words
      and "Each step's current status is on the map" in viii_words and 'href="index.html#map"' in viii_html)
check("6. the Volume VIII section links no step (no formal link) and no other PDF",
      "step.html" not in viii_html and "stepUrl" not in viii_html and "I_VII" not in viii_html
      and 'href="volumes/ledger-viii.json"' in viii_html and 'href="volumes/ledger-viii.csv"' in viii_html)

# The page's rule on documents, as page_view mirrors it (no JavaScript runtime here: the script itself is not run).
docs_ok = {"I-VII": json.loads(JSON_B), "VIII": json.loads(V8_JSON_B)}
view, failed = page_view(docs_ok, good)
check("6. VIII:21.1 is shown beside VII:21.1: only VII:21.1 carries S109's line, and their PDF targets differ",
      not failed and view["VII:21.1"][0] == "I-VII" and view["VIII:21.1"][0] == "VIII"
      and view["VII:21.1"][1] == "volumes/quantum_pcp_research_volumes_I_VII_openai_agents.pdf#page=227"
      and view["VIII:21.1"][1] == "volumes/quantum_pcp_continuation_VIII_openai_agents.pdf#page=56"
      and view["VII:21.1"][2] == ["S109 (part: inequality) proved — this does not verify the source claim"]
      and view["VIII:21.1"][2] == [], (failed, view.get("VII:21.1"), view.get("VIII:21.1")))
check("6. every Volume VIII row links its own PDF at its own page, and appendix rows are shown (VIII:A.1, VIII:P.4)",
      all(view[x["id"]][1] == f"volumes/quantum_pcp_continuation_VIII_openai_agents.pdf#page={x['pdfPage']}" for x in V8_ROWS)
      and all(view[x["id"]][1].startswith("volumes/quantum_pcp_research_volumes_I_VII") for x in ROWS)
      and "VIII:A.1" in view and "VIII:P.4" in view)
forged_feed = copy.deepcopy(good)
forged_feed["volumesFormal"] = forged_feed["volumesFormal"] + [
    dict(e, ledgerId="VIII:" + e["ledgerId"].split(":", 1)[1]) for e in good["volumesFormal"]] + [
    {"ledgerId": "VIII:A.1", "step": "S108", "part": "whole", "relation": "full statement", "proved": True}]
fview, _ = page_view(docs_ok, forged_feed)
check("6. a feed naming Volume VIII ids still gives no Volume VIII row a formal line",
      all(fview[i][2] == [] for i in V8_IDS) and fview["VII:21.1"][2] == view["VII:21.1"][2])
fail_cases = {
    "the VIII ledger with the I-VII hash": dict(docs_ok, VIII=dict(docs_ok["VIII"], pdfSha256=bs.VOLUMES_SHA256)),
    "the I-VII ledger with the VIII hash": dict(docs_ok, **{"I-VII": dict(docs_ok["I-VII"], pdfSha256=V8_PDF_SHA)}),
    "the I-VII ledger served as VIII": dict(docs_ok, VIII=docs_ok["I-VII"]),
    "the VIII ledger served as I-VII": dict(docs_ok, **{"I-VII": docs_ok["VIII"]}),
    "a VII row inside the VIII ledger": dict(docs_ok, VIII=dict(docs_ok["VIII"], rows=v8_cross_rows)),
    "a VIII row inside the I-VII ledger": dict(docs_ok, **{"I-VII": dict(docs_ok["I-VII"], rows=i7_cross_rows)}),
    "a duplicate VIII id": dict(docs_ok, VIII=dict(docs_ok["VIII"], rows=v8_dup_rows)),
    "the VIII ledger not loaded": {"I-VII": docs_ok["I-VII"]},
    "the I-VII ledger not loaded": {"VIII": docs_ok["VIII"]},
}
want_failed = {"the VIII ledger with the I-VII hash": ["VIII"], "the I-VII ledger with the VIII hash": ["I-VII"],
               "the I-VII ledger served as VIII": ["VIII"], "the VIII ledger served as I-VII": ["I-VII"],
               "a VII row inside the VIII ledger": ["VIII"], "a VIII row inside the I-VII ledger": ["I-VII"],
               "a duplicate VIII id": ["VIII"], "the VIII ledger not loaded": ["VIII"], "the I-VII ledger not loaded": ["I-VII"]}
bad_views = {}
for k, docs in fail_cases.items():
    v, f = page_view(docs, good)
    shown_ok = set(v) == (set(IDS) if f == ["VIII"] else set(V8_IDS) if f == ["I-VII"] else set())
    pdf_ok = all(v[i][0] == ("VIII" if i.startswith("VIII:") else "I-VII") and
                 v[i][1].startswith("volumes/quantum_pcp_continuation_VIII" if i.startswith("VIII:") else "volumes/quantum_pcp_research")
                 for i in v)
    if f != want_failed[k] or not shown_ok or not pdf_ok:
        bad_views[k] = (f, len(v))
check("6. a source that fails shows none of its rows, and no row appears under the other PDF", not bad_views, bad_views)
check("6. linked from the Research volumes page and shown under it, like the decision page (no nav entry of its own)",
      'href="volumes-ledger.html"' in vols and 'Q.chrome("volumes.html")' in script and "volumes-ledger.html" not in site)
check("6. no email address and no account or personal name on the page",
      not re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", re.sub(r"<[^>]+>", " ", page)) and "nareshgoud274" not in page)
check("6. the ledgers' data has no percentage", not any("%" in x["title"] + x["documentStatus"] for x in ROWS + V8_ROWS))

# 7. Volume VIII stays outside the feed, derivedFrom, every count and credit
check("7. derivedFrom's grammar and source are unchanged: no VIII id is an item, under either hash or source",
      bs.VOLUME_ITEM.pattern == r"(?:I|II|III|IV|V|VI|VII):[1-9][0-9]*(?:\.[1-9][0-9]*)?"
      and bs.VOLUMES_SOURCE == "research-volumes-I-VII" and not any(bs.VOLUME_ITEM.fullmatch(i) for i in V8_IDS)
      and all(bs.derivation_of({"derivedFrom": {"source": src_, "sha256": h, "item": i, "pdfPages": [56], "printedPages": [56],
                                                "part": "whole", "relation": "full statement"}}) is None
              for i in ("VIII:21.1", "VIII:A.1") for h in (bs.VOLUMES_SHA256, V8_PDF_SHA)
              for src_ in (bs.VOLUMES_SOURCE, "research-volume-VIII")))
check("7. the feed builder names neither the Volume VIII file, its hash nor its ledger",
      V8_PDF_SHA not in bs_src and "continuation_VIII" not in bs_src and "ledger-viii" not in bs_src)
stand_in = copy.deepcopy(tree)
stand_in["commit"] = COMMIT
stand_in_rec = {"evidence": {"commit": COMMIT, "items": [
    {"kind": "proof", "id": sid, "verdict": "ACCEPTED", "path": p["path"], "blob": p["blob"], "declaration": f"QPCP.Proof.{sid}",
     "statementPath": "QPCP/Statements.lean", "statementLine": 1, "statementDigest": "e" * 64, "dependsOn": []}
    for sid, p in stand_in["proofs"].items()]}, "run": {"url": "u", "attempt": 1}}
main_feed = feed_of(stand_in, stand_in_rec)
n_proofs = sum(1 for s in tree["steps"] if s["id"] in tree["proofs"])
print(f"  note  measured on this tree with every proof file accepted: {len(tree['steps'])} steps, "
      f"{main_feed['count']['proved']} proved, {main_feed['count']['open']} open")
check("7. counts: 96 steps; proved is exactly the proof files on main the record accepts; the rest are open",
      len(tree["steps"]) == 96 and main_feed["count"]["proved"] == n_proofs
      and main_feed["count"]["open"] == 96 - n_proofs and all(main_feed["count"][k] == 0 for k in ("pending", "claimed", "refuted")),
      main_feed["count"])
check("7. volumesFormal: exactly S108 to S117 on their Volumes I-VII rows, and no entry names Volume VIII",
      [(e["ledgerId"], e["step"]) for e in main_feed["volumesFormal"]]
      == [("VI:18.1", "S108"), ("VII:21.1", "S109"), ("VI:2.3", "S110"), ("I:3.5", "S111"), ("VII:31.4", "S112"),
          ("III:5.2", "S113"), ("VI:22.1", "S114"), ("I:6.2", "S115"), ("VII:13.1", "S116"), ("VI:7.2", "S117")])
feed_text = json.dumps(main_feed, ensure_ascii=False)
check("7. the feed carries no Volume VIII id, hash or file (no formal link, count or credit can name it)",
      "VIII:" not in feed_text and V8_PDF_SHA not in feed_text and "continuation_VIII" not in feed_text
      and "ledger-viii" not in feed_text)
VIII_ROW_TOKENS = {"admissions/S119.md": {"VIII:46.1"}}  # the Volume VIII admissions decision: C461's row only


def viii_row_problems(steps_text, records):
    """Check 7's rule over steps.json's text and {relative path: text} of the admission records."""
    out = ["steps.json names a VIII row"] if "VIII:" in steps_text else []
    for rel, text in sorted(records.items()):
        tokens = set(re.findall(r"VIII:[A-Z0-9][A-Za-z0-9.]*", text))
        want = VIII_ROW_TOKENS.get(rel, set())
        if rel in VIII_ROW_TOKENS and not tokens and not text:
            continue
        if tokens != want:
            out.append(f"{rel}: VIII row tokens {sorted(tokens)}, want {sorted(want)}")
    return out


records7 = {str(p.relative_to(ROOT)): p.read_text() for p in (ROOT / "admissions").glob("*.md")}
steps7 = (ROOT / "steps.json").read_text()
check("7. no step record names a Volume VIII row (steps.json, admissions), except the C461 record, which names exactly "
      "VIII:46.1 (the Volume VIII admissions decision)", not viii_row_problems(steps7, records7)
      and ("admissions/S119.md" not in records7 or "VIII:46.1" in records7["admissions/S119.md"]),
      viii_row_problems(steps7, records7))
if "admissions/S119.md" in records7:
    for label, st, recs in (
            ("the C57 record names a context row (VIII:21.1)", steps7,
             {**records7, "admissions/S118.md": records7.get("admissions/S118.md", "") + "\nVIII:21.1\n"}),
            ("the C461 record names a second row (VIII:46.2)", steps7,
             {**records7, "admissions/S119.md": records7["admissions/S119.md"] + "\nVIII:46.2\n"}),
            ("the C461 record drops its row id", steps7,
             {**records7, "admissions/S119.md": records7["admissions/S119.md"].replace("VIII:46.1", "the row")}),
            ("steps.json names a VIII row", steps7 + "VIII:46.1", records7),
            ("an I-VII record names a VIII row", steps7,
             {**records7, "admissions/S117.md": records7.get("admissions/S117.md", "") + "\nVIII:7.2\n"})):
        check(f"7. negative: {label} is refused", bool(viii_row_problems(st, recs)))
check("7. the Volume VIII data carries no step id or step link (its status column quotes the document only)",
      not any(re.search(r"\bS\d{3}\b|step\.html", x["title"] + x["documentStatus"]) for x in V8_ROWS))

hermetic_git.self_check(Path(__file__).resolve(), check)
print(f"{'FAILED' if fails else 'passed'}: {fails} failure(s)")
sys.exit(1 if fails else 0)
