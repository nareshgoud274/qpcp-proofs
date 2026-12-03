#!/usr/bin/env python3
"""Volume VIII on the Research volumes page (docs/volumes.html) and its own maintainer decision
(docs/volumes-viii-decision.html).

  1. The PDF is published byte for byte: its SHA-256 and size are the reviewed values, Git stores exactly
     those bytes (the index blob hashes to that SHA-256), and .gitattributes marks it binary.
  2. The page's Volume VIII block, below the Volumes I-VII material: the link, the hash, the review's
     suggested provenance wording verbatim (Author field "Agents operated from Codex"; Content Credentials
     naming ChatGPT and gpt-6-pro, not cryptographically validated; not an OpenAI publication or
     endorsement; not reviewed by a specialist), the certificate naming OpenAI OpCo, LLC, the volume's own
     page-1 status line, outside every count and credit and the ledger, the S108/S109 near-proofs and the
     S043/S096/S097 partial overlaps, and a link to the decision.
  3. The decision: a draft the maintainer confirms by merging; the date, time and time zone either the
     blank or filled in; the decision-maker by role; the exact file name, size and hash; the earlier
     Volumes I-VII exposure and its hash; S108 and S109 as near-proofs with pages; the partial overlaps
     and related steps; the audit's limits; these exact bytes only, no precedent; every rule unchanged;
     the S108/S109 provenance note (credit to the verified Lean proof, no proof badge, no independence
     claim).
  4. Outside every count and credit: nothing that builds the feed, no step record and no ledger file
     names the Volume VIII file or its hash.
  5. Neither page names the maintainer's account or a personal name, an email address
     or a local home path.
"""
import hashlib
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NAME = "quantum_pcp_continuation_VIII_openai_agents.pdf"
REL = f"docs/volumes/{NAME}"
SHA = "fbae2dcce6a0600b845e02cd4fce8d9fa8bc356621265ba50f65a031ed28c35b"
SIZE = 1_751_633
EARLIER_SHA = "56f53f74d186443429985a00a8aa06a3ff08c3ccf0d5e925005d3339c47ed9dc"
fails = 0


def check(desc, okay, detail=""):
    global fails
    fails += not okay
    print(f"  {'ok  ' if okay else 'FAIL'}  {desc}" + ("" if okay else f": {str(detail)[:400]}"))


def git(*a, text=True):
    out = subprocess.run(["git", "-C", str(ROOT), *a], capture_output=True, text=text).stdout
    return out.strip() if text else out


def norm(s):
    return " ".join(s.split())


data = (ROOT / REL).read_bytes()
check("1. the PDF's SHA-256 and size are the reviewed values", hashlib.sha256(data).hexdigest() == SHA and len(data) == SIZE,
      (hashlib.sha256(data).hexdigest(), len(data)))
check("1. it starts with %PDF", data[:5] == b"%PDF-")
check("1. .gitattributes marks it binary (no text conversion in any checkout)",
      "binary: set" in git("check-attr", "binary", REL) and "text: unset" in git("check-attr", "text", REL),
      git("check-attr", "-a", REL))
blob = git("cat-file", "blob", f":{REL}", text=False)
check("1. Git stores exactly these bytes (the index blob's SHA-256 is the reviewed value)",
      hashlib.sha256(blob).hexdigest() == SHA, hashlib.sha256(blob).hexdigest())

page = (ROOT / "docs" / "volumes.html").read_text()
decision = (ROOT / "docs" / "volumes-viii-decision.html").read_text()
# Wording is compared on the text with tags removed, whitespace normalised.
D = norm(re.sub(r"<[^>]+>", "", decision))

check("2. the Volume VIII block comes after the Volumes I-VII download (whose link stays the first on the page)",
      "volumes/quantum_pcp_research_volumes_I_VII" in page
      and page.index("volumes/quantum_pcp") == page.index("volumes/quantum_pcp_research_volumes_I_VII")
      and page.index('id="volume-viii"') > page.index('id="volumes-sha256"'))
viii = page[page.index('id="volume-viii"'):]
check("2. the block links the PDF and shows its hash",
      f'href="volumes/{NAME}"' in viii and f'id="volume-viii-sha256">{SHA}<' in viii)
