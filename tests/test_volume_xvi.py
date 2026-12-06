#!/usr/bin/env python3
"""Volume XVI on the Research volumes page (docs/volumes.html) and its own maintainer decision
(docs/volumes-xvi-decision.html).

  1. The PDF is published byte for byte: its SHA-256 and size are the reviewed values, Git stores exactly
     those bytes (the index blob hashes to that SHA-256), and .gitattributes marks it binary.
  2. The page's Volume XVI section, after the Volume XV section: the link, the hash, the provenance wording
     (Author field "Agents operated from Codex"; Content Credentials naming ChatGPT and gpt-6-chat-pro, not
     cryptographically validated; not an OpenAI publication or endorsement; not reviewed by a specialist), the
     certificate naming OpenAI OpCo, LLC, a completed report with its own cover status line verbatim, its statement
     about nineteen specialist agents and a coordinating agent quoted as its own unverified account (software
     agents, not a specialist review), its description of Volume XV as "the recovered baseline" with the page, the
     cover's progress score quoted only with the manuscript's own qualification and said to be its informal
     self-assessment (not a measure adopted by this site and not a progress figure for the project), its claims
     about named researchers' work unreviewed and its own, outside every count and credit, in no volumes ledger,
     and the overlap result at main 96aff44 (S113-S116 open: a near-proof by routine adaptation and assembly of
     S113 with its pages, not printed for general involutions, the pair bound asserted, not a checked proof; no
     partial overlap; related material for S114; no direct proof located for S115 or S116; restatements not graded;
     grades fixed at that snapshot, no credit changed). The wording is read from the Volume XVI section only.
     Negative cases as for Volume XV.
  3. The decision: a draft the maintainer confirms by merging, not backdated; the instant exactly
     "Dec 6, 2026, 8:30 AM SGT (+08:00)" (a date, a 12-hour clock time with AM or PM, and a zone with its offset; a
     blank, a placeholder, a date alone or a time without zone is refused); the decision-maker by role; the exact
     file name, size, page count and hash; readable through the public pull request before the site merge; the
     exception sentence naming the near-proof of S113 with its pages; each open step graded once; the audit's
     limits; these exact bytes only, no precedent; every rule unchanged; formal proof credit follows the verified
     Lean proof; not in any ledger. The decision page carries no progress score.
  4. Outside every count and credit: no feed builder, step or admission record, Statements.lean, ledger or other
     data file names the file or its hash; the ledger files, the older decisions and the older volume files
     (including Volume XV and its decision) are byte for byte what they were before this file was added.
  5. Neither page names the maintainer's account or a personal name, an email address or a local home path.

Run with an argument PATH to check another copy of the decision page instead (used to show that a blank,
placeholder or clock-less instant is refused).
"""
import hashlib
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NAME = "quantum_pcp_continuation_XVI_final.pdf"
REL = f"docs/volumes/{NAME}"
SHA = "46b1af11e0f9680092bdbd9c0209a6d6f1cacad97eaaab535950bd8f1115d11f"
SIZE = 1_611_498
INSTANT = "Dec 6, 2026, 8:30 AM SGT (+08:00)"
ANCHOR = "volume-xvi"
UNCHANGED = {
    "docs/volumes/ledger.csv": "ebb07ca0137f1f21ed1624f9b12639b479c9c822fd978ae82d4c31389fc52b7c",
    "docs/volumes/ledger.json": "f70ed5f82b0f2db0b7af1d83735d0f84d946d466aea293e0eaddb32c66daaeb6",
    "docs/volumes/ledger-viii.csv": "1902a804d0d0d91f99675effae2d8ffe7df761c7fe224a87a1db1553b00c9943",
    "docs/volumes/ledger-viii.json": "ddb66818fbe36d5a132c16176f49ccc7df8e07318e48d3353ceb21295ef047ed",
    "docs/volumes-ledger.html": "6b803bcb6c9f93c59855b70659438411372ef3b97cb197f45594b6abdc2403d6",
    "docs/volumes-viii-ledger-decision.html": "a3168787f925060b270a4b83da86d356a9c284287742cb297b32602f135ba76e",
    "docs/volumes/questions.json": "1e2d2852c9466069090762e93bd1c8c2ec74e30dd2733ca3f6d599b53259f86d",
    "docs/volumes-questions.html": "28ed6d77c2a1f34c2ca27d589438e8912f3f90b050f9c52ed97c1c4ac989582e",
    "scripts/volumes_ledger.py": "7095705dd8e05892305fafd8d40db89a505edc2d4a3451646460d0862f6eb04d",
    "docs/volumes-decision.html": "b9f39465879a6474ae8098f78740c7433738f36fe77b87c238de5e1fd7138e2f",
    "docs/volumes-viii-decision.html": "a055463266e13fe4951202e5e9d1557dc043209274c6fa1053f78bdc3752ed5a",
    "docs/volumes-ix-decision.html": "6d62c0b3dea9a92f5c44b5eb4080d8b0b1d5f476663ffa8a3c672063df89dfdb",
    "docs/volumes-xi-decision.html": "05cf61f7ed65a30e0fb2952dbb5b2bda4a4cdfee23144d46365fcc4add222a72",
    "docs/volumes-xii-decision.html": "1e90bf70834f8f8085150e601787d6dffa8613518da1fa1694d0ca01916b9b0f",
    "docs/volumes-xiii-decision.html": "87403fd844747e666e90e9b84735853332792666f2c5701691641d587b7529a5",
    "docs/volumes/quantum_pcp_continuation_IX_codex_agents.pdf": "8c852a45bfae82ae75b770c4b1ecd507a62aecfa95a95a61de4fcb3983da4021",
    "docs/volumes/quantum_pcp_continuation_XI_codex_agents.pdf": "7254c94331636a54c58705b8eb9a85f93b8337df9bdb7270c297e59b2825e71d",
    "docs/volumes/quantum_pcp_continuation_XII.pdf": "d965da71ade741700ac84ebec97ae6fba9647ccf784c218e59659dbf9c2c61cb",
    "docs/volumes-xv-decision.html": "8daad9d463a4d541bf58c517dbcdddd88fcf7fcf768770edfd4602fac38c169b",
    "docs/volumes/quantum_pcp_continuation_XV_recovered_working.pdf": "514af234874f8acc6ae918cffd2218ad2773a8e1668f74aae95a063ab756a8b9",
    "docs/volumes/quantum_pcp_continuation_XIII.pdf": "34689867ed2e275eda6edd340eca1841f3dde1ff3dd4b34e75afdd7a03ad67c1",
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


def section(text, anchor):
    """The section headed <h2 id="anchor">, up to the next <h2 or </main>. The closing quote in the anchor keeps
    "volume-xvi" from matching a longer id."""
    start = text.find(f'<h2 id="{anchor}"')
    if start < 0:
        return None
    ends = [i for i in (text.find("<h2", start + 1), text.find("</main>", start + 1)) if i >= 0]
    return text[start:min(ends)] if ends else None


INSTANT_SHAPE = re.compile(r"[A-Z][a-z]{2} \d{1,2}, \d{4}, (?:1[0-2]|[1-9]):[0-5]\d (?:AM|PM) [A-Z]{3,4} \([+-]\d{2}:\d{2}\)")


def instant_ok(inst):
    return (inst.strip() != "" and not any(x in inst for x in ("[", "]", "_", "to be filled", "TBD", "XX", "??"))
            and INSTANT_SHAPE.fullmatch(inst) is not None)


DECISION_PATH = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "docs" / "volumes-xvi-decision.html"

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

check("2. the Volume XVI section comes after the Volume XV section, which comes after the Volume XIII section",
      all(f'<h2 id="{a}"' in page for a in ("volume-xiii", "volume-xv", ANCHOR))
      and page.index('<h2 id="volume-xiii"') < page.index('<h2 id="volume-xv"') < page.index(f'<h2 id="{ANCHOR}"'))

PROVENANCE = ("Internally generated research manuscript. The PDF's Author field says ‘Agents operated from Codex’. "
              "Its embedded Content Credentials name ChatGPT and gpt-6-chat-pro; those credentials have not been "
              "cryptographically validated in this review. Maintainer provenance is declared, not independently "
              "authenticated. This is not an OpenAI publication or endorsement, and has not been reviewed by a specialist.")
STATUS = "“Completed research interval. 6 December 2026, 01:50:23–07:50:35 Singapore time.”"
AGENTS = ("“Nineteen distinct specialist agents worked in rotating waves with a coordinating agent. The report retains the "
          "analytic derivations, independent internal reviews, scoped counterexamples, and remaining proof obligations.”")
PROGRESS = ("Its cover shows “Progress: 12/100”, with the manuscript's own qualification: “Assessed after the completed "
            "six-hour continuation. On the requested scale, 1 means no progress from the starting point and 100 means a "
            "successful resolution. This is an informal research assessment, not a fraction of a proof or a probability of "
            "success.” That score is the manuscript's informal self-assessment. It is not a measure adopted by this site "
            "and not a progress figure for the project.")
OVERLAP = ("An internal overlap review (not a specialist review), against the four steps open at main 96aff44 (S113, S114, "
           "S115 and S116), found a near-proof by routine adaptation and assembly of S113 (PDF page 89, printed 88, with "
           "PDF pages 127–128, printed 126–127, supporting:")
CAVEAT = ("The report does not print the statement for general involutions and pairs, it asserts the pair bound rather "
          "than proving it, and the near-proof is not a checked proof.")
NEEDLES = (
        ("the certificate names OpenAI OpCo, LLC, as the bytes say, not validated",
         "The certificate in those Content Credentials names OpenAI OpCo, LLC; that, too, is what the bytes say, not a validated signature"),
        ("a completed report", "A completed research report, published as its own file"),
        ("the report's own status line, verbatim", f"The report's own status line (cover page): {STATUS}"),
        ("the nineteen specialist agents and a coordinating agent, quoted", f"The cover goes on: {AGENTS}"),
        ("that account is its own and unverified", "That is the manuscript's own account of how it was produced; it has not "
                                                   "been verified here."),
        ("its specialist agents are software agents, not a specialist review",
         "Its “specialist agents” are software agents, and its “independent internal reviews” are its own words; neither is "
         "a specialist review."),
        ("its description of Volume XV, located", "The report says (PDF page 2, printed 1): “The preceding Continuation XV is "
                                                  "the recovered baseline for this work.”"),
        ("its account does not recertify Volume XV", "That is the report's own account; it does not recertify Volume XV's "
                                                     "proofs or establish independent authorship or review."),
        ("the progress score only with its qualification, as its own self-assessment", PROGRESS),
        ("its claims about named researchers' published work are unreviewed and its own",
         "What the report says about published constructions and results by named researchers is the document's own "
         "reading. Those claims have not been reviewed here, and this site does not adopt them."),
        ("not machine-checked, not reviewed by a specialist",
         "The report's own proofs are not checked in Lean, and it is not reviewed by a specialist."),
        ("outside every count and credit",
         "It stays outside every proof count and every credit total on this site. It admits, proves and credits nothing"),
        ("in no volumes ledger", "Not in any volumes ledger. This file is not indexed in the volumes ledger, in the Volume VIII "
                                 "ledger or in any other ledger, and no step is derived from it."),
        ("the overlap result: a near-proof of S113 with pages, at main 96aff44", OVERLAP),
        ("not printed for general involutions, the pair bound asserted, not a checked proof", CAVEAT),
        ("no partial overlap", "It found no partial overlap."),
        ("related material for S114 with pages", "It found related material for S114 (PDF pages 26–27, 85 and 150, printed "
                                                 "25–26, 84 and 149:"),
        ("no direct proof located for S115 or S116", "no direct proof located for S115 or S116."),
        ("restatements of proved steps not graded as exposure",
         "Passages that restate steps already proved at that main were noted but not graded as exposure."),
        ("the grades stay at 96aff44 and change no credit",
         "These grades are at main 96aff44; a later proof of a step does not change them, and they change no "
         "contributor's credit."),
        ("which page numbers are used", "Page numbers are the PDF's; from PDF page 2 on, the printed page number is the PDF page minus 1."),
        ("credit stays with the verified Lean proof", "still credited to whoever submits a verified Lean proof"),
        ("exact bytes only, no precedent", "which applies to these exact bytes only and sets no precedent"),
        ("this section is what applies to Volume XVI", "what this section says is what applies to Volume XVI."))
WRONG = re.compile(r"near-proofs? (?:of|by)[^.]*S1(?!13)\d\d|nearly proves|partial overlap (?:with|of) S|partially overlaps"
                   r"|complete proof of|proves S\d|refut|working draft|multi-agent review|reviewed by specialists", re.I)


def wording(text):
    sec = section(text, ANCHOR)
    if sec is None:
        return [("2. the Volume XVI section exists and ends before the next section or </main>", False, "missing")]
    X = plain(sec)
    m = re.search(r'id="volume-xvi-provenance">(.*?)</p>', sec, re.S)
    out = [("2. the section is one section: it holds one <h2>", sec.count("<h2") == 1, sec.count("<h2")),
           ("2. the section links the PDF and shows its hash",
            f'href="volumes/{NAME}"' in sec and f'id="volume-xvi-sha256">{SHA}<' in sec, ""),
           ("2. the provenance paragraph", m is not None and norm(m.group(1)) == PROVENANCE, m and norm(m.group(1)))]
    out += [(f"2. the page says: {d}", norm(n) in X, n) for d, n in NEEDLES]
    m = re.search(r"found an? near-proofs? by routine adaptation and assembly of (.*?) \(PDF", X)
    out.append(("2. exactly one near-proof is named: S113",
                m is not None and set(re.findall(r"S\d{3}", m.group(1))) == {"S113"}, m and m.group(1)[:120]))
    out.append(("2. the section claims no partial overlap, complete proof, other near-proof, refutation or specialist review",
                not WRONG.search(X), WRONG.search(X) and WRONG.search(X).group(0)))
    out.append(("2. the progress score appears exactly once, in the quoted sentence",
                len(re.findall(r"(?<![\d/])\d{1,3}\s*/\s*100(?!\d)", X)) == 1, re.findall(r"\b\d{1,3}\s*/\s*100\b", X)))
    out.append(("2. the page links the Volume XVI decision", 'href="volumes-xvi-decision.html"' in sec, ""))
    return out


for d, ok, det in wording(page):
    check(d, ok, det)
sec = section(page, ANCHOR) or ""

later = '<h2 id="volume-later">A later file</h2>\n' + sec[sec.index("</h2>") + 5:] if sec else ""
with_later = page.replace("</main>", later + "</main>", 1)
NEEDLE_OF = {f"2. the page says: {d}": n for d, n in NEEDLES}
check("2. negative control: with a later section appended, the Volume XVI checks still pass",
      all(ok for _, ok, _ in wording(with_later)) and section(with_later, ANCHOR) == sec)
for label, pattern, target in (
        ("the 'Outside every count and credit' item", r"<li><b>Outside every count and credit\.</b>.*?</li>",
         "2. the page says: outside every count and credit"),
        ("the 'Written arguments' item", r"<li><b>Written arguments, not machine-checked\.</b>.*?</li>",
         "2. the page says: not machine-checked, not reviewed by a specialist"),
        ("the status paragraph", r'<p id="volume-xvi-status">.*?</p>', "2. the page says: the report's own status line, verbatim"),
        ("the relationship paragraph", r'<p id="volume-xvi-relation">.*?</p>',
         "2. the page says: its description of Volume XV, located"),
        ("the progress paragraph", r'<p id="volume-xvi-progress">.*?</p>',
         "2. the page says: the progress score only with its qualification, as its own self-assessment"),
        ("the claims item", r'<li id="volume-xvi-claims">.*?</li>',
         "2. the page says: its claims about named researchers' published work are unreviewed and its own"),
        ("the ledger item", r'<li id="volume-xvi-ledger">.*?</li>', "2. the page says: in no volumes ledger"),
        ("the overlap item", r'<li id="volume-xvi-overlap">.*?</li>',
         "2. the page says: the overlap result: a near-proof of S113 with pages, at main 96aff44")):
    removed = re.findall(pattern, sec, flags=re.S)
    changed, n = re.subn(pattern, "", sec, flags=re.S)
    mutated = with_later.replace(sec, changed, 1)
    failed = {d for d, ok, _ in wording(mutated) if not ok}
    check(f"2. negative: {label} removed from the Volume XVI section only (the later section still carries it) fails that check",
          n == 1 and norm(NEEDLE_OF[target]) in plain(section(mutated, "volume-later") or "") and target in failed,
          (n, sorted(failed)))
flat = re.sub(r"\s+", " ", sec)
for label, old, new in (
        ("the near-proof dropped", "found a near-proof by routine adaptation and assembly of S113", "found no near-proof of S113"),
        ("a complete proof claimed", "found a near-proof by routine adaptation and assembly of S113", "found a complete proof of S113"),
        ("a partial overlap claimed", "It found no partial overlap.", "It found partial overlap with S114."),
        ("another near-proof claimed", "It found related material for S114", "It found a near-proof of S114"),
        ("the caveat dropped", CAVEAT, ""),
        ("only the asserted-pair-bound caveat dropped", "it asserts the pair bound rather than proving it, and ", ""),
        ("the agents account adopted", "That is the manuscript's own account of how it was produced; it has not been verified here.",
         "It was reviewed by specialists."),
        ("the qualification of the score dropped", "with the manuscript's own qualification: ", ""),
        ("the score adopted", "It is not a measure adopted by this site and not a progress figure for the project.",
         "It is the project's progress."),
        ("the snapshot changed", "against the four steps open at main 96aff44", "against the four steps open at main e8c60bd"),
        ("the software agent swapped", "name ChatGPT and gpt-6-chat-pro;", "name ChatGPT and gpt-6-pro;"),
        ("the Author field emptied", "Author field says ‘Agents operated from Codex’.", "Author field is empty."),
        ("a refutation claimed", "The report's own status line", "The report refutes a published theorem. The report's own status line")):
    mutated = page.replace(sec, flat.replace(old, new), 1)
    failed = {d for d, ok, _ in wording(mutated) if not ok}
    check(f"2. negative: {label} fails", old in flat and bool(failed), sorted(failed))
check("2. the earlier sections and links are still on the page",
      all(f'id="{a}-sha256">' in page for a in ("volume-xv", "volume-xiii", "volume-xii", "volume-xi", "volume-ix", "volume-viii"))
      and all(f'href="{d}"' in page for d in ("volumes-xv-decision.html", "volumes-xiii-decision.html", "volumes-xii-decision.html",
                                             "volumes-xi-decision.html", "volumes-ix-decision.html", "volumes-viii-decision.html",
                                             "volumes-decision.html", "volumes-ledger.html", "volumes-questions.html")))

dt = re.search(r'id="decision-xvi-datetime">([^<]*)<', decision)
inst = dt.group(1) if dt else ""
check("3. the decision instant is filled in: no blank, no placeholder, a date, a 12-hour clock time with AM or PM and a zone with its UTC offset",
      instant_ok(inst), inst)
check(f"3. the decision instant is the maintainer's: {INSTANT}", inst == INSTANT, inst)
check("3. the instant appears once in the decision", decision.count(INSTANT) == 1)
for bad in ("", "  ", "[to be filled]", "TBD", "Dec 6, 2026", "Dec 6, 2026, SGT (+08:00)", "Dec 6, 2026, 8:30 AM",
            "Dec 6, 2026, 8:30 AM SGT", "Dec 6, 2026, 08:30 SGT (+08:00)", "Dec XX, 2026, 8:30 AM SGT (+08:00)"):
    check(f"3. negative: the instant {bad!r} is refused", not instant_ok(bad))
DECISION_NEEDLES = (
        ("a draft the maintainer confirms by merging, not backdated",
         "Draft, confirmed by merging. This record was prepared for the project maintainer. The maintainer confirms it "
         "by merging the pull request that adds it to main; before that merge it is not a decision. The decision instant "
         "below is the maintainer's; it is not backdated."),
        ("readable through the public pull request before the site merge",
         "This file was already readable through the public pull request that adds it, before the site merge."),
        ("not its first public exposure", "it is not the file's first public exposure."),
        ("the decision-maker, by role", "Decision-maker: the project maintainer."),
        ("the exact file name and hash", f"({NAME}, SHA-256 {SHA})"),
        ("its page count and size", "(165 pages, 1,611,498 bytes)"),
        ("an unreviewed archival snapshot, as an exception", "as an unreviewed archival snapshot, as an exception"),
        ("the exception sentence acknowledges the near-proof and its pages",
         "as an exception, knowing that the internal overlap review found a near-proof by routine adaptation and assembly "
         "of one of the four steps open at main 96aff44 (S113; PDF page 89, printed 88, with PDF pages 127–128, printed "
         "126–127, supporting) and no partial overlap."),
        ("these exact bytes only, no precedent",
         "The exception is restricted to these exact bytes and sets no precedent for any later file, including a revised version of this one."),
        ("the Author field", "The PDF's Author field says ‘Agents operated from Codex’."),
        ("the credentials, not validated", "embedded Content Credentials name ChatGPT and gpt-6-chat-pro, with a certificate naming "
                                           "OpenAI OpCo, LLC; those credentials have not been cryptographically validated."),
        ("the provenance wording", "Maintainer provenance is declared, not independently authenticated."),
        ("not an OpenAI publication, not specialist-reviewed",
         "It is not an OpenAI publication or endorsement, and has not been reviewed by a specialist."),
        ("the report's own status line", f"Its own status line (cover page): {STATUS}"),
        ("the agents statement as its own unverified account",
         "Its statement that “Nineteen distinct specialist agents worked in rotating waves with a coordinating agent” is the "
         "manuscript's own account of how it was produced; it has not been verified here, and those agents' work is not a "
         "specialist review."),
        ("its relationship to Volume XV", "The report calls Volume XV “the recovered baseline for this work” (PDF page 2, printed 1)."),
        ("its claims about others' work are its own",
         "What the report says about published constructions and results by named researchers is the document's own "
         "reading; those claims have not been reviewed here, and this decision does not adopt them."),
        ("the page numbering", "from PDF page 2 on the printed page number is the PDF page minus 1."),
        ("no complete proof located", "No passage was located that states and proves an open step in full as formalised."),
        ("the near-proof of S113 with pages",
         "Near-proof. S113, a near-proof by routine adaptation and assembly (PDF page 89, printed 88, with PDF pages "
         "127–128, printed 126–127, supporting)."),
        ("not printed for general involutions, the pair bound asserted",
         "The report does not print the statement for general involutions and pairs, and it asserts the pair bound rather "
         "than proving it."),
        ("the near-proof is not a checked proof", "The near-proof is not a checked proof."),
        ("no partial overlap", "Partial overlap. None located."),
        ("related material for S114", "Related material. S114: PDF pages 26–27, printed 25–26"),
        ("no direct proof located for S115 and S116", "No direct proof located. S115 and S116."),
        ("restatements not graded", "Passages that restate or use steps already proved at main 96aff44 were noted but not "
                                    "graded as exposure."),
        ("the grades kept at the snapshot",
         "The grades are those at main 96aff44; if a step is proved later, it keeps its exposure at that snapshot."),
        ("no contributor's credit changed", "The near-proof finding for S113 changes no contributor's credit."),
        ("the audit's limits", "It makes no universal claim that no other informal argument in the report could help an open step."),
        ("every rule unchanged",
         "All verification, admission, definition sign-off, lane, cap (the five-note and fifteen-map-entry caps), count "
         "and provenance rules are unchanged"),
        ("no count, credit, slot or status", "Publication creates no map entry, idea note, lane slot, builder eligibility, "
                                             "reviewed status, founding step, proof count or credit."),
        ("outside counts, credit and every ledger", "outside every proof count and every credit total, and is not added to any volumes ledger"),
        ("formal proof credit follows the verified Lean proof",
         "Formal proof credit for every step, including S113, follows the verified Lean proof: it goes to the contributor "
         "whose Lean proof passes the ordinary verification route"),
        ("no independence inferred", "The independence of this report from any earlier work has not been established, and none is inferred."))


def decision_wording(text):
    T = plain(text)
    out = [(f"3. the decision says: {d}", norm(n) in T, n) for d, n in DECISION_NEEDLES]
    lst = T[T.index("Near-proof."):T.index("Restatements of proved steps.")] if "Near-proof." in T and "Restatements of proved steps." in T else ""
    ids = re.findall(r"S\d{3}", lst)
    out.append(("3. each open step is graded exactly once in the overlap list",
                lst != "" and sorted(ids) == ["S113", "S114", "S115", "S116"], ids))
    near = T[T.index("Near-proof."):T.index("Partial overlap.")] if "Near-proof." in T and "Partial overlap." in T else ""
    out.append(("3. the near-proof item names S113 and no other step", set(re.findall(r"S\d{3}", near)) == {"S113"}, near[:120]))
    out.append(("3. the decision claims no partial overlap, complete proof, other near-proof, refutation or specialist review",
                not WRONG.search(T), WRONG.search(T) and WRONG.search(T).group(0)))
    out.append(("3. the decision carries no progress score", not re.search(r"\b\d{1,3}\s*/\s*100\b|progress", T, re.I),
                re.search(r"\b\d{1,3}\s*/\s*100\b|progress", T, re.I) and re.search(r"\b\d{1,3}\s*/\s*100\b|progress", T, re.I).group(0)))
    return out


for d, ok, det in decision_wording(decision):
    check(d, ok, det)
dflat = re.sub(r"\s+", " ", decision)
near_li = re.search(r"<li><b>Near-proof\.</b>.*?</li>", dflat, re.S)
for label, old, new in (
        ("the near-proof dropped from the list", near_li.group(0) if near_li else "<li><b>Near-proof.</b>",
         "<li><b>Near-proof.</b> None located.</li>"),
        ("a partial overlap claimed", "<li><b>Partial overlap.</b> None located.</li>", "<li><b>Partial overlap.</b> S114.</li>"),
        ("the exception sentence without the near-proof", "found a near-proof by routine adaptation and assembly of one",
         "found no near-proof of one"),
        ("the not-checked caveat dropped", "The near-proof is not a checked proof.", ""),
        ("the asserted-pair-bound caveat dropped", ", and it asserts the pair bound rather than proving it", ""),
        ("a progress score added", "<h2>What stays the same</h2>", "<p>Progress: 12/100</p><h2>What stays the same</h2>"),
        ("the credit sentence dropped", "The near-proof finding for S113 changes no contributor's credit.", ""),
        ("the prior public exposure dropped", "This file was already readable through the public pull request that adds it,", "This file")):
    failed = {d for d, ok, _ in decision_wording(dflat.replace(old, new, 1)) if not ok}
    check(f"3. negative: {label} fails", old in dflat and bool(failed), sorted(failed))
check("3. the decision shows the hash and links the file and the page",
      f'id="decision-xvi-sha256">{SHA}<' in decision and f'href="volumes/{NAME}"' in decision
      and f'href="volumes.html#{ANCHOR}"' in decision)
check("3. the decision uses the volumes page's navigation entry and links no step",
      'chrome("volumes.html")' in decision and "step.html" not in decision)

watched = [ROOT / "steps.json", ROOT / "step-issues.json", *sorted((ROOT / "scripts").glob("*")),
           *sorted((ROOT / "admissions").glob("*")), ROOT / "QPCP" / "Statements.lean",
           *sorted((ROOT / "docs" / "volumes").glob("*.csv")), *sorted((ROOT / "docs" / "volumes").glob("*.json")),
           ROOT / "docs" / "volumes-ledger.html", ROOT / "docs" / "volumes-questions.html", *sorted((ROOT / "research").rglob("*")),
           *[ROOT / "docs" / f for f in ("volumes-decision.html", "volumes-viii-decision.html", "volumes-viii-ledger-decision.html",
                                         "volumes-ix-decision.html", "volumes-xi-decision.html", "volumes-xii-decision.html",
                                         "volumes-xiii-decision.html", "volumes-xv-decision.html")]]
watched = sorted({p for p in watched if p.is_file()})
hits = [str(p.relative_to(ROOT)) for p in watched
        if NAME in p.read_bytes().decode("utf-8", "replace") or SHA in p.read_bytes().decode("utf-8", "replace")]
check("4. no feed builder, step or admission record, statement file, ledger, data file or older decision names the Volume XVI file or hash",
      not hits and (ROOT / "scripts" / "build_status.py") in watched and (ROOT / "QPCP" / "Statements.lean") in watched, hits)
changed = {f: hashlib.sha256((ROOT / f).read_bytes()).hexdigest() for f in UNCHANGED
           if hashlib.sha256((ROOT / f).read_bytes()).hexdigest() != UNCHANGED[f]}
check("4. the ledger files and generator, the older decisions, the older volume files and the questions files are unchanged",
      not changed, changed)

owner = re.search(r'owner:\s*"([^"]+)"', (ROOT / "docs" / "assets" / "site.js").read_text()).group(1)
stem = re.match(r"[A-Za-z]+", owner).group(0)
for name, text in (("volumes.html", page), ("volumes-xvi-decision.html", decision)):
    visible = re.sub(r"<[^>]+>", " ", text)
    check(f"5. {name}: no maintainer account or name, no email address, no local home path",
          owner.lower() not in text.lower() and stem.lower() not in text.lower()
          and not re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", visible) and "/Users/" not in text and "/home/" not in text
          and "/private/" not in text)
print(f"{'FAILED' if fails else 'passed'}: {fails} failure(s)")
sys.exit(1 if fails else 0)
