#!/usr/bin/env python3
"""Volume XII on the Research volumes page (docs/volumes.html) and its own maintainer decision
(docs/volumes-xii-decision.html).

  1. The PDF is published byte for byte: its SHA-256 and size are the reviewed values, Git stores exactly
     those bytes (the index blob hashes to that SHA-256), and .gitattributes marks it binary.
  2. The page's Volume XII block, after the Volume XI block: the link, the hash, the provenance wording
     (the PDF's Author field is empty; Content Credentials naming ChatGPT and gpt-6-2-thinking, not
     cryptographically validated; not an OpenAI publication or endorsement; not reviewed by a specialist),
     the certificate naming OpenAI OpCo, LLC, the note's own page-1 words verbatim (the conjecture remains
     unresolved; a single-session note; the six-hour run with a group of agents was not available), its
     claims about named researchers' published work unreviewed and its own, outside every count and credit,
     in no volumes ledger, its declared relationship to Volume XI (reference [1] calls XI the preceding
     "private manuscript"; the note's account at writing, not a statement that the file is private now; no
     recertification of XI's proofs, no independent authorship or review established; the XI hash never
     named in the section), the overlap result (no near-proof, no partial overlap; related material for S096
     and S097, page 6, section 4.2, with why it is only related; no direct proof located for S076 and S077,
     at main 78070bf), and a link to the decision. Outside the quoted
     words, the section never mentions agents or Codex, so it cannot describe the note as multi-agent work.
     The wording is read from the Volume XII section only: from its heading to the next peer section (<h2>)
     or the end of the main content. Negative cases, on copies of the page text, append a later section
     repeating the Volume XII body and remove one caveat from the Volume XII section: each must fail. Naming
     an Author, swapping the software agent, calling the note multi-agent work, claiming a near-proof or a
     partial overlap, or claiming that the note authenticated the archived XI file must fail too. The earlier sections and links are still there.
  3. The decision: a draft the maintainer confirms by merging, not backdated; the instant exactly
     "Dec 5, 2026, 10:00 SGT (+08:00)" (no blank, no placeholder, a date, a clock time and a zone with its
     offset); the decision-maker by role; the exact file name, size, page count and hash; readable through
     the public pull request before the site merge (not its first public exposure); the declared relationship to
     Volume XI; the overlap result with pages (related material for S096 and S097, no partial overlap), every
     step open at main 78070bf graded exactly once; the audit's limits; these exact bytes only,
     no precedent; every rule unchanged; formal proof credit follows the verified Lean proof; no
     independence inferred; not in any ledger; the same rule on agents and Codex outside the quoted words.
  4. Outside every count and credit: no feed builder, step record, admission record, Statements.lean,
     ledger file or other data file names the Volume XII file or its hash; the ledger files, the ledger
     page, the older decision pages (Volume XI's included), the Volume IX and XI files and the questions
     files are byte for byte what they were.
  5. Neither page names the maintainer's account or a personal name, an email address or a local home
     path.

Run with an argument PATH to check another copy of the decision page instead (used to show that a
blank, placeholder or clock-less instant is refused).
"""
import hashlib
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NAME = "quantum_pcp_continuation_XII.pdf"
REL = f"docs/volumes/{NAME}"
SHA = "d965da71ade741700ac84ebec97ae6fba9647ccf784c218e59659dbf9c2c61cb"
SIZE = 326_069
INSTANT = "Dec 5, 2026, 10:00 SGT (+08:00)"
OPEN_STEPS = ("S076", "S077", "S096", "S097")
# Files this publication must leave byte for byte as they were at main 78070bf, plus the Volume XI files
# added just before it.
UNCHANGED = {
    "docs/volumes/ledger.csv": "ebb07ca0137f1f21ed1624f9b12639b479c9c822fd978ae82d4c31389fc52b7c",
    "docs/volumes/ledger.json": "f70ed5f82b0f2db0b7af1d83735d0f84d946d466aea293e0eaddb32c66daaeb6",
    "docs/volumes/ledger-viii.csv": "1902a804d0d0d91f99675effae2d8ffe7df761c7fe224a87a1db1553b00c9943",
    "docs/volumes/ledger-viii.json": "ddb66818fbe36d5a132c16176f49ccc7df8e07318e48d3353ceb21295ef047ed",
    # Re-pinned deliberately by the ledger wording follow-up: only the Volume VIII paragraph's S108/S109 sentence
    # changed (no longer "the open steps"; dated to the publication decision, with a link to the map).
    # Re-pinned deliberately again by volume batch 2b, under the Volume VIII admissions decision (Dec 7, 2026,
    # 5:30 PM SGT): only its present-tense sentences changed (S118, S119 and S120 admitted from Volume VIII, the
    # source given in words in each admission record; the NO_FORMAL row text) (VIII-DECISION-r3 section 3 items 4-6).
    "docs/volumes-ledger.html": "d8028828602c3ff2a117d50cc6aa7a8711088cf3b955bb9ae6454349dce28fee",
    "docs/volumes-viii-ledger-decision.html": "a3168787f925060b270a4b83da86d356a9c284287742cb297b32602f135ba76e",
    "docs/volumes/questions.json": "1e2d2852c9466069090762e93bd1c8c2ec74e30dd2733ca3f6d599b53259f86d",
    "docs/volumes-questions.html": "28ed6d77c2a1f34c2ca27d589438e8912f3f90b050f9c52ed97c1c4ac989582e",
    "scripts/volumes_ledger.py": "7095705dd8e05892305fafd8d40db89a505edc2d4a3451646460d0862f6eb04d",
    "docs/volumes-decision.html": "b9f39465879a6474ae8098f78740c7433738f36fe77b87c238de5e1fd7138e2f",
    "docs/volumes-viii-decision.html": "a055463266e13fe4951202e5e9d1557dc043209274c6fa1053f78bdc3752ed5a",
    "docs/volumes-ix-decision.html": "6d62c0b3dea9a92f5c44b5eb4080d8b0b1d5f476663ffa8a3c672063df89dfdb",
    "docs/volumes-xi-decision.html": "05cf61f7ed65a30e0fb2952dbb5b2bda4a4cdfee23144d46365fcc4add222a72",
    "docs/volumes/quantum_pcp_continuation_IX_codex_agents.pdf": "8c852a45bfae82ae75b770c4b1ecd507a62aecfa95a95a61de4fcb3983da4021",
    "docs/volumes/quantum_pcp_continuation_XI_codex_agents.pdf": "7254c94331636a54c58705b8eb9a85f93b8337df9bdb7270c297e59b2825e71d",
}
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