REVIEW_WORDING = ("Internally generated research manuscript. The PDF's Author field says ‘Agents operated from Codex’. "
                  "Its embedded Content Credentials name ChatGPT and gpt-6-pro; those credentials have not been "
                  "cryptographically validated in this review. Maintainer provenance is declared, not independently "
                  "authenticated. This is not an OpenAI publication or endorsement, and has not been reviewed by a "
                  "specialist.")
m = re.search(r'id="volume-viii-provenance">(.*?)</p>', viii, re.S)
check("2. the provenance paragraph is the review's suggested wording, verbatim",
      m is not None and norm(m.group(1)) == REVIEW_WORDING, m and norm(m.group(1)))
STATUS = "“Status. This work has not resolved the Hamiltonian quantum PCP conjecture.”"
for desc, needle in (
        ("the certificate names OpenAI OpCo, LLC, as the bytes say, not validated",
         "The certificate in those Content Credentials names OpenAI OpCo, LLC; that, too, is what the bytes say, not a validated signature"),
        ("the volume's own page-1 status line", f"The volume's own status line (page 1): {STATUS}"),
        ("not machine-checked, not reviewed by a specialist", "The volume's own proofs are not checked in Lean, and it is not reviewed by a specialist."),
        ("outside every count, credit and the ledger",
         "It stays outside every proof count and every credit total on this site, and is not added to any volumes ledger."),
        ("S108 a near-proof by assembly, pages 57-58", "a near-proof by assembly of the open step S108 (pages 57–58)"),
        ("S109 a near-proof, pages 57 and 86-87", "a near-proof of the open step S109 (pages 57 and 86–87)"),
        ("the partial overlaps", "partial overlap with S043, S096 and S097"),
        ("credit stays with the verified Lean proof", "still credited to whoever submits a verified Lean proof"),
        ("exact bytes only, no precedent", "which applies to these exact bytes only and sets no precedent"),
        ("the sections above describe the Volumes I-VII file only",
         "The sections above describe the Volumes I–VII file only; what this section says is what applies to Volume VIII.")):
    check(f"2. the page says: {desc}", norm(needle) in norm(re.sub(r"<[^>]+>", "", viii)), needle)
check("2. the page links the Volume VIII decision", 'href="volumes-viii-decision.html"' in viii)

dt = re.search(r'id="decision-viii-datetime">([^<]*)<', decision)
check("3. the decision instant is filled in by the maintainer: no blank, no placeholder, a date, a clock time and a zone with its UTC offset",
      dt is not None and dt.group(1).strip() != "" and not any(x in dt.group(1) for x in ("[", "]", "_", "to be filled", "TBD"))
      and re.fullmatch(r"[A-Z][a-z]{2} \d{1,2}, \d{4}, \d{1,2}:\d{2} (AM|PM) [A-Z]{3,4} \([+-]\d{2}:\d{2}\)", dt.group(1)) is not None,
      dt and dt.group(1))
check("3. the decision instant is the maintainer's: Dec 3, 2026, 3:00 PM SGT (+08:00)", dt is not None and dt.group(1) == "Dec 3, 2026, 3:00 PM SGT (+08:00)",
      dt and dt.group(1))
check("3. the decision does not present itself as the file's first public exposure",
      'id="prior-exposure"' in decision and "already readable through the public pull request" in norm(decision)
      and "it is not the file's first public exposure" in norm(decision))
