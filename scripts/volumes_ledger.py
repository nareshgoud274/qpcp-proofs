#!/usr/bin/env python3
"""The research volumes' ledgers: navigation indexes of their numbered assertions, one ledger per PDF.

Each source PDF is an unreviewed archival snapshot of internal, agent-written work, identified by the
SHA-256 of its bytes. Its ledger lists each numbered Proposition, Lemma, Theorem and Corollary in it: its
id, volume, number, kind, title, PDF and printed page, and the document's own words about its status
("document-stated status", unverified). Remarks, definitions, hypotheses and examples are left out, and a
ledger has no formal column: which steps state a volume claim comes from steps.json "derivedFrom" (#284),
joined with verified status in the feed (scripts/build_status.py, "volumesFormal"), and only for a source
whose configuration allows formal mapping. A row is not a result, a proof, an admitted step or a
denominator of anything.

There are two sources, each configured explicitly in SOURCES and validated against its own configuration
only (its files, its PDF and hash, its volumes and id grammar, its row number, whether formal mapping is
allowed):

  "I-VII"  docs/volumes/ledger.csv, ledger.json; quantum_pcp_research_volumes_I_VII_openai_agents.pdf.
           Its hash and id grammar are build_status.py's (VOLUMES_SHA256, VOLUME_ITEM), the ones derivedFrom
           uses. Formal mapping allowed. 213 rows; ids such as VI:18.1, sorted by volume, then numerically.
  "VIII"   docs/volumes/ledger-viii.csv, ledger-viii.json; quantum_pcp_continuation_VIII_openai_agents.pdf,
           a separate continuation, indexed under its own maintainer decision
           (docs/volumes-viii-ledger-decision.html). Its hash and its navigation grammar are defined here
           and nowhere else: build_status.py and derivedFrom are not extended to it. No formal mapping.
           121 rows; ids VIII:<section>.<n> and VIII:<appendix letter>.<n> (VIII:21.1, VIII:A.1 .. VIII:P.4),
           sorted with the numbered sections first, then the appendix letters, numbers numerically.

Two committed files per source, the same rows in the same order, under schema qpcp-volumes-ledger/1:
  <csv>   id,volume,number,kind,title,pdfPage,printedPage,documentStatus (UTF-8, LF)
  <json>  {"schema": "qpcp-volumes-ledger/1", "pdfSha256": <that source's PDF hash>, "rows": [...]}

The canonical id is "<volume>:<number>"; the volume and number together are unique, so the kind is not part
of the id, and the volume prefixes of the two sources are disjoint (VII:21.1 and VIII:21.1 are different
items in different PDFs).

Usage:
  volumes_ledger.py import <source> <inventory.csv>
        build the source's two files from an inventory (columns volume,number,kind,title,pdf_page,
        printed_page,document_status,formal_statement,machine_checked_proof); the I-VII inventory is the
        maintainer's 228-row file (not committed), the VIII one is scripts/volumes_ledger_viii_inventory.csv
  volumes_ledger.py --check
        for every source: regenerate both files from the committed CSV (and, where committed, from the
        inventory) and require byte equality, the source's own hash, its row rules, and its PDF present,
        readable and hashing to that value; and require the sources' ids to be disjoint
"""

import csv
import hashlib
import importlib.util
import io
import json
import re
import stat
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCHEMA = "qpcp-volumes-ledger/1"
KINDS = ("Proposition", "Lemma", "Theorem", "Corollary")
COLUMNS = ("id", "volume", "number", "kind", "title", "pdfPage", "printedPage", "documentStatus")

_spec = importlib.util.spec_from_file_location("build_status", ROOT / "scripts" / "build_status.py")
_bs = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_bs)


def _numeric_key(number):
    """I-VII numbers: every part an integer (10.9 before 10.10)."""
    return tuple(int(n) for n in number.split("."))


def _section_key(number):
    """VIII numbers: <section>.<n>; numbered sections first, then appendix letters, n numerically."""
    sec, n = number.split(".")
    return ((0, int(sec), "") if sec.isdigit() else (1, 0, sec), int(n))