def plain(html):
    return norm(re.sub(r"<[^>]+>", "", html))


DECISION_PATH = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "docs" / "volumes-xii-decision.html"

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
decision = DECISION_PATH.read_text()
# The note's own words, page 1, verbatim. Only inside these quotes may agents or Codex be mentioned.
UNRESOLVED = "“The quantum PCP conjecture remains unresolved.”"
OWN = ("“Provenance and scope. This is a limited, single-session continuation produced in ChatGPT. The requested further "
       "six-hour execution and independent group of at least five Codex agents were not available in this session. No "
       "such execution, agent attribution, independent review, or proof-assistant certification is claimed.”")

check("2. the Volume XII block comes after the Volume XI block, which comes after the Volume IX block",
      '<h2 id="volume-xii"' in page and '<h2 id="volume-xi"' in page and '<h2 id="volume-ix"' in page
      and page.index('<h2 id="volume-ix"') < page.index('<h2 id="volume-xi"') < page.index('<h2 id="volume-xii"'))


def section(text, anchor):
    """The section headed <h2 id="anchor">, ending before the next peer section (the next <h2) or, for the
    last section, before </main>. None if the heading or the end of the main content is missing."""
    start = text.find(f'<h2 id="{anchor}"')
    if start < 0:
        return None
    ends = [i for i in (text.find("<h2", start + 1), text.find("</main>", start + 1)) if i >= 0]
    return text[start:min(ends)] if ends else None


def outside_quotes(T):
    """The plain text with the note's own quoted words removed."""
    return T.replace(norm(OWN), " ").replace(norm(UNRESOLVED), " ")


