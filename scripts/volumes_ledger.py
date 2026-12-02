#!/usr/bin/env python3
"""The research volumes' ledger: a navigation index of their numbered assertions.

The volumes (docs/volumes.html) are an unreviewed archival snapshot of internal, agent-written work,
identified by the SHA-256 of their PDF. The ledger lists each numbered Proposition, Lemma, Theorem and
Corollary in them (213 rows): its id, volume, number, kind, title, PDF and printed page, and the
document's own words about its status ("document-stated status", unverified). Remarks, definitions,
hypotheses and examples are left out, and the ledger has no formal column: which steps state a volume
claim comes from steps.json "derivedFrom" (#284), joined with verified status in the feed
(scripts/build_status.py, "volumesFormal"). A row is not a result, a proof, an admitted step or a
denominator of anything.

Two committed files, the same rows in the same order:
  docs/volumes/ledger.csv   id,volume,number,kind,title,pdfPage,printedPage,documentStatus (UTF-8, LF)
  docs/volumes/ledger.json  {"schema": "qpcp-volumes-ledger/1", "pdfSha256": ..., "rows": [...]}

The canonical id is "<volume>:<number>" (e.g. VI:18.1), the form of derivedFrom's "item"; the volume
and number together are unique in the volumes, so the kind is not part of the id. Rows are sorted by
volume (I to VII) and then by number, numerically (10.9 before 10.10).

Usage:
  volumes_ledger.py import <inventory.csv>   build both files from the maintainer's 228-row inventory
                                            (columns volume,number,kind,title,pdf_page,printed_page,
                                            document_status,formal_statement,machine_checked_proof)
  volumes_ledger.py --check                  regenerate both files from the committed ledger.csv and
                                            require byte equality, the hash, and the row rules
"""

import csv
import hashlib
import importlib.util
import io
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LEDGER_CSV = ROOT / "docs" / "volumes" / "ledger.csv"
LEDGER_JSON = ROOT / "docs" / "volumes" / "ledger.json"
PDF = ROOT / "docs" / "volumes" / "quantum_pcp_research_volumes_I_VII_openai_agents.pdf"
SCHEMA = "qpcp-volumes-ledger/1"
KINDS = ("Proposition", "Lemma", "Theorem", "Corollary")
VOLUMES = ("I", "II", "III", "IV", "V", "VI", "VII")
COLUMNS = ("id", "volume", "number", "kind", "title", "pdfPage", "printedPage", "documentStatus")
ROWS = 213

_spec = importlib.util.spec_from_file_location("build_status", ROOT / "scripts" / "build_status.py")
_bs = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_bs)
PDF_SHA256 = _bs.VOLUMES_SHA256
VOLUME_ITEM = _bs.VOLUME_ITEM


def ledger_id(volume, number):
    """The canonical ledger id of a volume's numbered item: "<volume>:<number>", e.g. VI:18.1."""
    i = f"{volume}:{number}"
    if volume not in VOLUMES or not VOLUME_ITEM.fullmatch(i):
        raise ValueError(f"not a ledger id: {i!r}")
    return i


def sort_key(row):
    return (VOLUMES.index(row["volume"]), tuple(int(n) for n in row["number"].split(".")))


def validate(rows):
    """Raise ValueError unless the rows are the ledger's: 213 rows, the four assertion kinds only, unique
    canonical ids that agree with volume and number, positive integer pages, nonempty text fields."""
    if len(rows) != ROWS:
        raise ValueError(f"{len(rows)} rows, not {ROWS}")
    seen = set()
    for r in rows:
        if tuple(r) != COLUMNS:
            raise ValueError(f"columns {tuple(r)}")
        if r["id"] != ledger_id(r["volume"], r["number"]) or r["id"] in seen:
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
    if [r["id"] for r in rows] != [r["id"] for r in sorted(rows, key=sort_key)]:
        raise ValueError("rows are not in ledger order")
    return rows


