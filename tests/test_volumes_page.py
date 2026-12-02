#!/usr/bin/env python3
"""The Research volumes page (docs/volumes.html), its maintainer decision (docs/volumes-decision.html)
and the published PDF.

  1. The PDF is published byte for byte: its SHA-256 is the one both pages show, Git stores exactly those
     bytes, and .gitattributes marks it binary so no checkout converts it.
  2. The page states what it is: an unreviewed archival snapshot of internal work, generated using
     ChatGPT by agents the maintainer operated, not independently reviewed, not an OpenAI publication or
     endorsement (also beside the download); what the Content Credentials do and do not attest; written
     proofs, not machine-checked, with selected statements formalised as steps whose scope and status the
     ledger records, never validating the volumes as a whole; not reviewed by a specialist; no priority;
     the conjecture unresolved; unfinished attempts and claimed obstructions, all unverified, "did not
     succeed" being an attempt, not a ruled-out approach; the missing archive/certificate/checkers and unchecked citations.
  3. The dated, hash-specific maintainer decision is published and linked from the page, including its
     open-step exception (S043, S048, S091, S094).
  4. The volumes stay outside every proof count and credit total: nothing that builds the feed reads them.
  5. The pages are in the navigation, and have no email address and no account or personal name.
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

decision = (ROOT / "docs" / "volumes-decision.html").read_text()
download = page[page.index("volumes/quantum_pcp"):page.index('id="volumes-sha256"')]
for desc, needle in (
        ("an unreviewed archival snapshot of internal work", "an unreviewed archival snapshot of internal written work"),
        ("beside the download: unreviewed and unverified", "<b>Unreviewed and unverified.</b>"),
        ("generated using ChatGPT by agents the maintainer operated", "generated using ChatGPT by agents operated by the project maintainer"),
        ("not independently reviewed", "It has not been\n      independently reviewed by anyone else."),
        ("not an OpenAI publication or endorsement", "not an OpenAI research publication or endorsement"),
        ("what the Content Credentials attest, narrowly", "They do not attest who\n      commissioned the work"),
        ("the hash, not the signature, identifies these bytes", "This download preserves the reviewed bytes, identified by that SHA-256"),
        ("written proofs, not machine-checked", "Written proofs, not machine-checked."),
        ("the volumes' own proofs are not checked in Lean", "The volumes' own proofs are not checked in Lean."),
        ("selected statements, in full or in narrower parts, are formalised as project steps",
         "Selected statements\n      from them, in full or in narrower parts, are formalised as project steps"),
        ("the ledger records each one's scope and current verification status",
         "records each one's scope and current verification status"),
        ("a verified step never verifies beyond its scope or validates the volumes as a whole",
         "it never verifies a source claim\n      beyond that scope and does not validate the volumes as a whole"),
        ("not reviewed by a specialist", "Not reviewed by a specialist."),
        ("no priority claimed", "No priority is claimed"),
        ("the conjecture is unresolved", "The quantum PCP conjecture is unresolved."),
        ("unfinished attempts and claimed obstructions", "unfinished attempts, and also obstructions they claim"),
        ("'did not succeed' is an attempt, not a ruled-out approach", '"Did not succeed" describes an attempt, not a\n      ruled-out approach'),
        ("the source archive, certificate and checkers are not included", "<b>not included and not publicly available here</b>"),
        ("citations not comprehensively checked", "<b>not been comprehensively checked</b>"),
        ("outside every proof count and credit total", "outside every proof count and every credit total")):
    check(f"2. the page says: {desc}", " ".join(needle.split()) in " ".join(page.split()), needle)
check("2. the page no longer denies that any of its statements is formalised (the ledger maps some to steps)",
      "None of its results has been formalised" not in page and "formalised or checked in Lean" not in page)
check("2. the formalisation sentence names no count, so it cannot go stale as steps are added or proved",
      not re.search(r"\b(none|no|one|two|three|four|five|six|seven|eight|nine|ten|\d+)\s+(of\s+(its|them|these)\s+)?"
                    r"(results?|statements?|steps?)\s+(has|have|is|are)\s+(been\s+)?(formalised|proved|verified)",
                    " ".join(page.split()), re.I))
check("2. the unreviewed status and the non-endorsement sit beside the download link",
      "Unreviewed and unverified" in download and "not an OpenAI research publication" in " ".join(download.split()))

check("3. the decision names this exact file and hash, is dated, and is linked from the page",
      f'id="decision-sha256">{SHA}<' in decision and f"(SHA-256 {SHA})" in decision
      and re.search(r'id="decision-date">[A-Z][a-z]{2} \d{1,2}, \d{4}<', decision)
      and 'href="volumes-decision.html"' in page)
for desc, needle in (("an unreviewed archival snapshot", "as an unreviewed archival snapshot"),
                     ("internal, not independently reviewed, not an OpenAI publication or endorsement",
                      "it is internal work, not independently reviewed, and not an\n      OpenAI publication or endorsement"),
                     ("creates no map entry, note, slot, eligibility, status, step, count or credit",
                      "Publication creates no map entry, idea note, lane slot, builder eligibility,\n      reviewed status, founding step, proof count or credit"),
                     ("the caps and check requirements are unchanged; no precedent",
                      "It does not change the five-note and fifteen-map-entry\n      caps or any check requirement, and sets no precedent for later documents"),
                     ("the open-step exception, this archive only, credit to verified Lean proofs",
                      "open steps S043, S048, S091 and S094. I accept this\n      for this archive only; proofs of those steps are still credited to whoever submits a verified Lean proof.")):
    check(f"3. the decision says: {desc}", " ".join(needle.split()) in " ".join(decision.split()), needle)

bs = (ROOT / "scripts" / "build_status.py").read_text()
# What matters is that nothing that builds the feed READS the published archive: no path to its folder
# or file, and no PDF read. Naming the volumes as a step's declared source (steps.json "derivedFrom",
# validated in build_status.py) is metadata about a statement, not a read of the archive.
check("4. nothing that builds the feed reads the volumes (no docs/volumes path, no PDF file name, no .pdf read)",
      "docs/volumes" not in bs and "quantum_pcp_research_volumes" not in bs and ".pdf" not in bs)
check("4. the PDF is not under QPCP/ or research/", not rel.startswith(("QPCP/", "research/")))

site = (ROOT / "docs" / "assets" / "site.js").read_text()
check("5. the pages are in the navigation", '["volumes.html", "Research volumes"]' in site
      and 'chrome("volumes.html")' in page and 'chrome("volumes-decision.html")' not in decision)
for name, html in (("volumes.html", page), ("volumes-decision.html", decision)):
    text = re.sub(r"<[^>]+>", " ", html)
    check(f"5. {name} has no email address and no account or personal name",
          not re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", text) and "nareshgoud274" not in html)
print(f"{'FAILED' if fails else 'passed'}: {fails} failure(s)")
sys.exit(1 if fails else 0)