# Outside the quoted words: no mention of agents or of Codex at all, hence no description as multi-agent work.
AGENTS = re.compile(r"agent|codex", re.I)
PROVENANCE = ("Internally generated research note. The PDF's Author field is empty. Its embedded Content Credentials name "
              "ChatGPT and gpt-6-2-thinking; those credentials have not been cryptographically validated in this review. "
              "Maintainer provenance is declared, not independently authenticated. This is not an OpenAI publication or "
              "endorsement, and has not been reviewed by a specialist.")
OVERLAP = ("An internal overlap review (not a specialist review), against the four steps open at main 78070bf (S076, "
           "S077, S096 and S097), found no near-proof and no partial overlap. It found related material for S096 and "
           "S097 (page 6, section 4.2: for one fixed, satisfiable family of diagonal checks on neighbouring clock bits, "
           "every basis string that is not a legal clock string violates at least one check, so the penalty is bounded "
           "below on the illegal subspace only, and the checks vanish on the legal strings; the step from basis strings "
           "to all states is asserted, not developed, and the page's worked proof is mainly a clock-gradient estimate "
           "for a different Hamiltonian; not a general proof for a list of Boolean constraints), and no direct proof "
           "located for S076 or S077.")
RELATION = ("The note says it consulted Continuation XI, which reference [1] on page 10 calls the preceding “private "
            "manuscript”; page 1 says its earlier historical archive was not inspected. That is the note's account of its "
            "source at writing, not a statement that the archived file is private now. It does not recertify XI's earlier "
            "proofs or establish independent authorship or review.")
XI_SHA = "7254c94331636a54c58705b8eb9a85f93b8337df9bdb7270c297e59b2825e71d"
NEEDLES = (
        ("the certificate names OpenAI OpCo, LLC, as the bytes say, not validated",
         "The certificate in those Content Credentials names OpenAI OpCo, LLC; that, too, is what the bytes say, not a validated signature"),
        ("the note's own words, verbatim: unresolved, single-session, the six-hour run not available",
         f"The note's own words (page 1): {UNRESOLVED} and {OWN}"),
        ("a single-session note and nothing more", "By its own account it is a single-session note, and this site describes it as nothing more."),
        ("its claims about named researchers' published work are unreviewed and its own",
         "What the note says about published constructions and results by named researchers is the document's own "
         "reading. Those claims have not been reviewed here, and this site does not adopt them."),
        ("not machine-checked, not reviewed by a specialist", "The note's own proofs are not checked in Lean, and it is not reviewed by a specialist."),
        ("outside every count and credit",
         "It stays outside every proof count and every credit total on this site. It admits, proves and credits nothing"),
        ("in no volumes ledger", "Not in any volumes ledger. This file is not indexed in the volumes ledger, in the Volume VIII "
                                 "ledger or in any other ledger, and no step is derived from it."),
        ("the overlap result at main 78070bf: related material for S096 and S097, page 6", OVERLAP),
        ("its declared relationship to Volume XI", RELATION),
        ("which page numbers are used", "Page numbers are the PDF's, which equal its printed ones."),
        ("credit stays with the verified Lean proof", "still credited to whoever submits a verified Lean proof"),
        ("exact bytes only, no precedent", "which applies to these exact bytes only and sets no precedent"),
        ("this section is what applies to Volume XII", "what this section says is what applies to Volume XII"))
WRONG = re.compile(r"near-proof (?:of|by)|nearly proves|complete proof of|proves S\d|multi-agent|agents operated"
                   r"|partial overlap (?:with|of) S|partially overlaps|authenticat\w* (?:the )?(?:archived )?(?:Volume )?XI"
                   r"|refut", re.I)


