#!/usr/bin/env python3
"""Volume VIII on the Research volumes page (docs/volumes.html), its own maintainer decision
(docs/volumes-viii-decision.html) and the later decision indexing it in a navigation ledger
(docs/volumes-viii-ledger-decision.html).

  1. The PDF is published byte for byte: its SHA-256 and size are the reviewed values, Git stores exactly
     those bytes (the index blob hashes to that SHA-256), and .gitattributes marks it binary.
  2. The page's Volume VIII block, below the Volumes I-VII material: the link, the hash, the review's
     suggested provenance wording verbatim (Author field "Agents operated from Codex"; Content Credentials
     naming ChatGPT and gpt-6-pro, not cryptographically validated; not an OpenAI publication or
     endorsement; not reviewed by a specialist), the certificate naming OpenAI OpCo, LLC, the volume's own
     page-1 status line, outside every count and credit, the dated history of the ledger (left out by the
     publication decision; indexed for navigation only by the later ledger decision, both linked), the
     S108/S109 near-proofs and the S043/S096/S097 partial overlaps, and a link to the decision. The wording
     is read from the Volume VIII section only: from its heading to the next peer section (the Volume IX
     section today) or the end of the main content, so a later section's similar wording cannot satisfy it.
     Negative cases, on copies of the page text, remove one caveat from the Volume VIII section only (the
     count-and-credit item, the not-machine-checked item, the certificate paragraph, the overlap item)
     while Volume IX keeps the same wording: each must fail.
  3. The decision: a draft the maintainer confirms by merging; the date, time and time zone either the
     blank or filled in; the decision-maker by role; the exact file name, size and hash; the earlier
     Volumes I-VII exposure and its hash; S108 and S109 as near-proofs with pages; the partial overlaps
     and related steps; the audit's limits; these exact bytes only, no precedent; every rule unchanged;
     the S108/S109 provenance note (credit to the verified Lean proof, no proof badge, no independence
     claim). Its text is pinned: with the one dated forward link to the later record removed, the page is
     byte for byte the published record (its SHA-256 at main ebb6f49).
  4. Outside every count and credit: nothing that builds the feed, no step record, and no file but the
     ledger generator (scripts/volumes_ledger.py), the Volume VIII ledger files and the pages names the
     Volume VIII file or its hash; the Volumes I-VII ledger files do not.
  5. None of the three pages names the maintainer's account or a personal name, an email address
     or a local home path.
  6. The ledger decision: a draft confirmed by merging, taking effect at that merge (not backdated); its
     instant exactly "Dec 3, 2026, 19:00 SGT (+08:00)" (no blank, no placeholder, a clock time and a zone);
     the decision-maker by role; the exact PDF file name and hash; the two 121-row index files and their
     hashes; what it supersedes (only the exclusion from a navigation ledger; no other or revised PDF; the
     213-row Volumes I-VII ledger unchanged); what a row is (document labels; document-stated, unverified
     status; not review outcomes); provenance unchanged; no admission, formal mapping, proof badge, lane
     entry, builder eligibility, progress denominator, count or credit; every rule unchanged; the overlap
     context, S108/S109 keeping their Volumes I-VII derivations, credit following the Lean proof, no
     independence inferred, no new first-exposure date; and the corrected locator (equation (53) on page 56,
     continued on page 57; equation (57) on page 58).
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
decision_page = (ROOT / "docs" / "volumes-viii-decision.html").read_text()
# The only addition to the published record: one dated forward link to the later ledger decision.
FORWARD = ('  <p class="small sans note" id="later-record">Later record: a separate maintainer decision of Dec 3, 2026, 19:00 SGT\n'
           '    (+08:00), in effect from the merge that added it, indexes this file in a navigation ledger; see the\n'
           '    <a href="volumes-viii-ledger-decision.html">Volume VIII ledger decision</a>. The text of this record below is\n'
           '    unchanged.</p>\n')
PUBLISHED_SHA = "56b1e5076277b2ec3c5324a1484f41ef3b8bd3c41b52c431b6df6f38b34d2e52"  # the record at main ebb6f49
decision = decision_page.replace(FORWARD, "", 1)
# Wording is compared on the text with tags removed, whitespace normalised.
D = norm(re.sub(r"<[^>]+>", "", decision))

check("2. the Volume VIII block comes after the Volumes I-VII download (whose link stays the first on the page)",
      "volumes/quantum_pcp_research_volumes_I_VII" in page
      and page.index("volumes/quantum_pcp") == page.index("volumes/quantum_pcp_research_volumes_I_VII")
      and page.index('id="volume-viii"') > page.index('id="volumes-sha256"'))


def plain(html):
    return norm(re.sub(r"<[^>]+>", "", html))


def section(text, anchor):
    """The section headed <h2 id="anchor">, ending before the next peer section (the next <h2) or, for the
    last section, before </main>. None if the heading or the end of the main content is missing."""
    start = text.find(f'<h2 id="{anchor}"')
    if start < 0:
        return None
    ends = [i for i in (text.find("<h2", start + 1), text.find("</main>", start + 1)) if i >= 0]
    return text[start:min(ends)] if ends else None


REVIEW_WORDING = ("Internally generated research manuscript. The PDF's Author field says ‘Agents operated from Codex’. "
                  "Its embedded Content Credentials name ChatGPT and gpt-6-pro; those credentials have not been "
                  "cryptographically validated in this review. Maintainer provenance is declared, not independently "
                  "authenticated. This is not an OpenAI publication or endorsement, and has not been reviewed by a "
                  "specialist.")
STATUS = "“Status. This work has not resolved the Hamiltonian quantum PCP conjecture.”"
NEEDLES = (
        ("the certificate names OpenAI OpCo, LLC, as the bytes say, not validated",
         "The certificate in those Content Credentials names OpenAI OpCo, LLC; that, too, is what the bytes say, not a validated signature"),
        ("the volume's own page-1 status line", f"The volume's own status line (page 1): {STATUS}"),
        ("not machine-checked, not reviewed by a specialist", "The volume's own proofs are not checked in Lean, and it is not reviewed by a specialist."),
        ("outside every count and credit",
         "It stays outside every proof count and every credit total on this site. It admits, proves and credits nothing"),
        ("the ledger's dated history: left out at publication, then indexed for navigation only",
         "Indexed for navigation only, under a later decision. The publication decision (Dec 3, 2026, 3:00 PM SGT (+08:00)) "
         "left this file out of every volumes ledger. A later maintainer decision (Dec 3, 2026, 19:00 SGT (+08:00)), in "
         "effect from the merge that published it, supersedes only that exclusion: its numbered assertions are indexed "
         "in a separate Volume VIII ledger, with the document's own status words (unverified) and no formal mapping, "
         "proof count or credit."),
        ("S108 a near-proof by assembly, pages 57-58", "a near-proof by assembly of the open step S108 (pages 57–58)"),
        ("S109 a near-proof, pages 57 and 86-87", "a near-proof of the open step S109 (pages 57 and 86–87)"),
        ("the partial overlaps", "partial overlap with S043, S096 and S097"),
        ("credit stays with the verified Lean proof", "still credited to whoever submits a verified Lean proof"),
        ("exact bytes only, no precedent", "which applies to these exact bytes only and sets no precedent"),
        ("the sections above describe the Volumes I-VII file only",
         "The sections above describe the Volumes I–VII file only; what this section says is what applies to Volume VIII."))


def viii_wording(text):
    """Every wording check on the Volume VIII section, as (description, ok, detail). Only that section is read,
    so text in a later section (Volume IX today) cannot satisfy them."""
    viii = section(text, "volume-viii")
    if viii is None:
        return [("2. the Volume VIII section exists and ends before the next section or </main>", False, "missing")]
    V = plain(viii)
    m = re.search(r'id="volume-viii-provenance">(.*?)</p>', viii, re.S)
    out = [("2. the section is one section: it holds one <h2> and no later section's anchor",
            viii.count("<h2") == 1 and 'id="volume-ix"' not in viii, viii.count("<h2")),
           ("2. the block links the PDF and shows its hash",
            f'href="volumes/{NAME}"' in viii and f'id="volume-viii-sha256">{SHA}<' in viii, ""),
           ("2. the provenance paragraph is the review's suggested wording, verbatim",
            m is not None and norm(m.group(1)) == REVIEW_WORDING, m and norm(m.group(1)))]
    out += [(f"2. the page says: {desc}", norm(needle) in V, needle) for desc, needle in NEEDLES]
    out += [("2. the page links the Volume VIII decision", 'href="volumes-viii-decision.html"' in viii, ""),
            ("2. the page links the ledger decision and the Volume VIII ledger, and no longer says it is in no ledger",
             'href="volumes-viii-ledger-decision.html"' in viii and 'href="volumes-ledger.html#volume-VIII"' in viii
             and "is not added to any volumes ledger" not in text, "")]
    return out


for desc, okay, detail in viii_wording(page):
    check(desc, okay, detail)
viii = section(page, "volume-viii") or ""

# Negative cases, on copies of the page text (nothing on disk changes): remove one caveat from the Volume VIII
# section only, while the Volume IX section still carries the same wording. Bounded to its own section, the
# Volume VIII check for that caveat must fail, and no check fails but those whose wording was in the removed text.
REMOVALS = (
    ("the 'Outside every count and credit' item", r"<li><b>Outside every count and credit\.</b>.*?</li>",
     "2. the page says: outside every count and credit"),
    ("the 'Written arguments, not machine-checked' item", r"<li><b>Written arguments, not machine-checked\.</b>.*?</li>",
     "2. the page says: not machine-checked, not reviewed by a specialist"),
    ("the certificate (not a validated signature) paragraph",
     r'<p class="small sans">The certificate in those Content Credentials.*?</p>',
     "2. the page says: the certificate names OpenAI OpCo, LLC, as the bytes say, not validated"),
    ("the overlap item", r"<li><b>Overlap with open steps\.</b>.*?</li>", "2. the page says: the partial overlaps"))
NEEDLE_OF = {f"2. the page says: {d}": n for d, n in NEEDLES}
for label, pattern, target in REMOVALS:
    removed = re.findall(pattern, viii, flags=re.S)
    changed, n = re.subn(pattern, "", viii, flags=re.S)
    mutated = page.replace(viii, changed, 1)
    later = section(mutated, "volume-ix") or ""
    failed = {d for d, ok, _ in viii_wording(mutated) if not ok}
    in_removed = {d for d, nd in NEEDLE_OF.items() if removed and norm(nd) in plain(removed[0])}
    check(f"2. negative: {label} removed from the Volume VIII section only (one match; Volume IX unchanged and still "
          "carrying that wording, which a slice to the end of the page would have accepted) fails that check",
          n == 1 and viii and later == section(page, "volume-ix") and norm(NEEDLE_OF[target]) in plain(later)
          and norm(NEEDLE_OF[target]) in plain(mutated[mutated.index('id="volume-viii"'):])
          and target in failed and failed <= in_removed, (n, sorted(failed)))
# A later section that repeats every Volume VIII caveat cannot stand in for a missing Volume VIII section body.
gutted = page.replace(viii, viii[:viii.index("</h2>") + 5] + "\n", 1) if viii else page
check("2. negative: a Volume VIII section emptied of its body fails every wording check, though Volume IX follows",
      [ok for d, ok, _ in viii_wording(gutted) if d.startswith("2. the page says")] == [False] * len(NEEDLES))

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
check("3. the published record is unchanged: only one dated forward link was added, after its heading",
      decision_page.count(FORWARD) == 1 and hashlib.sha256(decision.encode()).hexdigest() == PUBLISHED_SHA
      and decision_page.index(FORWARD) == decision_page.index("<h1>Maintainer decision: Volume VIII</h1>\n") + len(
          "<h1>Maintainer decision: Volume VIII</h1>\n"), hashlib.sha256(decision.encode()).hexdigest())
check("3. the earlier decision is left as it was (it does not name this file's hash)",
      SHA not in (ROOT / "docs" / "volumes-decision.html").read_text())

# Nothing that builds the feed, no step record and no other ledger file names this file or its hash. The
# Volume VIII ledger decision permits exactly these readers: the ledger generator and the Volume VIII ledger.
ALLOWED = {"scripts/volumes_ledger.py", "docs/volumes/ledger-viii.csv", "docs/volumes/ledger-viii.json"}
watched = [ROOT / "steps.json", ROOT / "step-issues.json", *sorted((ROOT / "scripts").glob("*")),
           *sorted((ROOT / "admissions").glob("*.md")), ROOT / "QPCP" / "Statements.lean",
           *sorted((ROOT / "docs" / "volumes").glob("ledger*")), *sorted((ROOT / "docs" / "volumes").glob("*.json"))]
watched = sorted({p for p in watched if p.is_file()})


def names_viii(p):
    text = p.read_bytes().decode("utf-8", errors="replace")
    return "continuation_VIII" in text or SHA in text


hits = [str(p.relative_to(ROOT)) for p in watched if str(p.relative_to(ROOT)) not in ALLOWED and names_viii(p)]
check("4. no feed builder, step record, statement file or other ledger or data file names the Volume VIII file or hash",
      not hits and any(str(p.relative_to(ROOT)) == "docs/volumes/ledger.json" for p in watched)
      and any(str(p.relative_to(ROOT)) == "scripts/build_status.py" for p in watched), hits)
check("4. the permitted readers are exactly those: the generator names the file and hash; ledger-viii.json the hash",
      all((ROOT / f).is_file() for f in ALLOWED) and names_viii(ROOT / "scripts" / "volumes_ledger.py")
      and SHA in (ROOT / "docs" / "volumes" / "ledger-viii.json").read_text()
      and "continuation_VIII" not in (ROOT / "docs" / "volumes" / "ledger-viii.csv").read_text())
check("4. the PDF is not under QPCP/ or research/", not REL.startswith(("QPCP/", "research/")))

owner = re.search(r'owner:\s*"([^"]+)"', (ROOT / "docs" / "assets" / "site.js").read_text()).group(1)
stem = re.match(r"[A-Za-z]+", owner).group(0)
LD = (ROOT / "docs" / "volumes-viii-ledger-decision.html").read_text()
for name, text in (("volumes.html", page), ("volumes-viii-decision.html", decision_page),
                   ("volumes-viii-ledger-decision.html", LD)):
    visible = re.sub(r"<[^>]+>", " ", text)
    check(f"5. {name}: no maintainer account or name, no email address, no local home path",
          owner.lower() not in text.lower() and stem.lower() not in text.lower()
          and not re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", visible) and "/Users/" not in text and "/home/" not in text)

# 6. The ledger decision
LDT = norm(re.sub(r"<[^>]+>", "", LD))
ldt = re.search(r'id="decision-viii-ledger-datetime">([^<]*)<', LD)
inst = ldt.group(1) if ldt else ""
check("6. the decision instant is filled in: no blank, no placeholder, a date, a 24-hour clock time and a zone with its UTC offset",
      inst.strip() != "" and not any(x in inst for x in ("[", "]", "_", "to be filled", "TBD", "XX", "??"))
      and re.fullmatch(r"[A-Z][a-z]{2} \d{1,2}, \d{4}, (?:[01]\d|2[0-3]):[0-5]\d [A-Z]{3,4} \([+-]\d{2}:\d{2}\)", inst) is not None, inst)
check("6. the decision instant is the maintainer's: Dec 3, 2026, 19:00 SGT (+08:00)", inst == "Dec 3, 2026, 19:00 SGT (+08:00)", inst)
check("6. the instant appears once in the decision and is the one the old page's forward link and volumes.html give",
      LD.count("Dec 3, 2026, 19:00 SGT (+08:00)") == 1 and inst in norm(FORWARD) and inst in norm(re.sub(r"<[^>]+>", "", viii)))
V8_CSV_SHA = "1902a804d0d0d91f99675effae2d8ffe7df761c7fe224a87a1db1553b00c9943"
V8_JSON_SHA = "ddb66818fbe36d5a132c16176f49ccc7df8e07318e48d3353ceb21295ef047ed"
check("6. it shows the PDF's hash and the two index files' hashes, and they are the committed files' hashes",
      f'id="ledger-decision-pdf-sha256">{SHA}<' in LD and f'id="ledger-viii-csv-sha256">{V8_CSV_SHA}<' in LD
      and f'id="ledger-viii-json-sha256">{V8_JSON_SHA}<' in LD and f'id="earlier-ledger-sha256">{EARLIER_SHA}<' in LD
      and hashlib.sha256((ROOT / "docs" / "volumes" / "ledger-viii.csv").read_bytes()).hexdigest() == V8_CSV_SHA
      and hashlib.sha256((ROOT / "docs" / "volumes" / "ledger-viii.json").read_bytes()).hexdigest() == V8_JSON_SHA)
for desc, needle in (
        ("a draft confirmed by merging, taking effect at the merge",
         "Draft, confirmed by merging. This record was prepared for the project maintainer. The maintainer confirms it by "
         "merging the pull request that adds it to main; it takes effect at that merge, and before that merge it is not a decision."),
        ("not backdated", "It is not backdated to the earlier Volume VIII publication decision"),
        ("the decision-maker, by role", "Decision-maker: the project maintainer."),
        ("the exact file name and hash", f"(quantum_pcp_continuation_VIII_openai_agents.pdf, SHA-256 {SHA}) in a separate navigation ledger of 121 rows."),
        ("what it supersedes, only", "This supersedes only the exclusion of this file from a navigation ledger in the "
                                     "Volume VIII publication decision; every other part of that decision stands."),
        ("no other or revised PDF", "It applies to these exact bytes only and authorizes no other PDF and no revised version of this one."),
        ("the reviewed index revision", "These are the reviewed index revision; a later correction to the index changes these hashes"),
        ("the I-VII ledger unchanged", "The Volumes I–VII ledger (ledger.csv and ledger.json, 213 rows, bound to SHA-256 "
                                       f"{EARLIER_SHA}) and its source identity are unchanged byte for byte."),
        ("VIII:21.1 is not VII:21.1", "VIII:21.1, Exact output compression, page 56 of the Volume VIII file, is not VII:21.1"),
        ("rows index numbered assertions; kinds and titles are the document's labels",
         "Each row locates one numbered Theorem, Lemma, Proposition or Corollary by PDF and printed page. Its kind and title are the document's own labels."),
        ("status quotes are document-stated, unverified, not review outcomes",
         "The status column quotes the document's words; those words are its claims, not review outcomes. Neither the word "
         "Theorem nor a quotation about an internal replay, certificate or proof is a review outcome on this site."),
        ("the fallback scope labels", "the label explains the quotation chosen and is not itself a quotation or a finding"),
        ("provenance unchanged", "The volume is an internal, agent-written manuscript, not reviewed by a specialist, and not an "
                                 "OpenAI publication or endorsement. Its Content Credentials have not been cryptographically validated"),
        ("no admission, mapping, badge, lane, eligibility, denominator, count or credit",
         "Indexing creates no admission, formal mapping, proof badge, lane entry, builder eligibility, progress denominator, proof count or credit."),
        ("the row number is index size only", "The number of rows is the size of the index, not a number of proved or reviewed results."),
        ("every rule unchanged", "All verification, admission, definition sign-off, lane, cap (the five-note and fifteen-map-entry caps), "
                                 "count and provenance rules are unchanged"),
        ("the overlap context", "records the known overlap: near-proofs of the open steps S108 and S109, and partial overlap with S043, S096 and S097"),
        ("S108/S109 keep their I-VII derivations", "S108 and S109 keep their existing derivations from the Volumes I–VII file (VI:18.1 and VII:21.1)"),
        ("credit follows the Lean proof", "formal proof credit follows the Lean proof that passes the ordinary verification route"),
        ("no independence inferred", "Neither independence from the earlier volumes nor a contributor's use of a source is inferred."),
        ("not a new first-exposure date", "This ledger is not a new date of first public exposure for anything in the file."),
        ("the corrected locator", "equation (53) is printed at the bottom of page 56 and continued in prose on page 57; the "
                                  "comparison, equation (57), is on page 58."),
        ("nearby rows are not sources", "VIII:21.1 (page 56), VIII:32.1 (page 86) and VIII:33.1 (page 88) are near that material but "
                                        "are not recorded as sources of S108 or S109"),
        ("navigation policy only", "This is a narrow change in navigation policy. It is not a decision about the correctness of the manuscript")):
    check(f"6. the ledger decision says: {desc}", norm(needle) in LDT, needle)
check("6. the ledger decision links both records, the PDF, both index files and the ledger page; no step link",
      'href="volumes-viii-decision.html"' in LD and f'href="volumes/{NAME}"' in LD and 'href="volumes/ledger-viii.csv"' in LD
      and 'href="volumes/ledger-viii.json"' in LD and 'href="volumes-ledger.html#volume-VIII"' in LD
      and 'chrome("volumes.html")' in LD and "step.html" not in LD)
check("6. no draft locator survives: equations (53) and (57) are never placed on pages 57-58 together",
      not re.search(r"\(53\)[^.]*(?:pages?|pp\.) 57[–-]58", LDT + norm(re.sub(r"<[^>]+>", "", page))))
print(f"{'FAILED' if fails else 'passed'}: {fails} failure(s)")
sys.exit(1 if fails else 0)