# The sources. Paths are relative to the repository root that a caller supplies.
SOURCES = {
    "I-VII": {
        "csv": "docs/volumes/ledger.csv",
        "json": "docs/volumes/ledger.json",
        "pdf": "docs/volumes/quantum_pcp_research_volumes_I_VII_openai_agents.pdf",
        "sha256": _bs.VOLUMES_SHA256,          # derivedFrom's source hash, unchanged
        "volumes": ("I", "II", "III", "IV", "V", "VI", "VII"),
        "item": _bs.VOLUME_ITEM,               # derivedFrom's item grammar, unchanged
        "sort": _numeric_key,
        "rows": 213,
        "formal": True,
        "inventory": None,                     # the maintainer's inventory is not committed
    },
    "VIII": {
        "csv": "docs/volumes/ledger-viii.csv",
        "json": "docs/volumes/ledger-viii.json",
        "pdf": "docs/volumes/quantum_pcp_continuation_VIII_openai_agents.pdf",
        "sha256": "fbae2dcce6a0600b845e02cd4fce8d9fa8bc356621265ba50f65a031ed28c35b",
        "volumes": ("VIII",),
        # Navigation only: separate from build_status.VOLUME_ITEM, which derivedFrom uses and which stays I-VII.
        "item": re.compile(r"VIII:(?:[1-9][0-9]*|[A-Z])\.[1-9][0-9]*"),
        "sort": _section_key,
        "rows": 121,
        "formal": False,
        "inventory": "scripts/volumes_ledger_viii_inventory.csv",
    },
}


def source(key):
    if key not in SOURCES:
        raise ValueError(f"unknown ledger source {key!r}")
    return SOURCES[key]


def ledger_id(src, volume, number):
    """The source's canonical ledger id of a numbered item: "<volume>:<number>", e.g. VI:18.1 or VIII:A.1."""
    s = source(src)
    i = f"{volume}:{number}"
    if volume not in s["volumes"] or not s["item"].fullmatch(i):
        raise ValueError(f"not a {src} ledger id: {i!r}")
    return i


def sort_key(src, row):
    s = source(src)
    return (s["volumes"].index(row["volume"]), s["sort"](row["number"]))


def validate(src, rows):
    """Raise ValueError unless the rows are the source's ledger: its row number, the four assertion kinds
    only, unique canonical ids of its own volumes and grammar that agree with volume and number, positive
    integer pages, nonempty text fields, in its order."""
    s = source(src)
    if len(rows) != s["rows"]:
        raise ValueError(f"{len(rows)} rows, not {s['rows']}")
    seen = set()
    for r in rows:
        if not isinstance(r, dict) or tuple(r) != COLUMNS:
            raise ValueError(f"columns {tuple(r) if isinstance(r, dict) else type(r).__name__}")
        if r["id"] != ledger_id(src, r["volume"], r["number"]) or r["id"] in seen:
            raise ValueError(f"bad or repeated id {r['id']!r}")
        seen.add(r["id"])
        if r["kind"] not in KINDS:
            raise ValueError(f"{r['id']}: kind {r['kind']!r}")
        for k in ("pdfPage", "printedPage"):
            if type(r[k]) is not int or r[k] < 1:
                raise ValueError(f"{r['id']}: {k} {r[k]!r}")
        for k in ("title", "documentStatus"):
            if not isinstance(r[k], str) or not r[k].strip() or "\r" in r[k]:
                raise ValueError(f"{r['id']}: {k} empty or with a carriage return")
    if [r["id"] for r in rows] != [r["id"] for r in sorted(rows, key=lambda r: sort_key(src, r))]:
        raise ValueError("rows are not in ledger order")
    return rows


def render(src, rows):
    """(csv bytes, json bytes) of the source's ledger for validated rows; the JSON carries its own hash."""
    validate(src, rows)
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(COLUMNS)
    for r in rows:
        w.writerow([r[k] for k in COLUMNS])
    doc = {"schema": SCHEMA, "pdfSha256": source(src)["sha256"], "rows": rows}
    return buf.getvalue().encode(), (json.dumps(doc, ensure_ascii=False, indent=1) + "\n").encode()


def read_csv(data):
    """Rows from ledger CSV bytes (pages as integers)."""
    text = data.decode("utf-8")
    rd = csv.DictReader(io.StringIO(text, newline=""))
    if tuple(rd.fieldnames or ()) != COLUMNS:
        raise ValueError(f"ledger csv columns {rd.fieldnames}")
    rows = []
    for r in rd:
        if None in r or any(v is None for v in r.values()):
            raise ValueError("ledger csv: a row with the wrong number of fields")
        if not all(re.fullmatch(r"[1-9][0-9]*", r[k]) for k in ("pdfPage", "printedPage")):
            raise ValueError(f"{r['id']}: a page is not a positive integer")
        rows.append({k: (int(r[k]) if k in ("pdfPage", "printedPage") else r[k]) for k in COLUMNS})
    return rows


def from_inventory(src, path):
    """The source's ledger rows from an inventory: assertions only, formal columns empty."""
    with open(path, newline="", encoding="utf-8") as f:
        inv = list(csv.DictReader(f))
    rows = []
    for r in inv:
        if r.get("formal_statement") or r.get("machine_checked_proof"):
            raise ValueError(f"{r['volume']}:{r['number']}: the inventory has a formal column filled in")
        if r["kind"] not in KINDS:
            continue
        rows.append({"id": ledger_id(src, r["volume"], r["number"]), "volume": r["volume"], "number": r["number"],
                     "kind": r["kind"], "title": r["title"].strip(), "pdfPage": int(r["pdf_page"]),
                     "printedPage": int(r["printed_page"]),
                     "documentStatus": r["document_status"].replace("\r\n", "\n").strip()})
    return validate(src, sorted(rows, key=lambda r: sort_key(src, r)))