def xii_wording(text):
    """Every wording check on the Volume XII section, as (description, ok, detail). Only that section is read,
    so text in a later section cannot satisfy them."""
    xii = section(text, "volume-xii")
    if xii is None:
        return [("2. the Volume XII section exists and ends before the next section or </main>", False, "missing")]
    XII = plain(xii)
    m = re.search(r'id="volume-xii-provenance">(.*?)</p>', xii, re.S)
    rest = outside_quotes(XII)
    out = [("2. the section is one section: it holds one <h2>", xii.count("<h2") == 1, xii.count("<h2")),
           ("2. the block links the PDF and shows its hash",
            f'href="volumes/{NAME}"' in xii and f'id="volume-xii-sha256">{SHA}<' in xii, ""),
           ("2. the provenance paragraph (Author field empty; ChatGPT and gpt-6-2-thinking)",
            m is not None and norm(m.group(1)) == PROVENANCE, m and norm(m.group(1)))]
    out += [(f"2. the page says: {desc}", norm(needle) in XII, needle) for desc, needle in NEEDLES]
    out += [("2. outside the note's quoted words, the section mentions no agents and no Codex",
             not AGENTS.search(rest), AGENTS.search(rest) and rest[max(0, AGENTS.search(rest).start() - 60):AGENTS.search(rest).end() + 20]),
            ("2. the section claims no near-proof or complete proof and never says multi-agent",
             not WRONG.search(rest), WRONG.search(rest) and WRONG.search(rest).group(0)),
            ("2. the section never names the Volume XI hash (no claim that the note authenticated that file)",
             XI_SHA not in xii, ""),
            ("2. the page links the Volume XII decision", 'href="volumes-xii-decision.html"' in xii, "")]
    return out


for desc, okay, detail in xii_wording(page):
    check(desc, okay, detail)
xii = section(page, "volume-xii") or ""

later_section = '<h2 id="volume-later">A later file</h2>\n' + xii[xii.index("</h2>") + 5:] if xii else ""
with_later = page.replace("</main>", later_section + "</main>", 1)
NEEDLE_OF = {f"2. the page says: {d}": n for d, n in NEEDLES}
check("2. negative control: with a later section appended, the Volume XII checks still pass",
      all(ok for _, ok, _ in xii_wording(with_later)) and section(with_later, "volume-xii") == xii)
for label, pattern, target in (
        ("the 'Outside every count and credit' item", r"<li><b>Outside every count and credit\.</b>.*?</li>",
         "2. the page says: outside every count and credit"),
        ("the 'Written arguments, not machine-checked' item", r"<li><b>Written arguments, not machine-checked\.</b>.*?</li>",
         "2. the page says: not machine-checked, not reviewed by a specialist"),
        ("the certificate (not a validated signature) paragraph",
         r'<p class="small sans">The certificate in those Content Credentials.*?</p>',
         "2. the page says: the certificate names OpenAI OpCo, LLC, as the bytes say, not validated"),
        ("the note's own words", r'<p id="volume-xii-own-words">.*?</p>',
         "2. the page says: the note's own words, verbatim: unresolved, single-session, the six-hour run not available"),
        ("the 'claims about others' work are its own' item", r'<li id="volume-xii-claims">.*?</li>',
         "2. the page says: its claims about named researchers' published work are unreviewed and its own"),
        ("the 'Not in any volumes ledger' item", r'<li id="volume-xii-ledger">.*?</li>', "2. the page says: in no volumes ledger"),
        ("the overlap item", r'<li id="volume-xii-overlap">.*?</li>',
         "2. the page says: the overlap result at main 78070bf: related material for S096 and S097, page 6"),
        ("the relationship-to-XI paragraph", r'<p id="volume-xii-relation">.*?</p>',
         "2. the page says: its declared relationship to Volume XI")):
    removed = re.findall(pattern, xii, flags=re.S)
    changed, n = re.subn(pattern, "", xii, flags=re.S)
    mutated = with_later.replace(xii, changed, 1)
    failed = {d for d, ok, _ in xii_wording(mutated) if not ok}
    in_removed = {d for d, nd in NEEDLE_OF.items() if removed and norm(nd) in plain(removed[0])}
    check(f"2. negative: {label} removed from the Volume XII section only (one match; the later section still carries "
          "that wording, which a slice to the end of the page would have accepted) fails that check",
          n == 1 and norm(NEEDLE_OF[target]) in plain(section(mutated, "volume-later") or "")
          and norm(NEEDLE_OF[target]) in plain(mutated[mutated.index('id="volume-xii"'):])
          and target in failed and failed <= in_removed, (n, sorted(failed)))