for desc, needle in (
        ("a draft the maintainer confirms by merging",
         "Draft, confirmed by merging. This record was prepared for the project maintainer. The maintainer confirms it "
         "by merging the pull request that adds it to main; before that merge it is not a decision."),
        ("the decision-maker, by role", "Decision-maker: the project maintainer."),
        ("the exact file name and hash", f"(quantum_pcp_continuation_VIII_openai_agents.pdf, SHA-256 {SHA})"),
        ("its size", "(198 pages, 1,751,633 bytes)"),
        ("an unreviewed archival snapshot, as an exception", "as an unreviewed archival snapshot, as an exception"),
        ("these exact bytes only, no precedent",
         "The exception is restricted to these exact bytes and sets no precedent for any later file"),
        ("the provenance wording", "Maintainer provenance is declared, not independently authenticated."),
        ("credentials not validated", "those credentials have not been cryptographically validated"),
        ("not an OpenAI publication, not specialist-reviewed",
         "It is not an OpenAI publication or endorsement, and has not been reviewed by a specialist."),
        ("the volume's own status line", STATUS),
        ("the earlier Volumes I-VII exposure", "Volume VIII is not the first public occurrence of that mathematics"),
        ("earlier exposure is not permission", "That earlier exposure is not permission to publish this file"),
        ("no independence claim", "its independence from the earlier volumes has not been established"),
        ("S108 a near-proof by assembly with pages", "S108: a near-proof by assembly of material on pages 57–58."),
        ("S109 a near-proof with pages", "S109: a near-proof, pages 57 and 86–87"),
        ("the partial overlaps", "Partial overlap. S043 (pages 85, 55, 115, 118), S096 (pages 55, 13, 112) and S097 (pages 55, 85, 115, 118)"),
        ("the related steps", "S037 (pages 37, 93, 108), S048 (pages 86, 110), S076 and S077 (pages 93, 109), S101 (page 124) and S111"),
        ("the remaining open steps", "No direct proof located for S047, S055, S057, S070, S110 and S112."),
        ("the audit's limits", "It makes no universal claim that no other informal argument in the volume could help an open step."),
        ("every rule unchanged",
         "All verification, admission, definition sign-off, lane, cap (the five-note and fifteen-map-entry caps), count "
         "and provenance rules are unchanged"),
        ("no count, credit, slot or status", "Publication creates no map entry, idea note, lane slot, builder eligibility, "
                                             "reviewed status, founding step, proof count or credit."),
        ("outside counts, credit and the ledger", "outside every proof count and every credit total, and is not added to any volumes ledger"),
        ("S108/S109 credit to the verified Lean proof",
         "Credit for S108 and for S109 goes to the contributor whose Lean proof passes the ordinary verification route"),
        ("no proof badge, no attribution from a title", "The volume receives no proof badge, and attribution is never changed because of a paper's title."),
        ("no rediscovery claim", "not described as an independent rediscovery or an uncoached test unless that is supported")):
    check(f"3. the decision says: {desc}", norm(needle) in D, needle)
check("3. the decision shows both hashes and links the file, the earlier decision and the page",
      f'id="decision-viii-sha256">{SHA}<' in decision and f'id="earlier-sha256">{EARLIER_SHA}<' in decision
      and f'href="volumes/{NAME}"' in decision and 'href="volumes-decision.html"' in decision
      and 'href="volumes.html#volume-viii"' in decision)
check("3. the decision uses the volumes page's navigation entry", 'chrome("volumes.html")' in decision)
check("3. the earlier decision is left as it was (it does not name this file's hash)",
      SHA not in (ROOT / "docs" / "volumes-decision.html").read_text())

# Nothing that builds the feed, no step record and no ledger file names this file or its hash.
watched = [ROOT / "steps.json", ROOT / "step-issues.json", *sorted((ROOT / "scripts").glob("*.py")),
           *sorted((ROOT / "admissions").glob("*.md")), ROOT / "QPCP" / "Statements.lean",
           *sorted((ROOT / "docs" / "volumes").glob("ledger*"))]
hits = [str(p.relative_to(ROOT)) for p in watched if p.is_file()
        and ("continuation_VIII" in p.read_text(errors="replace") or SHA in p.read_text(errors="replace"))]
check("4. no feed builder, step record, statement file or ledger file names the Volume VIII file or hash", not hits, hits)
check("4. the PDF is not under QPCP/ or research/", not REL.startswith(("QPCP/", "research/")))

owner = re.search(r'owner:\s*"([^"]+)"', (ROOT / "docs" / "assets" / "site.js").read_text()).group(1)
stem = re.match(r"[A-Za-z]+", owner).group(0)
for name, text in (("volumes.html", page), ("volumes-viii-decision.html", decision)):
    visible = re.sub(r"<[^>]+>", " ", text)
    check(f"5. {name}: no maintainer account or name, no email address, no local home path",
          owner.lower() not in text.lower() and stem.lower() not in text.lower()
          and not re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", visible) and "/Users/" not in text and "/home/" not in text)
print(f"{'FAILED' if fails else 'passed'}: {fails} failure(s)")
sys.exit(1 if fails else 0)
