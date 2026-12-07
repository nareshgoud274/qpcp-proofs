#!/usr/bin/env python3
"""Volume IX on the Research volumes page (docs/volumes.html) and its own maintainer decision
(docs/volumes-ix-decision.html).

  1. The PDF is published byte for byte: its SHA-256 and size are the reviewed values, Git stores exactly
     those bytes (the index blob hashes to that SHA-256), and .gitattributes marks it binary.
  2. The page's Volume IX block, after the Volume VIII block: the link, the hash, the provenance wording
     (Author field "Agents operated from Codex"; Content Credentials naming ChatGPT and gpt-6-pro, not
     cryptographically validated; not an OpenAI publication or endorsement; not reviewed by a specialist),
     the certificate naming OpenAI OpCo, LLC, the volume's own page-1 status line verbatim, outside every
     count and credit, in no volumes ledger, the S108 near-proof by routine adaptation and assembly (pages
     49-50; its reverse split not printed; pages 55, 187 and 203 supporting context only), the S109
     near-proof and the S043/S096/S097 partial overlaps, and a link to the decision. S108 is never graded a
     partial overlap or called a complete or verbatim proof. The wording is read from the Volume IX section
     only: from its heading to the next peer section (<h2>) or the end of the main content. Negative cases,
     on copies of the page text, append a later section repeating the Volume IX body and remove one caveat
     from the Volume IX section: each must fail; the superseded S108 wording must fail too. The Volumes
     I-VII and Volume VIII sections, the ledger link and the questions link are still there.
  3. The decision: a draft the maintainer confirms by merging, not backdated; the instant exactly
     "Dec 4, 2026, 8:00 SGT (+08:00)" (no blank, no placeholder, a date, a clock time and a zone with its
     offset); the decision-maker by role; the exact file name, size, page count and hash; readable through
     the public pull request before the site merge (not its first public exposure); the earlier exposure
     in the Volumes I-VII and Volume VIII files, with their hashes; two near-proofs (S108 by routine
     adaptation and assembly, S109) and three partial overlaps (S043, S096, S097), with pages, and the
     superseded grading (S108 partial; one near-proof, four partial overlaps) refused; the related steps
     and the steps with no direct proof located; the audit's limits; these exact bytes only, no
     precedent; every rule unchanged; formal proof credit follows the verified Lean proof; no
     independence inferred; not in any ledger.
  4. Outside every count and credit: no feed builder, step record, admission record, Statements.lean,
     ledger file or other data file names the Volume IX file or its hash; the ledger files, the ledger
     page, the Volume VIII ledger decision and the questions files are byte for byte what they were.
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
NAME = "quantum_pcp_continuation_IX_codex_agents.pdf"
REL = f"docs/volumes/{NAME}"
SHA = "8c852a45bfae82ae75b770c4b1ecd507a62aecfa95a95a61de4fcb3983da4021"
SIZE = 1_843_043
INSTANT = "Dec 4, 2026, 8:00 SGT (+08:00)"
EARLIER_SHA = "56f53f74d186443429985a00a8aa06a3ff08c3ccf0d5e925005d3339c47ed9dc"
VIII_SHA = "fbae2dcce6a0600b845e02cd4fce8d9fa8bc356621265ba50f65a031ed28c35b"
# Files this publication must leave byte for byte as they were at main 129c52c.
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


DECISION_PATH = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "docs" / "volumes-ix-decision.html"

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
D = plain(decision)
STATUS = ("“Status. The Hamiltonian quantum PCP conjecture remains unresolved by this investigation. This report "
          "establishes a conditional interactive proof, restricted energetic and state-class statements, and explicit "
          "interfaces still missing from a constant-gap QMA-hardness reduction.”")

check("2. the Volume IX block comes after the Volume VIII block, which comes after the Volumes I-VII download",
      'id="volume-ix"' in page and 'id="volume-viii"' in page
      and page.index('id="volumes-sha256"') < page.index('id="volume-viii"') < page.index('id="volume-ix"')
      and page.index("volumes/quantum_pcp") == page.index("volumes/quantum_pcp_research_volumes_I_VII"))


def section(text, anchor):
    """The section headed <h2 id="anchor">, ending before the next peer section (the next <h2) or, for the
    last section, before </main>. None if the heading or the end of the main content is missing."""
    start = text.find(f'<h2 id="{anchor}"')
    if start < 0:
        return None
    ends = [i for i in (text.find("<h2", start + 1), text.find("</main>", start + 1)) if i >= 0]
    return text[start:min(ends)] if ends else None


PROVENANCE = ("Internally generated research manuscript. The PDF's Author field says ‘Agents operated from Codex’. "
              "Its embedded Content Credentials name ChatGPT and gpt-6-pro; those credentials have not been "
              "cryptographically validated in this review. Maintainer provenance is declared, not independently "
              "authenticated. This is not an OpenAI publication or endorsement, and has not been reviewed by a specialist.")
S108_PAGE = ("a near-proof by routine adaptation and assembly of S108 (pages 49–50: the reverse split is "
             "not printed and is obtained by rerunning the displayed norm estimate; pages 55, 187 and 203 are supporting "
             "context only)")
NEEDLES = (
        ("the certificate names OpenAI OpCo, LLC, as the bytes say, not validated",
         "The certificate in those Content Credentials names OpenAI OpCo, LLC; that, too, is what the bytes say, not a validated signature"),
        ("the volume's own page-1 status line, verbatim", f"The volume's own status line (page 1): {STATUS}"),
        ("not machine-checked, not reviewed by a specialist", "The volume's own proofs are not checked in Lean, and it is not reviewed by a specialist."),
        ("outside every count and credit",
         "It stays outside every proof count and every credit total on this site. It admits, proves and credits nothing"),
        ("in no volumes ledger", "Not in any volumes ledger. This file is not indexed in the volumes ledger, in the Volume VIII "
                                 "ledger or in any other ledger, and no step is derived from it."),
        ("S108 a near-proof by routine adaptation and assembly, pages 49-50, reverse split not printed", S108_PAGE),
        ("S109 a near-proof, pages 49-50", "a near-proof of S109 (pages 49–50"),
        ("the partial overlaps", "and partial overlap with S043, S096 and S097."),
        ("the S108 near-proof not printed in full; neither checked",
         "The S108 near-proof is not printed in full in the volume, and neither near-proof is a checked proof."),
        ("credit stays with the verified Lean proof", "still credited to whoever submits a verified Lean proof"),
        ("exact bytes only, no precedent", "which applies to these exact bytes only and sets no precedent"),
        ("this section is what applies to Volume IX", "what this section says is what applies to Volume IX"))
# S108 is never graded a partial overlap again, nor called a complete or verbatim proof.
S108_WRONG = re.compile(r"partial overlap with S108|S108 \(pages 49–50, 55|(?:complete|verbatim)[^.]*S108|S108[^.]*(?:complete|verbatim)")


def ix_wording(text):
    """Every wording check on the Volume IX section, as (description, ok, detail). Only that section is read,
    so text in a later section cannot satisfy them."""
    ix = section(text, "volume-ix")
    if ix is None:
        return [("2. the Volume IX section exists and ends before the next section or </main>", False, "missing")]
    IX = plain(ix)
    m = re.search(r'id="volume-ix-provenance">(.*?)</p>', ix, re.S)
    out = [("2. the section is one section: it holds one <h2>", ix.count("<h2") == 1, ix.count("<h2")),
           ("2. the block links the PDF and shows its hash",
            f'href="volumes/{NAME}"' in ix and f'id="volume-ix-sha256">{SHA}<' in ix, ""),
           ("2. the provenance paragraph", m is not None and norm(m.group(1)) == PROVENANCE, m and norm(m.group(1)))]
    out += [(f"2. the page says: {desc}", norm(needle) in IX, needle) for desc, needle in NEEDLES]
    out += [("2. the page does not grade S108 a partial overlap or call it a complete or verbatim proof",
             not S108_WRONG.search(IX), S108_WRONG.search(IX) and S108_WRONG.search(IX).group(0)),
            ("2. the page links the Volume IX decision", 'href="volumes-ix-decision.html"' in ix, "")]
    return out


for desc, okay, detail in ix_wording(page):
    check(desc, okay, detail)
ix = section(page, "volume-ix") or ""

# Negative cases, on copies of the page text (nothing on disk changes). A later section is appended that repeats
# the whole Volume IX body; then one caveat is removed from the Volume IX section only. Bounded to its own section,
# the Volume IX check for it must fail, and no check fails but those whose wording was in the removed text.
later_section = '<h2 id="volume-later">A later file</h2>\n' + ix[ix.index("</h2>") + 5:] if ix else ""
with_later = page.replace("</main>", later_section + "</main>", 1)
NEEDLE_OF = {f"2. the page says: {d}": n for d, n in NEEDLES}
check("2. negative control: with a later section appended, the Volume IX checks still pass",
      all(ok for _, ok, _ in ix_wording(with_later)) and section(with_later, "volume-ix") == ix)
for label, pattern, target in (
        ("the 'Outside every count and credit' item", r"<li><b>Outside every count and credit\.</b>.*?</li>",
         "2. the page says: outside every count and credit"),
        ("the 'Written arguments, not machine-checked' item", r"<li><b>Written arguments, not machine-checked\.</b>.*?</li>",
         "2. the page says: not machine-checked, not reviewed by a specialist"),
        ("the certificate (not a validated signature) paragraph",
         r'<p class="small sans">The certificate in those Content Credentials.*?</p>',
         "2. the page says: the certificate names OpenAI OpCo, LLC, as the bytes say, not validated"),
        ("the 'Not in any volumes ledger' item", r'<li id="volume-ix-ledger">.*?</li>', "2. the page says: in no volumes ledger"),
        ("the overlap item", r"<li><b>Overlap with open steps\.</b>.*?</li>",
         "2. the page says: S108 a near-proof by routine adaptation and assembly, pages 49-50, reverse split not printed")):
    removed = re.findall(pattern, ix, flags=re.S)
    changed, n = re.subn(pattern, "", ix, flags=re.S)
    mutated = with_later.replace(ix, changed, 1)
    failed = {d for d, ok, _ in ix_wording(mutated) if not ok}
    in_removed = {d for d, nd in NEEDLE_OF.items() if removed and norm(nd) in plain(removed[0])}
    check(f"2. negative: {label} removed from the Volume IX section only (one match; the later section still carries "
          "that wording, which a slice to the end of the page would have accepted) fails that check",
          n == 1 and norm(NEEDLE_OF[target]) in plain(section(mutated, "volume-later") or "")
          and norm(NEEDLE_OF[target]) in plain(mutated[mutated.index('id="volume-ix"'):])
          and target in failed and failed <= in_removed, (n, sorted(failed)))
# The superseded S108 grade (partial overlap, pages 49-50, 55, 187 and 203) is refused.
OLD_S108 = ("found a near-proof of the open step S109 (pages 49–50, with a version for one reset channel on page 187), "
            "and partial overlap with S108 (pages 49–50, 55, 187 and 203), S043, S096 and S097.")
NEW_S108 = (f"found {S108_PAGE}, a near-proof of S109 (pages 49–50, with a version for one reset channel "
            "on page 187), and partial overlap with S043, S096 and S097.")
ix_flat = re.sub(r"\s+", " ", ix)
regraded = page.replace(ix, ix_flat.replace(NEW_S108, OLD_S108), 1)
failed = {d for d, ok, _ in ix_wording(regraded) if not ok}
check("2. negative: the superseded wording (S108 a partial overlap, pages 49-50, 55, 187 and 203) fails the S108 checks",
      NEW_S108 in ix_flat and {"2. the page says: S108 a near-proof by routine adaptation and assembly, pages 49-50, reverse split not printed",
                               "2. the page does not grade S108 a partial overlap or call it a complete or verbatim proof"} <= failed,
      sorted(failed))
check("2. the Volume VIII section, the ledger link and the questions link are still on the page",
      'id="volume-viii-sha256">' + VIII_SHA in page and 'href="volumes-viii-decision.html"' in page
      and 'href="volumes-ledger.html"' in page and 'href="volumes-ledger.html#volume-VIII"' in page
      and 'href="volumes-questions.html"' in page and 'href="volumes-decision.html"' in page)

# 3. The decision instant: exactly the maintainer's, and the shape is enforced independently of the value.
dt = re.search(r'id="decision-ix-datetime">([^<]*)<', decision)
inst = dt.group(1) if dt else ""
check("3. the decision instant is filled in: no blank, no placeholder, a date, a 24-hour clock time and a zone with its UTC offset",
      inst.strip() != "" and not any(x in inst for x in ("[", "]", "_", "to be filled", "TBD", "XX", "??"))
      and re.fullmatch(r"[A-Z][a-z]{2} \d{1,2}, \d{4}, (?:[01]?\d|2[0-3]):[0-5]\d [A-Z]{3,4} \([+-]\d{2}:\d{2}\)", inst) is not None,
      inst)
check(f"3. the decision instant is the maintainer's: {INSTANT}", inst == INSTANT, inst)
check("3. the instant appears once in the decision", decision.count(INSTANT) == 1)
check("3. the decision does not present itself as the file's first public exposure",
      'id="prior-exposure"' in decision and "already readable through the public pull request that adds it, before the site merge" in D
      and "it is not the file's first public exposure" in D)
DECISION_NEEDLES = (
        ("a draft the maintainer confirms by merging, not backdated",
         "Draft, confirmed by merging. This record was prepared for the project maintainer. The maintainer confirms it "
         "by merging the pull request that adds it to main; before that merge it is not a decision. The decision instant "
         "below is the maintainer's; it is not backdated."),
        ("the decision-maker, by role", "Decision-maker: the project maintainer."),
        ("the exact file name and hash", f"(quantum_pcp_continuation_IX_codex_agents.pdf, SHA-256 {SHA})"),
        ("its page count and size", "(216 pages, 1,843,043 bytes)"),
        ("an unreviewed archival snapshot, as an exception", "as an unreviewed archival snapshot, as an exception"),
        ("these exact bytes only, no precedent",
         "The exception is restricted to these exact bytes and sets no precedent for any later file, including a revised version of this one."),
        ("the provenance wording", "Maintainer provenance is declared, not independently authenticated."),
        ("credentials not validated", "those credentials have not been cryptographically validated"),
        ("not an OpenAI publication, not specialist-reviewed",
         "It is not an OpenAI publication or endorsement, and has not been reviewed by a specialist."),
        ("the volume's own status line", STATUS),
        ("the earlier exposure", "Volume IX is not the first public occurrence of that mathematics"),
        ("earlier exposure is not permission", "That earlier exposure is not permission to publish this file"),
        ("no independence inferred", "its independence from the earlier volumes has not been established, and none is inferred"),
        ("no complete proof located", "No passage was located that states and proves any open step in full as formalised."),
        ("two near-proofs and three partial overlaps, in the decision itself",
         "knowing that it nearly proves two open steps (S108 and S109) and partially overlaps three others (S043, S096 and S097)."),
        ("S108 a near-proof by routine adaptation and assembly, pages 49-50, reverse split not printed",
         "Near-proof. S108: a near-proof by routine adaptation and assembly, pages 49–50. The proof of Lemma 21.1 on page 50 "
         "prints one compression bound and the weighted norm estimate behind it; the reverse split the step also needs is "
         "not printed, and is obtained by rerunning that displayed norm estimate with the other split, then choosing the "
         "parameters. Pages 55, 187 and 203 are supporting context only, not the location of the step's bound. It is not "
         "printed in full in the volume and is not a checked proof."),
        ("S109 a near-proof with pages", "S109: a near-proof, pages 49–50 (Lemma 21.1, stated for a projective pinching, a special case of the step), with a version for one reset channel on page 187."),
        ("the partial overlaps with pages", "Partial overlap. S043 (pages 36, 63, 67, 73, 90, 202), "
                                            "S096 (pages 32, 36, 48) and S097 (pages 36, 63, 67, 73, 90, 202)"),
        ("the related steps", "S037 (pages 35, 45), S048 (pages 126, 133, 136), S101 (pages 32, 48, 59, 84, 119, 123), "
                              "S110 (pages 13–22, 212) and S111 (pages 33, 46, 50–51, 53, 203)"),
        ("the remaining open steps", "No direct proof located for S047, S055, S057, S070, S076, S077 and S112."),
        ("all 17 open steps at that main", "against the 17 open steps at main 129c52c (S037, S043, S047, S048, S055, S057, S070, "
                                           "S076, S077, S096, S097, S101, S108, S109, S110, S111, S112)"),
        ("the audit's limits", "It makes no universal claim that no other informal argument in the volume could help an open step."),
        ("every rule unchanged",
         "All verification, admission, definition sign-off, lane, cap (the five-note and fifteen-map-entry caps), count "
         "and provenance rules are unchanged"),
        ("no count, credit, slot or status", "Publication creates no map entry, idea note, lane slot, builder eligibility, "
                                             "reviewed status, founding step, proof count or credit."),
        ("outside counts, credit and every ledger", "outside every proof count and every credit total, and is not added to any volumes ledger"),
        ("the provenance note: S108 and S109 both near-proofs in Volume IX",
         "contains a near-proof of S109 and a near-proof of S108 by routine adaptation and assembly (its reverse split is "
         "not printed; it is obtained by rerunning the displayed norm estimate on pages 49–50)."),
        ("formal proof credit follows the verified Lean proof",
         "Formal proof credit for S108 and for S109 follows the verified Lean proof: it goes to the contributor whose Lean proof passes the ordinary verification route"),
        ("no proof badge, no attribution from a title", "The volume receives no proof badge, and attribution is never changed because of a paper's title."),
        ("no rediscovery claim", "not described as an independent rediscovery or an uncoached test unless that is supported"))


def decision_wording(text):
    """Every wording check on the decision text (tags removed), as (description, ok, detail)."""
    T = plain(text)
    out = [(f"3. the decision says: {desc}", norm(needle) in T, needle) for desc, needle in DECISION_NEEDLES]
    lst = T[T.index("Near-proof."):T.index("Limits of the audit")] if "Near-proof." in T and "Limits of the audit" in T else ""
    partial = lst[lst.index("Partial overlap."):lst.index("Related material.")] if "Partial overlap." in lst and "Related material." in lst else ""
    out.append(("3. every open step is graded exactly once in the overlap list",
                lst != "" and all(len(re.findall(rf"\b{s}\b", lst)) == 1 for s in
                                  "S037 S043 S047 S048 S055 S057 S070 S076 S077 S096 S097 S101 S108 S109 S110 S111 S112".split()), ""))
    out.append(("3. S108 is not among the partial overlaps, and nothing calls it a complete or verbatim proof",
                partial != "" and "S108" not in partial and not S108_WRONG.search(T)
                and "nearly proves one open step" not in T and "partially overlaps four" not in T,
                S108_WRONG.search(T) and S108_WRONG.search(T).group(0)))
    return out


for desc, okay, detail in decision_wording(decision):
    check(desc, okay, detail)
# Negative: the superseded decision wording (one near-proof, S108 among four partial overlaps) is refused.
OLD_DECISION = (decision
                .replace("knowing that it nearly proves two open steps (S108 and S109) and partially overlaps three others\n"
                         "      (S043, S096 and S097).", "knowing that it nearly proves one open step and partially overlaps four others.")
                .replace("<li><b>Partial overlap.</b> <b>S043</b>", "<li><b>Partial overlap.</b> <b>S108</b> (pages 49–50, 55, 187, 203), <b>S043</b>"))
failed = {d for d, ok, _ in decision_wording(OLD_DECISION) if not ok}
check("3. negative: the superseded decision wording (S108 a partial overlap; one near-proof, four partial overlaps) fails",
      OLD_DECISION != decision and {"3. the decision says: two near-proofs and three partial overlaps, in the decision itself",
                                    "3. the decision says: the partial overlaps with pages",
                                    "3. S108 is not among the partial overlaps, and nothing calls it a complete or verbatim proof"} <= failed,
      sorted(failed))
check("3. the decision shows the three hashes and links the file, both earlier decisions and the page",
      f'id="decision-ix-sha256">{SHA}<' in decision and f'id="earlier-sha256">{EARLIER_SHA}<' in decision
      and f'id="earlier-viii-sha256">{VIII_SHA}<' in decision and f'href="volumes/{NAME}"' in decision
      and 'href="volumes-decision.html"' in decision and 'href="volumes-viii-decision.html"' in decision
      and 'href="volumes.html#volume-ix"' in decision)
check("3. the decision uses the volumes page's navigation entry and links no step",
      'chrome("volumes.html")' in decision and "step.html" not in decision)
check("3. the earlier decisions are left as they were (neither names this file's hash)",
      all(SHA not in (ROOT / "docs" / f).read_text() and "continuation_IX" not in (ROOT / "docs" / f).read_text()
          for f in ("volumes-decision.html", "volumes-viii-decision.html", "volumes-viii-ledger-decision.html")))

# 4. Nothing that builds the feed, no step or admission record, no statement file and no ledger or data
#    file names this file or its hash; the ledgers and question files are unchanged.
watched = [ROOT / "steps.json", ROOT / "step-issues.json", *sorted((ROOT / "scripts").glob("*")),
           *sorted((ROOT / "admissions").glob("*")), ROOT / "QPCP" / "Statements.lean",
           *sorted((ROOT / "docs" / "volumes").glob("*.csv")), *sorted((ROOT / "docs" / "volumes").glob("*.json")),
           ROOT / "docs" / "volumes-ledger.html", ROOT / "docs" / "volumes-questions.html", *sorted((ROOT / "research").rglob("*"))]
watched = sorted({p for p in watched if p.is_file()})


def names_ix(p):
    text = p.read_bytes().decode("utf-8", errors="replace")
    return "continuation_IX" in text or SHA in text


hits = [str(p.relative_to(ROOT)) for p in watched if names_ix(p)]
check("4. no feed builder, step or admission record, statement file, ledger or data file names the Volume IX file or hash",
      not hits and (ROOT / "scripts" / "build_status.py") in watched and (ROOT / "docs" / "volumes" / "ledger.json") in watched
      and (ROOT / "docs" / "volumes" / "ledger-viii.json") in watched and (ROOT / "QPCP" / "Statements.lean") in watched, hits)
changed = {f: hashlib.sha256((ROOT / f).read_bytes()).hexdigest() for f in UNCHANGED
           if hashlib.sha256((ROOT / f).read_bytes()).hexdigest() != UNCHANGED[f]}
check("4. the ledger files, the ledger page and generator, the Volume VIII ledger decision and the questions files are unchanged",
      not changed, changed)
check("4. the PDF is not under QPCP/ or research/", not REL.startswith(("QPCP/", "research/")))

owner = re.search(r'owner:\s*"([^"]+)"', (ROOT / "docs" / "assets" / "site.js").read_text()).group(1)
stem = re.match(r"[A-Za-z]+", owner).group(0)
for name, text in (("volumes.html", page), ("volumes-ix-decision.html", decision)):
    visible = re.sub(r"<[^>]+>", " ", text)
    check(f"5. {name}: no maintainer account or name, no email address, no local home path",
          owner.lower() not in text.lower() and stem.lower() not in text.lower()
          and not re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", visible) and "/Users/" not in text and "/home/" not in text
          and "/private/" not in text)
print(f"{'FAILED' if fails else 'passed'}: {fails} failure(s)")
sys.exit(1 if fails else 0)