xii_flat = re.sub(r"\s+", " ", xii)
for label, old, new in (
        ("an Author named", "The PDF's Author field is empty.", "The PDF's Author field says ‘Agents operated from Codex’."),
        ("the software agent swapped", "name ChatGPT and gpt-6-2-thinking;", "name ChatGPT and gpt-6-pro;"),
        ("the note called multi-agent work", "By its own account it is a single-session note, and this site describes it as nothing more.",
         "It is multi-agent work."),
        ("a mention of agents outside the quoted words", "This is not an OpenAI publication",
         "It was produced by a group of agents. This is not an OpenAI publication"),
        ("a near-proof claimed", "found no near-proof and", "found a near-proof of S097 and"),
        ("a partial overlap claimed", "found no near-proof and no partial overlap. It found related material for S096 and S097",
         "found no near-proof. It found partial overlap with S096 and S097"),
        ("the explanation dropped", "the step from basis strings to all states is asserted, not developed, and the page's "
         "worked proof is mainly a clock-gradient estimate for a different Hamiltonian; ", ""),
        ("the file said to be private now", "not a statement that the archived file is private now",
         "and the archived file is private now"),
        ("the recertification caveat dropped", " It does not recertify XI's earlier proofs or establish independent "
         "authorship or review.", ""),
        ("the note said to have authenticated the XI file", "page 1 says its earlier historical archive was not inspected.",
         "page 1 says its earlier historical archive was not inspected. The note authenticated the archived XI file.")):
    mutated = page.replace(xii, xii_flat.replace(old, new), 1)
    failed = {d for d, ok, _ in xii_wording(mutated) if not ok}
    check(f"2. negative: {label} fails", old in xii_flat and bool(failed), sorted(failed))
check("2. the earlier sections and links are still on the page",
      'id="volume-xi-sha256">7254c94331636a54c58705b8eb9a85f93b8337df9bdb7270c297e59b2825e71d<' in page
      and 'id="volume-ix-sha256">8c852a45bfae82ae75b770c4b1ecd507a62aecfa95a95a61de4fcb3983da4021<' in page
      and 'href="volumes-xi-decision.html"' in page and 'href="volumes-ix-decision.html"' in page
      and 'href="volumes-viii-decision.html"' in page and 'href="volumes-ledger.html"' in page
      and 'href="volumes-questions.html"' in page and 'href="volumes-decision.html"' in page)

# 3. The decision instant: exactly the maintainer's, and the shape is enforced independently of the value.
dt = re.search(r'id="decision-xii-datetime">([^<]*)<', decision)
inst = dt.group(1) if dt else ""
check("3. the decision instant is filled in: no blank, no placeholder, a date, a 24-hour clock time and a zone with its UTC offset",
      inst.strip() != "" and not any(x in inst for x in ("[", "]", "_", "to be filled", "TBD", "XX", "??"))
      and re.fullmatch(r"[A-Z][a-z]{2} \d{1,2}, \d{4}, (?:[01]?\d|2[0-3]):[0-5]\d [A-Z]{3,4} \([+-]\d{2}:\d{2}\)", inst) is not None,
      inst)
