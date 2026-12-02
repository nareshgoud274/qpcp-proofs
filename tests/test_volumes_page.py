#!/usr/bin/env python3
"""The Research volumes page (docs/volumes.html) and the published PDF.

  1. The PDF is published byte for byte: its SHA-256 is the one the page shows, Git stores exactly those
     bytes (the blob equals `git hash-object` of the file), and .gitattributes marks it binary so no
     checkout converts it. It carries signed content credentials that any edit would invalidate.
  2. The page states what the volumes are: written by AI agents (OpenAI ChatGPT, model gpt-6-pro, per the
     content credentials); written proofs, not machine-checked; not reviewed by a specialist; no priority
     claimed; the conjecture unresolved; "did not succeed" is an attempt, not a ruled-out approach.
  3. The volumes stay outside every proof count and credit total: nothing that builds the feed reads them,
     and the PDF is not under QPCP/ or research/.
  4. The page is in the navigation, names no person, and has no email address.
"""
import hashlib
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PDF = ROOT / "docs" / "volumes" / "quantum_pcp_research_volumes_I_VII_openai_agents.pdf"
SHA = "56f53f74d186443429985a00a8aa06a3ff08c3ccf0d5e925005d3339c47ed9dc"
fails = 0


def check(desc, okay, detail=""):
    global fails
    fails += not okay
    print(f"  {'ok  ' if okay else 'FAIL'}  {desc}" + ("" if okay else f": {str(detail)[:400]}"))


def git(*a):
    return subprocess.run(["git", "-C", str(ROOT), *a], capture_output=True, text=True).stdout.strip()


data = PDF.read_bytes()
page = (ROOT / "docs" / "volumes.html").read_text()
check("1. the PDF's SHA-256 is the published value, and the page shows exactly that value",
      hashlib.sha256(data).hexdigest() == SHA and f'id="volumes-sha256">{SHA}<' in page, hashlib.sha256(data).hexdigest())
check("1. it is a PDF of 270 pages' size class (4.2 MB) starting with %PDF", data[:5] == b"%PDF-" and 4_000_000 < len(data) < 4_400_000,
      len(data))
rel = str(PDF.relative_to(ROOT))
check("1. .gitattributes marks it binary (no text conversion in any checkout)",
      "binary: set" in git("check-attr", "binary", rel) and "text: unset" in git("check-attr", "text", rel),
      git("check-attr", "-a", rel))
blob = git("ls-files", "-s", rel).split()
check("1. Git stores exactly these bytes (index blob == hash-object of the file)",
      len(blob) >= 2 and blob[1] == git("hash-object", rel), (blob, git("hash-object", rel)))

for desc, needle in (
        ("written by AI agents run for this project", "Written by AI agents</b> run for this project"),
        ("OpenAI ChatGPT, model gpt-6-pro, per the content credentials", "OpenAI ChatGPT, model gpt-6-pro, according to the file's\n      content credentials"),
        ("written proofs, not machine-checked", "Written proofs, not machine-checked."),
        ("not reviewed by a specialist", "Not reviewed by a specialist."),
        ("no priority claimed", "No priority is claimed"),
        ("the conjecture is unresolved", "The quantum PCP conjecture is unresolved."),
        ("'did not succeed' is an attempt, not a ruled-out approach", '"Did not succeed" describes an attempt, not a ruled-out approach.'),
        ("outside every proof count and credit total", "outside every proof count and every credit total")):
    check(f"2. the page says: {desc}", needle in page)

bs = (ROOT / "scripts" / "build_status.py").read_text()
check("3. nothing that builds the feed reads the volumes", "volumes" not in bs and "docs/volumes" not in bs)
check("3. the PDF is not under QPCP/ or research/", not rel.startswith(("QPCP/", "research/")))

site = (ROOT / "docs" / "assets" / "site.js").read_text()
check("4. the page is in the navigation", '["volumes.html", "Research volumes"]' in site and 'chrome("volumes.html")' in page)
text = re.sub(r"<[^>]+>", " ", page)
check("4. the page has no email address and no account or personal name",
      not re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", text) and "nareshgoud274" not in page)
print(f"{'FAILED' if fails else 'passed'}: {fails} failure(s)")
sys.exit(1 if fails else 0)