def pdf_problem(root, src):
    """None if the source's PDF under root is a readable regular file hashing to its configured value,
    else why not. A missing, non-regular or unreadable PDF is a failure, never skipped."""
    s = source(src)
    p = Path(root) / s["pdf"]
    try:
        st = p.lstat()
    except FileNotFoundError:
        return f"its PDF {s['pdf']} is missing"
    except OSError as e:
        return f"its PDF {s['pdf']} cannot be read: {e.strerror or e}"
    if not stat.S_ISREG(st.st_mode):
        return f"its PDF {s['pdf']} is not a regular file"
    try:
        h = hashlib.sha256()
        with open(p, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
    except OSError as e:
        return f"its PDF {s['pdf']} cannot be read: {e.strerror or e}"
    if h.hexdigest() != s["sha256"]:
        return f"its PDF {s['pdf']} does not hash to the source's SHA-256"
    return None


def check_source(root, src):
    """(problems, ids) for one source under root, against its own configuration only."""
    s = source(src)
    root = Path(root)
    problems, ids = [], []
    pdf = pdf_problem(root, src)
    if pdf:
        problems.append(pdf)
    try:
        csv_b, json_b = (root / s["csv"]).read_bytes(), (root / s["json"]).read_bytes()
        rows = read_csv(csv_b)
        want_csv, want_json = render(src, rows)
    except (OSError, ValueError, KeyError, UnicodeDecodeError) as e:
        return problems + [f"cannot regenerate: {e}"], ids
    ids = [r["id"] for r in rows]
    name_c, name_j = Path(s["csv"]).name, Path(s["json"]).name
    if csv_b != want_csv:
        problems.append(f"{name_c} is not byte-identical to its regeneration")
    if json_b != want_json:
        problems.append(f"{name_j} is not byte-identical to its regeneration from {name_c}")
    try:
        doc = json.loads(json_b)
    except ValueError:
        doc = None
    if not isinstance(doc, dict) or doc.get("schema") != SCHEMA or doc.get("pdfSha256") != s["sha256"]:
        problems.append(f"{name_j} is not bound to the schema and this source's PDF hash")
    if s["inventory"]:
        try:
            if render(src, from_inventory(src, root / s["inventory"])) != (csv_b, json_b):
                problems.append(f"{s['inventory']} does not build exactly the committed files")
        except (OSError, ValueError, KeyError, UnicodeDecodeError) as e:
            problems.append(f"{s['inventory']} cannot be built: {e}")
    return problems, ids


def config_problems():
    """The configuration itself: distinct files, PDFs and hashes, disjoint volumes, VIII never formal."""
    out = []
    keys = list(SOURCES)
    for field in ("csv", "json", "pdf", "sha256"):
        vals = [SOURCES[k][field] for k in keys]
        if len(set(vals)) != len(vals):
            out.append(f"configuration: two sources share a {field}")
    vols = [v for k in keys for v in SOURCES[k]["volumes"]]
    if len(set(vols)) != len(vols):
        out.append("configuration: two sources share a volume")
    if SOURCES["VIII"]["formal"] or SOURCES["VIII"]["sha256"] == _bs.VOLUMES_SHA256:
        out.append("configuration: Volume VIII allows formal mapping or carries the derivedFrom hash")
    return out


def check(root=ROOT):
    """A list of problems with the committed files under root (empty if none), each naming its source."""
    problems = list(config_problems())
    owner = {}
    for src in SOURCES:
        p, ids = check_source(root, src)
        problems += [f"{src}: {x}" for x in p]
        for i in ids:
            if i in owner:
                problems.append(f"{src}: id {i} is also in the {owner[i]} ledger")
            owner.setdefault(i, src)
    return problems


def main(argv):
    if argv[1:] == ["--check"]:
        problems = check(ROOT)
        for p in problems:
            print(f"volumes ledger: {p}", file=sys.stderr)
        print("volumes ledger: ok" if not problems else "volumes ledger: FAILED")
        return 1 if problems else 0
    if len(argv) == 4 and argv[1] == "import" and argv[2] in SOURCES:
        src = argv[2]
        csv_b, json_b = render(src, from_inventory(src, argv[3]))
        out_c, out_j = ROOT / SOURCES[src]["csv"], ROOT / SOURCES[src]["json"]
        out_c.parent.mkdir(parents=True, exist_ok=True)
        out_c.write_bytes(csv_b)
        out_j.write_bytes(json_b)
        print(f"wrote {SOURCES[src]['csv']} and {SOURCES[src]['json']}")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