check(f"3. the decision instant is the maintainer's: {INSTANT}", inst == INSTANT, inst)
check("3. the instant appears once in the decision", decision.count(INSTANT) == 1)
DECISION_NEEDLES = (
        ("a draft the maintainer confirms by merging, not backdated",
         "Draft, confirmed by merging. This record was prepared for the project maintainer. The maintainer confirms it "
         "by merging the pull request that adds it to main; before that merge it is not a decision. The decision instant "
         "below is the maintainer's; it is not backdated."),
        ("readable through the public pull request before the site merge",
         "This file was already readable through the public pull request that adds it, before the site merge."),
        ("not its first public exposure", "it is not the file's first public exposure."),
        ("the decision-maker, by role", "Decision-maker: the project maintainer."),
        ("the exact file name and hash", f"(quantum_pcp_continuation_XII.pdf, SHA-256 {SHA})"),
        ("its page count and size", "(10 pages, 326,069 bytes)"),
        ("an unreviewed archival snapshot, as an exception", "as an unreviewed archival snapshot, as an exception"),
        ("the overlap result in the decision itself",
         "knowing that the internal overlap review found related material for two of the four steps open at main 78070bf "
         "(S096 and S097), and no near-proof and no partial overlap."),
        ("these exact bytes only, no precedent",
         "The exception is restricted to these exact bytes and sets no precedent for any later file, including a revised version of this one."),
        ("the Author field is empty", "The PDF's Author field is empty."),
        ("the credentials, not validated", "embedded Content Credentials name ChatGPT and gpt-6-2-thinking, with a certificate naming "
                                           "OpenAI OpCo, LLC; those credentials have not been cryptographically validated."),
        ("the provenance wording", "Maintainer provenance is declared, not independently authenticated."),
        ("not an OpenAI publication, not specialist-reviewed",
         "It is not an OpenAI publication or endorsement, and has not been reviewed by a specialist."),
        ("the note's own words", f"Its own words (page 1): {UNRESOLVED} and {OWN}"),
        ("a single-session note and nothing more", "This decision describes it as a single-session note and as nothing more."),
        ("its declared relationship to Volume XI", f"Its declared relationship to Volume XI. {RELATION}"),
        ("its claims about others' work are its own",
         "What the note says about published constructions and results by named researchers is the document's own "
         "reading; those claims have not been reviewed here, and this decision does not adopt them."),
        ("the page numbering", "Page numbers are the PDF's, which equal its printed ones."),
        ("no complete proof located", "No passage was located that states and proves any open step in full as formalised."),
        ("no near-proof", "Near-proof. None located."),
        ("no partial overlap", "Partial overlap. None located."),
        ("the related material with the page", "Related material. S096 and S097 (page 6, §4.2)"),
        ("why only related",
         "so the normalized penalty is at least 1/(T−1) on the illegal subspace only, and the checks vanish on the legal "
         "strings. That is not a bound for every assignment violating an arbitrary Boolean list. The step from basis "
         "strings to all states is asserted, not developed as a general argument, and the page's worked proof is mainly "
         "a clock-gradient estimate for a different, partly non-diagonal Hamiltonian. It is not a general proof for a "
         "list of Boolean constraints"),
        ("the remaining open steps", "No direct proof located for S076 and S077."),
        ("the audit's limits", "It makes no universal claim that no informal argument in the note could help an open step."),
        ("every rule unchanged",
         "All verification, admission, definition sign-off, lane, cap (the five-note and fifteen-map-entry caps), count "
         "and provenance rules are unchanged"),
        ("no count, credit, slot or status", "Publication creates no map entry, idea note, lane slot, builder eligibility, "
                                             "reviewed status, founding step, proof count or credit."),
        ("outside counts, credit and every ledger", "outside every proof count and every credit total, and is not added to any volumes ledger"),
        ("formal proof credit follows the verified Lean proof",
         "Formal proof credit for every step, including S096 and S097, follows the verified Lean proof: it goes to the "
         "contributor whose Lean proof passes the ordinary verification route"),
        ("no proof badge, no attribution from a title", "The note receives no proof badge, and attribution is never changed because of a paper's title."),
        ("no independence inferred", "The independence of this note from any earlier work has not been established, and none is inferred."))


def decision_wording(text):
    """Every wording check on the decision text (tags removed), as (description, ok, detail)."""
    T = plain(text)
    rest = outside_quotes(T)
    out = [(f"3. the decision says: {desc}", norm(needle) in T, needle) for desc, needle in DECISION_NEEDLES]
    lst = T[T.index("Near-proof."):T.index("Limits of the audit")] if "Near-proof." in T and "Limits of the audit" in T else ""
    out.append(("3. every open step is graded exactly once in the overlap list",
                lst != "" and all(len(re.findall(rf"\b{s}\b", lst)) == 1 for s in OPEN_STEPS), ""))
    out.append(("3. the decision never names the Volume XI hash", XI_SHA not in text, ""))
    out.append(("3. outside the note's quoted words, the decision mentions no agents and no Codex",
                not AGENTS.search(rest), AGENTS.search(rest) and AGENTS.search(rest).group(0)))
    out.append(("3. the decision claims no near-proof or complete proof and never says multi-agent",
                not WRONG.search(rest), WRONG.search(rest) and WRONG.search(rest).group(0)))
    return out


for desc, okay, detail in decision_wording(decision):
    check(desc, okay, detail)
