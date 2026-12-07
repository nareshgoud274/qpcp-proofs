#!/usr/bin/env python3
"""Volume XIII on the Research volumes page (docs/volumes.html) and its own maintainer decision
(docs/volumes-xiii-decision.html).

  1. The PDF is published byte for byte: its SHA-256 and size are the reviewed values, Git stores exactly
     those bytes (the index blob hashes to that SHA-256), and .gitattributes marks it binary.
  2. The page's Volume XIII block, after the Volume XII block: the link, the hash, the provenance wording
     (Author field "Agents operated from Codex"; Content Credentials naming ChatGPT and gpt-6-pro, not
     cryptographically validated; not an OpenAI publication or endorsement; not reviewed by a specialist),
     the certificate naming OpenAI OpCo, LLC, the volume's own cover status line verbatim (its "internally
     reviewed" marked as its own words), the cover's source-archive sentence quoted and the statement that the
     archive, agent reviews and execution record are not published here (the PDF is all that is available),
     its declared relationship to Volumes XI and XII (its own account; no recertification, no independence
     established), its claims about named researchers' published work unreviewed and its own, outside every
     count and credit, in no volumes ledger, the overlap result at main e8c60bd, where only S097 was open (a
     near-proof by routine adaptation and assembly of S097, PDF pages 78 and 223 with 187 and 189 supporting,
     printed 66, 211, 175 and 177; the Boolean-list statement not printed, the key inequality asserted rather
     than proved, not a checked proof; no partial overlap; restatements of proved steps not graded as exposure;
     the grades fixed at that snapshot and no credit changed), and a link to the decision. The wording is read
     from the Volume XIII section only: from its heading to the next peer section (<h2>) or the end of the main
     content. Negative cases, on copies of the page text, append a later section repeating the Volume XIII body
     and remove one caveat from the Volume XIII section: each must fail. Dropping the near-proof or its caveats,
     claiming a partial overlap, a complete proof or a refutation, saying the archive is published, or swapping
     the software agent, must fail too. The earlier sections and links are still there.
  3. The decision: a draft the maintainer confirms by merging, not backdated; the instant exactly
     "Dec 5, 2026, 14:00 SGT (+08:00)" (no blank, no placeholder, a date, a clock time and a zone with its
     offset); the decision-maker by role; the exact file name, size, page count and hash; readable through
     the public pull request before the site merge (not its first public exposure); the exception sentence
     acknowledging the near-proof of S097 with its pages; the overlap result with pages and the step open at
     main e8c60bd graded exactly once (near-proof S097, explained, not printed for Boolean lists, the key
     inequality asserted, not a checked proof; no partial overlap; restatements not graded); the grades kept at
     that snapshot; no contributor's credit changed; the audit's limits; only the PDF published; these exact
     bytes only, no precedent; every rule unchanged; formal proof credit follows the verified Lean proof; no
     independence inferred; not in any ledger.
  4. Outside every count and credit: no feed builder, step record, admission record, Statements.lean,
     ledger file or other data file names the Volume XIII file or its hash; the ledger files, the ledger page,
     the older decision pages, the Volume IX, XI and XII files and the questions files are byte for byte what
     they were before this file was added.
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
NAME = "quantum_pcp_continuation_XIII.pdf"
REL = f"docs/volumes/{NAME}"
SHA = "34689867ed2e275eda6edd340eca1841f3dde1ff3dd4b34e75afdd7a03ad67c1"
SIZE = 1_900_694
INSTANT = "Dec 5, 2026, 14:00 SGT (+08:00)"
OPEN_STEPS = ("S097",)
# Files this publication must leave byte for byte as they were before it was added.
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
    "docs/volumes-xii-decision.html": "1e90bf70834f8f8085150e601787d6dffa8613518da1fa1694d0ca01916b9b0f",
    "docs/volumes/quantum_pcp_continuation_IX_codex_agents.pdf": "8c852a45bfae82ae75b770c4b1ecd507a62aecfa95a95a61de4fcb3983da4021",
    "docs/volumes/quantum_pcp_continuation_XI_codex_agents.pdf": "7254c94331636a54c58705b8eb9a85f93b8337df9bdb7270c297e59b2825e71d",
    "docs/volumes/quantum_pcp_continuation_XII.pdf": "d965da71ade741700ac84ebec97ae6fba9647ccf784c218e59659dbf9c2c61cb",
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


DECISION_PATH = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "docs" / "volumes-xiii-decision.html"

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
STATUS = ("“This manuscript does not establish a proof or disproof of the quantum PCP conjecture. It gives explicit "
          "theorems, constructions, counterexamples, and conditional interfaces developed and internally reviewed "
          "during the continuation.”")
ARCHIVE = ("“Independent agent reviews, exact source hashes, numerical conventions, and the execution record "
           "accompany the source archive.”")

check("2. the Volume XIII block comes after the Volume XII block, which comes after the Volume XI block",
      '<h2 id="volume-xiii"' in page and '<h2 id="volume-xii"' in page and '<h2 id="volume-xi"' in page
      and page.index('<h2 id="volume-xi"') < page.index('<h2 id="volume-xii"') < page.index('<h2 id="volume-xiii"'))


def section(text, anchor):
    """The section headed <h2 id="anchor">, ending before the next peer section (the next <h2) or, for the
    last section, before </main>. None if the heading or the end of the main content is missing. The closing
    quote in the anchor keeps "volume-xi" from matching "volume-xiii"."""
    start = text.find(f'<h2 id="{anchor}"')
    if start < 0:
        return None
    ends = [i for i in (text.find("<h2", start + 1), text.find("</main>", start + 1)) if i >= 0]
    return text[start:min(ends)] if ends else None


PROVENANCE = ("Internally generated research manuscript. The PDF's Author field says ‘Agents operated from Codex’. "
              "Its embedded Content Credentials name ChatGPT and gpt-6-pro; those credentials have not been "
              "cryptographically validated in this review. Maintainer provenance is declared, not independently "
              "authenticated. This is not an OpenAI publication or endorsement, and has not been reviewed by a specialist.")
OVERLAP = ("An internal overlap review (not a specialist review), against the one step open at main e8c60bd (S097), "
           "found a near-proof by routine adaptation and assembly of S097 (PDF pages 78 and 223, printed 66 and 211, "
           "with PDF pages 187 and 189, printed 175 and 177, supporting:")
CAVEAT = ("The volume does not print the statement for a list of Boolean constraints, it asserts the key inequality "
          "rather than proving it, and the near-proof is not a checked proof.")
NOT_PUBLISHED = ("That source archive, those agent reviews and that execution record are not published here. The PDF is "
                 "all that is available.")
NEEDLES = (
        ("the certificate names OpenAI OpCo, LLC, as the bytes say, not validated",
         "The certificate in those Content Credentials names OpenAI OpCo, LLC; that, too, is what the bytes say, not a validated signature"),
        ("the volume's own cover status line, verbatim", f"The volume's own status line (cover page): {STATUS}"),
        ("'internally reviewed' is the document's own word", "The words “internally reviewed” are the document's own."),
        ("the cover's source-archive sentence, verbatim", f"The cover also says: {ARCHIVE}"),
        ("the archive, agent reviews and execution record are not published; only the PDF", NOT_PUBLISHED),
        ("its declared relationship to XI and XII, its own account",
         "The volume says (PDF page 19, printed 7) that the supplied XI and XII manuscripts and source archives were "
         "recovered by exact file identity. That is the volume's own account; it does not recertify their proofs or "
         "establish independent authorship or review."),
        ("its claims about named researchers' published work are unreviewed and its own",
         "What the volume says about published constructions and results by named researchers is the document's own "
         "reading. Those claims have not been reviewed here, and this site does not adopt them."),
        ("not machine-checked, not reviewed by a specialist", "The volume's own proofs are not checked in Lean, and it is not reviewed by a specialist."),
        ("outside every count and credit",
         "It stays outside every proof count and every credit total on this site. It admits, proves and credits nothing"),
        ("in no volumes ledger", "Not in any volumes ledger. This file is not indexed in the volumes ledger, in the Volume VIII "
                                 "ledger or in any other ledger, and no step is derived from it."),
        ("the overlap result: a near-proof of S097 with pages, at main e8c60bd", OVERLAP),
        ("the Boolean-list statement not printed, the key inequality asserted, not a checked proof", CAVEAT),
        ("no partial overlap", "It found no partial overlap."),
        ("restatements of proved steps not graded as exposure",
         "Passages that restate steps already proved at that main were noted but not graded as exposure."),
        ("the grades stay at e8c60bd and change no credit",
         "These grades are at main e8c60bd; a later proof of the step does not change them, and they change no "
         "contributor's credit."),
        ("which page numbers are used", "Page numbers are the PDF's; from PDF page 13 on, the printed page number is the PDF page minus 12."),
        ("credit stays with the verified Lean proof", "still credited to whoever submits a verified Lean proof"),
        ("exact bytes only, no precedent", "which applies to these exact bytes only and sets no precedent"),
        ("this section is what applies to Volume XIII", "what this section says is what applies to Volume XIII"))
# Nothing claims a partial overlap of a step, a complete proof, a near-proof of a step other than S097, a
# refutation, or that the archive is published.
WRONG = re.compile(r"near-proofs? (?:of|by)[^.]*S0(?!97)\d\d|nearly proves|partial overlap (?:with|of) S|partially overlaps"
                   r"|complete proof of|proves S\d|refut|archive (?:is|was|are) (?:published|available)", re.I)


def xiii_wording(text):
    """Every wording check on the Volume XIII section, as (description, ok, detail). Only that section is read,
    so text in a later section cannot satisfy them."""
    xiii = section(text, "volume-xiii")
    if xiii is None:
        return [("2. the Volume XIII section exists and ends before the next section or </main>", False, "missing")]
    X = plain(xiii)
    m = re.search(r'id="volume-xiii-provenance">(.*?)</p>', xiii, re.S)
    out = [("2. the section is one section: it holds one <h2>", xiii.count("<h2") == 1, xiii.count("<h2")),
           ("2. the block links the PDF and shows its hash",
            f'href="volumes/{NAME}"' in xiii and f'id="volume-xiii-sha256">{SHA}<' in xiii, ""),
           ("2. the provenance paragraph", m is not None and norm(m.group(1)) == PROVENANCE, m and norm(m.group(1)))]
    out += [(f"2. the page says: {desc}", norm(needle) in X, needle) for desc, needle in NEEDLES]
    m = re.search(r"found an? near-proofs? by routine adaptation and assembly of (.*?) \(PDF", X)
    out += [("2. exactly one near-proof is named: S097",
             m is not None and set(re.findall(r"S\d{3}", m.group(1))) == {"S097"}, m and m.group(1)[:120])]
    out += [("2. the section claims no partial overlap, complete proof, other near-proof, refutation or published archive",
             not WRONG.search(X), WRONG.search(X) and WRONG.search(X).group(0)),
            ("2. the page links the Volume XIII decision", 'href="volumes-xiii-decision.html"' in xiii, "")]
    return out


for desc, okay, detail in xiii_wording(page):
    check(desc, okay, detail)
xiii = section(page, "volume-xiii") or ""

# Negative cases, on copies of the page text (nothing on disk changes). A later section is appended that repeats
# the whole Volume XIII body; then one caveat is removed from the Volume XIII section only. Bounded to its own
# section, the Volume XIII check for it must fail, and no check fails but those whose wording was in the removed text.
later_section = '<h2 id="volume-later">A later file</h2>\n' + xiii[xiii.index("</h2>") + 5:] if xiii else ""
with_later = page.replace("</main>", later_section + "</main>", 1)
NEEDLE_OF = {f"2. the page says: {d}": n for d, n in NEEDLES}
check("2. negative control: with a later section appended, the Volume XIII checks still pass",
      all(ok for _, ok, _ in xiii_wording(with_later)) and section(with_later, "volume-xiii") == xiii)
for label, pattern, target in (
        ("the 'Outside every count and credit' item", r"<li><b>Outside every count and credit\.</b>.*?</li>",
         "2. the page says: outside every count and credit"),
        ("the 'Written arguments, not machine-checked' item", r"<li><b>Written arguments, not machine-checked\.</b>.*?</li>",
         "2. the page says: not machine-checked, not reviewed by a specialist"),
        ("the certificate (not a validated signature) paragraph",
         r'<p class="small sans">The certificate in those Content Credentials.*?</p>',
         "2. the page says: the certificate names OpenAI OpCo, LLC, as the bytes say, not validated"),
        ("the status paragraph", r'<p id="volume-xiii-status">.*?</p>',
         "2. the page says: the volume's own cover status line, verbatim"),
        ("the archive paragraph", r'<p id="volume-xiii-archive">.*?</p>',
         "2. the page says: the archive, agent reviews and execution record are not published; only the PDF"),
        ("the relationship paragraph", r'<p id="volume-xiii-relation">.*?</p>',
         "2. the page says: its declared relationship to XI and XII, its own account"),
        ("the 'claims about others' work are its own' item", r'<li id="volume-xiii-claims">.*?</li>',
         "2. the page says: its claims about named researchers' published work are unreviewed and its own"),
        ("the 'Not in any volumes ledger' item", r'<li id="volume-xiii-ledger">.*?</li>', "2. the page says: in no volumes ledger"),
        ("the overlap item", r'<li id="volume-xiii-overlap">.*?</li>',
         "2. the page says: the overlap result: a near-proof of S097 with pages, at main e8c60bd")):
    removed = re.findall(pattern, xiii, flags=re.S)
    changed, n = re.subn(pattern, "", xiii, flags=re.S)
    mutated = with_later.replace(xiii, changed, 1)
    failed = {d for d, ok, _ in xiii_wording(mutated) if not ok}
    in_removed = {d for d, nd in NEEDLE_OF.items() if removed and norm(nd) in plain(removed[0])}
    if removed and "found a near-proof" in plain(removed[0]):
        in_removed.add("2. exactly one near-proof is named: S097")
    check(f"2. negative: {label} removed from the Volume XIII section only (one match; the later section still carries "
          "that wording, which a slice to the end of the page would have accepted) fails that check",
          n == 1 and norm(NEEDLE_OF[target]) in plain(section(mutated, "volume-later") or "")
          and norm(NEEDLE_OF[target]) in plain(mutated[mutated.index('id="volume-xiii"'):])
          and target in failed and failed <= in_removed, (n, sorted(failed)))
xiii_flat = re.sub(r"\s+", " ", xiii)
for label, old, new in (
        ("the near-proof dropped", "found a near-proof by routine adaptation and assembly of S097",
         "found no near-proof of S097"),
        ("a partial overlap claimed", "It found no partial overlap.", "It found partial overlap with S097."),
        ("a complete proof claimed", "found a near-proof by routine adaptation and assembly of S097",
         "found a complete proof of S097"),
        ("the not-printed, asserted, not-checked caveat dropped", CAVEAT, ""),
        ("only the asserted-inequality caveat dropped", "it asserts the key inequality rather than proving it, and ", ""),
        ("the archive said to be published", NOT_PUBLISHED, "The source archive is published with it."),
        ("the restatement sentence dropped",
         "Passages that restate steps already proved at that main were noted but not graded as exposure.", ""),
        ("the credit sentence dropped", "and they change no contributor's credit.", "."),
        ("a refutation claimed", "The volume's own status line (cover page):", "The volume refutes a published theorem; its status line (cover page):"),
        ("the snapshot changed", "against the one step open at main e8c60bd", "against the one step open at main 78070bf"),
        ("the software agent swapped", "name ChatGPT and gpt-6-pro;", "name ChatGPT and gpt-6-2-thinking;"),
        ("the Author field emptied", "Author field says ‘Agents operated from Codex’.", "Author field is empty.")):
    mutated = page.replace(xiii, xiii_flat.replace(old, new), 1)
    failed = {d for d, ok, _ in xiii_wording(mutated) if not ok}
    check(f"2. negative: {label} fails", old in xiii_flat and bool(failed), sorted(failed))
check("2. the earlier sections and links are still on the page",
      'id="volume-xii-sha256">d965da71ade741700ac84ebec97ae6fba9647ccf784c218e59659dbf9c2c61cb<' in page
      and 'id="volume-xi-sha256">7254c94331636a54c58705b8eb9a85f93b8337df9bdb7270c297e59b2825e71d<' in page
      and 'id="volume-ix-sha256">8c852a45bfae82ae75b770c4b1ecd507a62aecfa95a95a61de4fcb3983da4021<' in page
      and 'href="volumes-xii-decision.html"' in page and 'href="volumes-xi-decision.html"' in page
      and 'href="volumes-ix-decision.html"' in page and 'href="volumes-viii-decision.html"' in page
      and 'href="volumes-ledger.html"' in page and 'href="volumes-questions.html"' in page
      and 'href="volumes-decision.html"' in page)

# 3. The decision instant: exactly the maintainer's, and the shape is enforced independently of the value.
dt = re.search(r'id="decision-xiii-datetime">([^<]*)<', decision)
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
        ("the exact file name and hash", f"(quantum_pcp_continuation_XIII.pdf, SHA-256 {SHA})"),
        ("its page count and size", "(270 pages, 1,900,694 bytes)"),
        ("an unreviewed archival snapshot, as an exception", "as an unreviewed archival snapshot, as an exception"),
        ("the exception sentence acknowledges the near-proof and its pages",
         "as an exception, knowing that the internal overlap review found a near-proof by routine adaptation and assembly "
         "of the one step open at main e8c60bd (S097; PDF pages 78 and 223, printed 66 and 211, with PDF pages 187 and "
         "189, printed 175 and 177, supporting) and no partial overlap."),
        ("these exact bytes only, no precedent",
         "The exception is restricted to these exact bytes and sets no precedent for any later file, including a revised version of this one."),
        ("the Author field", "The PDF's Author field says ‘Agents operated from Codex’."),
        ("the credentials, not validated", "embedded Content Credentials name ChatGPT and gpt-6-pro, with a certificate naming "
                                           "OpenAI OpCo, LLC; those credentials have not been cryptographically validated."),
        ("the provenance wording", "Maintainer provenance is declared, not independently authenticated."),
        ("not an OpenAI publication, not specialist-reviewed",
         "It is not an OpenAI publication or endorsement, and has not been reviewed by a specialist."),
        ("the volume's own status line", STATUS),
        ("only the PDF is published", f"The cover says: {ARCHIVE} That source archive, those agent reviews and that "
                                      "execution record are not published here; the PDF is all that is available."),
        ("its declared relationship to XI and XII", "That is the volume's own account; it does not recertify their proofs "
                                                    "or establish independent authorship or review."),
        ("its claims about others' work are its own",
         "What the volume says about published constructions and results by named researchers is the document's own "
         "reading; those claims have not been reviewed here, and this decision does not adopt them."),
        ("the page numbering", "from PDF page 13 on the printed page number is the PDF page minus 12."),
        ("no complete proof located", "No passage was located that states and proves the open step in full as formalised."),
        ("the near-proof of S097 with pages",
         "Near-proof. S097, a near-proof by routine adaptation and assembly (PDF pages 78 and 223, printed 66 and 211, "
         "with PDF pages 187 and 189, printed 175 and 177, supporting)."),
        ("the near-proof passages explained",
         "Page 78 states, for commuting projectors in general, that the projector onto the span of their ranges is at "
         "most their sum"),
        ("the Boolean-list statement not printed and the key inequality asserted",
         "The volume does not print the statement for a list of Boolean constraints, and it asserts the key inequality "
         "rather than proving it"),
        ("the near-proof is not a checked proof", "The near-proof is not a checked proof."),
        ("no partial overlap", "Partial overlap. None located."),
        ("restatements not graded", "Passages that restate or use steps already proved at main e8c60bd were noted but not "
                                    "graded as exposure."),
        ("the grades kept at the snapshot",
         "The grades are those at main e8c60bd; if the step is proved later, it keeps its exposure at that snapshot."),
        ("no contributor's credit changed", "The near-proof finding for S097 changes no contributor's credit."),
        ("the audit's limits", "It makes no universal claim that no other informal argument in the volume could help the open step."),
        ("every rule unchanged",
         "All verification, admission, definition sign-off, lane, cap (the five-note and fifteen-map-entry caps), count "
         "and provenance rules are unchanged"),
        ("no count, credit, slot or status", "Publication creates no map entry, idea note, lane slot, builder eligibility, "
                                             "reviewed status, founding step, proof count or credit."),
        ("outside counts, credit and every ledger", "outside every proof count and every credit total, and is not added to any volumes ledger"),
        ("formal proof credit follows the verified Lean proof",
         "Formal proof credit for every step, including S097, follows the verified Lean proof: it goes to the contributor "
         "whose Lean proof passes the ordinary verification route"),
        ("no proof badge, no attribution from a title", "The volume receives no proof badge, and attribution is never changed because of a paper's title."),
        ("no independence inferred", "The independence of this volume from any earlier work has not been established, and none is inferred."))


def decision_wording(text):
    """Every wording check on the decision text (tags removed), as (description, ok, detail)."""
    T = plain(text)
    out = [(f"3. the decision says: {desc}", norm(needle) in T, needle) for desc, needle in DECISION_NEEDLES]
    lst = T[T.index("Near-proof."):T.index("Partial overlap.")] if "Near-proof." in T and "Partial overlap." in T else ""
    out.append(("3. the open step is graded exactly once in the overlap list: the near-proof item names S097 and no other step",
                lst != "" and set(re.findall(r"S\d{3}", lst)) == {"S097"} and len(re.findall(r"\bS097\b", lst)) == 1,
                lst[:160]))
    out.append(("3. the decision claims no partial overlap, complete proof, other near-proof, refutation or published archive",
                not WRONG.search(T), WRONG.search(T) and WRONG.search(T).group(0)))
    return out


for desc, okay, detail in decision_wording(decision):
    check(desc, okay, detail)
for label, old, new in (
        ("the near-proof dropped from the list", re.search(r"<li><b>Near-proof\.</b>.*?</li>", decision, re.S).group(0)
         if re.search(r"<li><b>Near-proof\.</b>.*?</li>", decision, re.S) else "<li><b>Near-proof.</b>",
         "<li><b>Near-proof.</b> None located.</li>"),
        ("a partial overlap claimed", "<li><b>Partial overlap.</b> None located.</li>",
         "<li><b>Partial overlap.</b> S097 (page 82).</li>"),
        ("the exception sentence without the near-proof", "found a near-proof by routine adaptation and assembly of the",
         "found no near-proof of the"),
        ("the exception sentence without the locators",
         "(S097; PDF pages 78 and 223, printed 66 and 211, with PDF pages 187 and 189,\n      printed 175 and 177, supporting)",
         "(S097)"),
        ("the not-checked caveat dropped", "The near-proof is not a checked proof.", ""),
        ("the asserted-inequality caveat dropped", ", and it asserts the key inequality rather than proving it", ""),
        ("the archive said to be published", "are not published here; the PDF is all that is\n      available.",
         "are published with it."),
        ("the credit sentence dropped", "The near-proof finding for S097 changes no contributor's credit.", ""),
        ("the prior public exposure dropped",
         "This file was already readable through the public pull request that adds it,", "This file")):
    failed = {d for d, ok, _ in decision_wording(decision.replace(old, new, 1)) if not ok}
    check(f"3. negative: {label} fails", old in decision and bool(failed), sorted(failed))
check("3. the decision shows the hash and links the file and the page",
      f'id="decision-xiii-sha256">{SHA}<' in decision and f'href="volumes/{NAME}"' in decision
      and 'href="volumes.html#volume-xiii"' in decision)
check("3. the decision uses the volumes page's navigation entry and links no step",
      'chrome("volumes.html")' in decision and "step.html" not in decision)

# 4. Nothing that builds the feed, no step or admission record, no statement file and no ledger or data
#    file names this file or its hash; the ledgers, older decisions, older volume files and question files are unchanged.
watched = [ROOT / "steps.json", ROOT / "step-issues.json", *sorted((ROOT / "scripts").glob("*")),
           *sorted((ROOT / "admissions").glob("*")), ROOT / "QPCP" / "Statements.lean",
           *sorted((ROOT / "docs" / "volumes").glob("*.csv")), *sorted((ROOT / "docs" / "volumes").glob("*.json")),
           ROOT / "docs" / "volumes-ledger.html", ROOT / "docs" / "volumes-questions.html", *sorted((ROOT / "research").rglob("*")),
           *[ROOT / "docs" / f for f in ("volumes-decision.html", "volumes-viii-decision.html", "volumes-viii-ledger-decision.html",
                                         "volumes-ix-decision.html", "volumes-xi-decision.html", "volumes-xii-decision.html")]]
watched = sorted({p for p in watched if p.is_file()})


def names_xiii(p):
    text = p.read_bytes().decode("utf-8", errors="replace")
    return NAME in text or SHA in text


hits = [str(p.relative_to(ROOT)) for p in watched if names_xiii(p)]
check("4. no feed builder, step or admission record, statement file, ledger, data file or older decision names the Volume XIII file or hash",
      not hits and (ROOT / "scripts" / "build_status.py") in watched and (ROOT / "docs" / "volumes" / "ledger.json") in watched
      and (ROOT / "QPCP" / "Statements.lean") in watched, hits)
changed = {f: hashlib.sha256((ROOT / f).read_bytes()).hexdigest() for f in UNCHANGED
           if hashlib.sha256((ROOT / f).read_bytes()).hexdigest() != UNCHANGED[f]}
check("4. the ledger files, ledger page and generator, the older decisions, the Volume IX, XI and XII files and the questions files are unchanged",
      not changed, changed)
check("4. the PDF is not under QPCP/ or research/", not REL.startswith(("QPCP/", "research/")))

owner = re.search(r'owner:\s*"([^"]+)"', (ROOT / "docs" / "assets" / "site.js").read_text()).group(1)
stem = re.match(r"[A-Za-z]+", owner).group(0)
for name, text in (("volumes.html", page), ("volumes-xiii-decision.html", decision)):
    visible = re.sub(r"<[^>]+>", " ", text)
    check(f"5. {name}: no maintainer account or name, no email address, no local home path",
          owner.lower() not in text.lower() and stem.lower() not in text.lower()
          and not re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", visible) and "/Users/" not in text and "/home/" not in text
          and "/private/" not in text)
print(f"{'FAILED' if fails else 'passed'}: {fails} failure(s)")
sys.exit(1 if fails else 0)