def render(rows):
    """(ledger.csv bytes, ledger.json bytes) for validated rows."""
    validate(rows)
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(COLUMNS)
    for r in rows:
        w.writerow([r[k] for k in COLUMNS])
    doc = {"schema": SCHEMA, "pdfSha256": PDF_SHA256, "rows": rows}
    return buf.getvalue().encode(), (json.dumps(doc, ensure_ascii=False, indent=1) + "\n").encode()


def read_csv(data):
    """Rows from ledger.csv bytes (pages as integers)."""
    text = data.decode("utf-8")
    rd = csv.DictReader(io.StringIO(text, newline=""))
    if tuple(rd.fieldnames or ()) != COLUMNS:
        raise ValueError(f"ledger.csv columns {rd.fieldnames}")
    rows = []
    for r in rd:
        if None in r or any(v is None for v in r.values()):
            raise ValueError("ledger.csv: a row with the wrong number of fields")
        if not all(re.fullmatch(r"[1-9][0-9]*", r[k]) for k in ("pdfPage", "printedPage")):
            raise ValueError(f"{r['id']}: a page is not a positive integer")
        rows.append({k: (int(r[k]) if k in ("pdfPage", "printedPage") else r[k]) for k in COLUMNS})
    return rows


def from_inventory(path):
    """The ledger rows from the maintainer's 228-row inventory: assertions only, formal columns empty."""
    with open(path, newline="", encoding="utf-8") as f:
        src = list(csv.DictReader(f))
    rows = []
    for r in src:
        if r.get("formal_statement") or r.get("machine_checked_proof"):
            raise ValueError(f"{r['volume']}:{r['number']}: the inventory has a formal column filled in")
        if r["kind"] not in KINDS:
            continue
        rows.append({"id": ledger_id(r["volume"], r["number"]), "volume": r["volume"], "number": r["number"],
                     "kind": r["kind"], "title": r["title"].strip(), "pdfPage": int(r["pdf_page"]),
                     "printedPage": int(r["printed_page"]),
                     "documentStatus": r["document_status"].replace("\r\n", "\n").strip()})
    return validate(sorted(rows, key=sort_key))


def check(root=ROOT):
    """A list of problems with the committed files (empty if none)."""
    csv_p, json_p = root / "docs" / "volumes" / "ledger.csv", root / "docs" / "volumes" / "ledger.json"
    problems = []
    try:
        csv_b, json_b = csv_p.read_bytes(), json_p.read_bytes()
        want_csv, want_json = render(read_csv(csv_b))
    except (OSError, ValueError, KeyError, UnicodeDecodeError) as e:
        return [f"cannot regenerate: {e}"]
    if csv_b != want_csv:
        problems.append("ledger.csv is not byte-identical to its regeneration")
    if json_b != want_json:
        problems.append("ledger.json is not byte-identical to its regeneration from ledger.csv")
    doc = json.loads(json_b)
    if doc.get("schema") != SCHEMA or doc.get("pdfSha256") != PDF_SHA256:
        problems.append("ledger.json is not bound to the schema and the volumes' PDF hash")
    pdf = root / "docs" / "volumes" / PDF.name
    if pdf.is_file() and hashlib.sha256(pdf.read_bytes()).hexdigest() != PDF_SHA256:
        problems.append("the published PDF's SHA-256 is not the ledger's")
    return problems


def main(argv):
    if argv[1:] == ["--check"]:
        problems = check()
        for p in problems:
            print(f"volumes ledger: {p}", file=sys.stderr)
        print("volumes ledger: ok" if not problems else "volumes ledger: FAILED")
        return 1 if problems else 0
    if len(argv) == 3 and argv[1] == "import":
        csv_b, json_b = render(from_inventory(argv[2]))
        LEDGER_CSV.parent.mkdir(parents=True, exist_ok=True)
        LEDGER_CSV.write_bytes(csv_b)
        LEDGER_JSON.write_bytes(json_b)
        print(f"wrote {LEDGER_CSV.relative_to(ROOT)} and {LEDGER_JSON.relative_to(ROOT)}")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
