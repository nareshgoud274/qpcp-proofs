#!/usr/bin/env python3
"""Generate docs/volumes/questions.json from scripts/volumes_questions_input.json.

The output lists the research questions named in the closing sections of Research Volumes I-VII
(docs/volumes/quantum_pcp_research_volumes_I_VII_openai_agents.pdf) as unformalised research
questions. They are not steps of the record and nothing that counts or credits reads them.

Rules enforced here (tests/test_volumes_questions.py checks the output too):
  - the PDF's SHA-256 is the bound value, in the input and on disk;
  - every row has every field, a unique id, and a label built from one fixed text;
  - a formula appears only in a row's "formula" field, and only for Volume I eq. (25) (row I-2) and
    Volume II eq. (22) (row II-3), both read from rendered PDF pages. Every other formula is omitted
    and named in "formulaNotChecked", which the page shows visibly as "formula held: not yet checked
    against the rendered PDF page".

Editorial rules this script does not check (they are kept by review of the input):
  - "sourceWording", shown on the page inside quotation marks, is a short literal quotation from the
    source PDF (possibly from a page other than the row's listed page), with "…" for omitted text
    (an omitted displayed formula included). A paraphrase is never put there; it goes outside
    quotation marks, attributed to the source. Quotations inside other fields are literal too. "tried" is the source's own account, not a reviewed impossibility result.
  - Row ids are stable. A correction is a new reviewed commit to the same row, which keeps its id and
    its source location; an id is not reused for an unrelated target. There is no automatic
    supersession or withdrawal scheme.

This is a static build tool for maintainer-reviewed input, not a defensive validator. It does not
type-check every text or page field, bound its lengths, or bind formula text by itself (the pinned
equation strings in tests/test_volumes_questions.py catch the two known formulas). Do not run it on
untrusted or contributed submissions without further schema, bounds and error handling.

Usage: volumes_questions.py [<output-path>]   (default: docs/volumes/questions.json)
"""
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INPUT = ROOT / "scripts" / "volumes_questions_input.json"
OUTPUT = ROOT / "docs" / "volumes" / "questions.json"
PDF = ROOT / "docs" / "volumes" / "quantum_pcp_research_volumes_I_VII_openai_agents.pdf"
SHA = "56f53f74d186443429985a00a8aa06a3ff08c3ccf0d5e925005d3339c47ed9dc"
SCHEMA = "qpcp-volumes-questions/1"
LABEL = "unformalised research question; unproved; may be false"
NOT_A_THEOREM = "not a theorem"
FORMULA_NOTE = "formula held: not yet checked against the rendered PDF page"
VOLUMES = ("I", "II", "III", "IV", "V", "VI", "VII")
# The only formulas shown, each read from a rendered page of the PDF.
FORMULA_ROWS = {"I-2": "(25)", "II-3": "(22)"}
FIELDS = ("id", "volume", "section", "pdfPage", "printedPage", "title", "question", "sourceWording",
          "wouldGive", "tried", "needsDefinitions", "needsQuantitativeChoices", "tooVague", "notATheorem",
          "formulaNotChecked")
FORMULA_FIELDS = ("equation", "pdfPage", "printedPage", "text", "words")


def fail(msg):
    sys.exit(f"volumes_questions.py: {msg}")


def build(src):
    if src.get("pdfSha256") != SHA:
        fail("the input is not bound to the published PDF's SHA-256")
    if hashlib.sha256(PDF.read_bytes()).hexdigest() != SHA:
        fail("the PDF on disk does not have the bound SHA-256")
    rows, seen = [], set()
    for r in src["rows"]:
        keys = set(r) - {"formula"}
        if keys != set(FIELDS):
            fail(f"row {r.get('id')}: fields {sorted(keys ^ set(FIELDS))}")
        if r["id"] in seen:
            fail(f"duplicate id {r['id']}")
        seen.add(r["id"])
        if r["volume"] not in VOLUMES or not r["id"].startswith(r["volume"] + "-"):
            fail(f"row {r['id']}: volume {r['volume']}")
        for k in ("needsDefinitions", "needsQuantitativeChoices", "formulaNotChecked"):
            if not isinstance(r[k], list) or not all(isinstance(x, str) and x for x in r[k]):
                fail(f"row {r['id']}: {k} must be a list of non-empty strings")
        for k in ("tooVague", "notATheorem"):
            if not isinstance(r[k], bool):
                fail(f"row {r['id']}: {k} must be true or false")
        if ("formula" in r) != (r["id"] in FORMULA_ROWS):
            fail(f"row {r['id']}: only rows {sorted(FORMULA_ROWS)} carry a formula")
        out = {k: r[k] for k in FIELDS if k not in ("notATheorem", "formulaNotChecked")}
        out["label"] = LABEL + ("; " + NOT_A_THEOREM if r["notATheorem"] else "")
        if "formula" in r:
            f = r["formula"]
            if set(f) != set(FORMULA_FIELDS) or f["equation"] != FORMULA_ROWS[r["id"]]:
                fail(f"row {r['id']}: formula fields")
            out["formula"] = {k: f[k] for k in FORMULA_FIELDS}
            out["formula"]["checkedAgainst"] = "rendered PDF page " + f["pdfPage"]
        else:
            out["formula"] = None
        out["formulaNotChecked"] = r["formulaNotChecked"]
        out["formulaNote"] = FORMULA_NOTE if r["formulaNotChecked"] else ""
        rows.append(out)
    return {
        "schema": SCHEMA,
        "pdf": "volumes/" + PDF.name,
        "pdfSha256": SHA,
        "generatedBy": "scripts/volumes_questions.py from scripts/volumes_questions_input.json",
        "kind": "unformalised research questions; outside the record; not counted; no credit",
        "rows": rows,
    }


def render(doc):
    return json.dumps(doc, ensure_ascii=False, indent=2) + "\n"


def main(argv):
    out = Path(argv[1]) if len(argv) > 1 else OUTPUT
    src = json.loads(INPUT.read_text(encoding="utf-8"))
    out.write_bytes(render(build(src)).encode("utf-8"))


if __name__ == "__main__":
    main(sys.argv)