for label, old, new in (
        ("a near-proof claimed", "<li><b>Near-proof.</b> None located.</li>", "<li><b>Near-proof.</b> S097, page 6.</li>"),
        ("an Author named", "The PDF's Author field is empty.", "The PDF's Author field says ‘Agents operated from Codex’."),
        ("the software agent swapped", "ChatGPT and gpt-6-2-thinking", "ChatGPT and gpt-6-pro"),
        ("the decision's own overlap sentence changed", "found related material for two of the four steps",
         "found partial overlap with two of the four steps"),
        ("a partial overlap claimed in the list", "<li><b>Partial overlap.</b> None located.</li>",
         "<li><b>Partial overlap.</b> S096 and S097, page 6.</li>"),
        ("the relationship item removed", re.search(r'<li id="decision-xii-relation">.*?</li>', decision, re.S).group(0)
         if re.search(r'<li id="decision-xii-relation">.*?</li>', decision, re.S) else '<li id="decision-xii-relation">', ""),
        ("the note said to have authenticated the XI file", "was not inspected. That is",
         "was not inspected. The note authenticated the archived Volume XI file. That is")):
    failed = {d for d, ok, _ in decision_wording(decision.replace(old, new, 1)) if not ok}
    check(f"3. negative: {label} fails", old in decision and bool(failed), sorted(failed))
check("3. the decision shows the hash and links the file and the page",
      f'id="decision-xii-sha256">{SHA}<' in decision and f'href="volumes/{NAME}"' in decision
      and 'href="volumes.html#volume-xii"' in decision)
check("3. the decision uses the volumes page's navigation entry and links no step",
      'chrome("volumes.html")' in decision and "step.html" not in decision)

# 4. Nothing that builds the feed, no step or admission record, no statement file and no ledger or data
#    file names this file or its hash; the ledgers, older decisions, older volume files and question files are unchanged.
watched = [ROOT / "steps.json", ROOT / "step-issues.json", *sorted((ROOT / "scripts").glob("*")),
           *sorted((ROOT / "admissions").glob("*")), ROOT / "QPCP" / "Statements.lean",
           *sorted((ROOT / "docs" / "volumes").glob("*.csv")), *sorted((ROOT / "docs" / "volumes").glob("*.json")),
           ROOT / "docs" / "volumes-ledger.html", ROOT / "docs" / "volumes-questions.html", *sorted((ROOT / "research").rglob("*")),
           *[ROOT / "docs" / f for f in ("volumes-decision.html", "volumes-viii-decision.html", "volumes-viii-ledger-decision.html",
                                         "volumes-ix-decision.html", "volumes-xi-decision.html")]]
watched = sorted({p for p in watched if p.is_file()})


def names_xii(p):
    text = p.read_bytes().decode("utf-8", errors="replace")
    return NAME in text or SHA in text


hits = [str(p.relative_to(ROOT)) for p in watched if names_xii(p)]
check("4. no feed builder, step or admission record, statement file, ledger, data file or older decision names the Volume XII file or hash",
      not hits and (ROOT / "scripts" / "build_status.py") in watched and (ROOT / "docs" / "volumes" / "ledger.json") in watched
      and (ROOT / "QPCP" / "Statements.lean") in watched, hits)
changed = {f: hashlib.sha256((ROOT / f).read_bytes()).hexdigest() for f in UNCHANGED
           if hashlib.sha256((ROOT / f).read_bytes()).hexdigest() != UNCHANGED[f]}
check("4. the ledger files, ledger page and generator, the older decisions, the Volume IX and XI files and the questions files are unchanged",
      not changed, changed)
check("4. the PDF is not under QPCP/ or research/", not REL.startswith(("QPCP/", "research/")))

owner = re.search(r'owner:\s*"([^"]+)"', (ROOT / "docs" / "assets" / "site.js").read_text()).group(1)
stem = re.match(r"[A-Za-z]+", owner).group(0)
for name, text in (("volumes.html", page), ("volumes-xii-decision.html", decision)):
    visible = re.sub(r"<[^>]+>", " ", text)
    check(f"5. {name}: no maintainer account or name, no email address, no local home path",
          owner.lower() not in text.lower() and stem.lower() not in text.lower()
          and not re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", visible) and "/Users/" not in text and "/home/" not in text
          and "/private/" not in text)
print(f"{'FAILED' if fails else 'passed'}: {fails} failure(s)")
sys.exit(1 if fails else 0)
