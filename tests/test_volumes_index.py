#!/usr/bin/env python3
"""The index block at the top of the Research volumes page (docs/volumes.html): one list of every published
volume, in order, with titles, page counts and links only.

  1. There is exactly one block (<nav id="volumes-index">), after the page heading and before the Volumes I–VII
     download link and every volume section.
  2. It lists exactly the published PDFs: the set of docs/volumes/*.pdf that Git tracks (git ls-files) equals
     the set the block links, one item each, in the order I–VII, VIII, IX, XI, XII, XIII, XV, XVI.
  3. Every link resolves: each PDF link to a tracked file; each section link to an id on this page (the volume
     sections, or the I–VII status paragraph beside its download); each decision link to an existing decision
     page that links back to this page.
  4. Page counts as stated: each item's count is the pinned value, equals the page count recorded in the PDF's
     own bytes (the /Count of its root /Pages object), and equals the count in that volume's own download link
     further down the page.
  5. The volume sections below appear in the same order as the block.
  6. Nothing but titles, page counts, links and one marker: the block's text, tags removed, is exactly
     "Published volumes" followed by one "Volume(s) N: PDF, P pages · section · decision" item per volume, where
     a volume published as a working draft (Volume XV) carries " · working draft" after its page count and no
     other item does, and no word that would make a claim (proved, verified, reviewed, overlap, credit, step and
     the like) appears in it.
  Negative cases, on copies of the page text and with a fake tracked-file list: a dropped item, an extra item
  for an untracked file, a wrong page count, a claim word, a broken anchor, a broken decision link, a reordered
  list, a dropped or misplaced "working draft" marker and any other marker must each fail.
"""
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# (title, PDF file name, pages, section anchor, decision page), in the order the block must list them.
VOLUMES = (
    ("Volumes I–VII", "quantum_pcp_research_volumes_I_VII_openai_agents.pdf", 270, "download-status", "volumes-decision.html"),
    ("Volume VIII", "quantum_pcp_continuation_VIII_openai_agents.pdf", 198, "volume-viii", "volumes-viii-decision.html"),
    ("Volume IX", "quantum_pcp_continuation_IX_codex_agents.pdf", 216, "volume-ix", "volumes-ix-decision.html"),
    ("Volume XI", "quantum_pcp_continuation_XI_codex_agents.pdf", 178, "volume-xi", "volumes-xi-decision.html"),
    ("Volume XII", "quantum_pcp_continuation_XII.pdf", 10, "volume-xii", "volumes-xii-decision.html"),
    ("Volume XIII", "quantum_pcp_continuation_XIII.pdf", 270, "volume-xiii", "volumes-xiii-decision.html"),
    ("Volume XV", "quantum_pcp_continuation_XV_recovered_working.pdf", 132, "volume-xv", "volumes-xv-decision.html"),
    ("Volume XVI", "quantum_pcp_continuation_XVI_final.pdf", 165, "volume-xvi", "volumes-xvi-decision.html"),
)
# The one marker the block may carry, and the volumes that carry it (each a working draft by its own account).
MARKER = "working draft"
MARKED = {"Volume XV"}
CLAIM_WORDS = re.compile(r"prov|verif|review|overlap|credit|step|lean|check|endors|unresolved|refut|near|partial|"
                         r"proof|ledger|count|status|exception|sha|hash", re.I)
fails = 0


def check(desc, okay, detail=""):
    global fails
    fails += not okay
    print(f"  {'ok  ' if okay else 'FAIL'}  {desc}" + ("" if okay else f": {str(detail)[:400]}"))


def plain(html):
    return " ".join(re.sub(r"<[^>]+>", "", html).split())


def tracked_pdfs():
    out = subprocess.run(["git", "-C", str(ROOT), "ls-files", "docs/volumes/*.pdf"], capture_output=True, text=True).stdout
    return {Path(p).name for p in out.split()}


def pdf_pages(name):
    data = (ROOT / "docs" / "volumes" / name).read_bytes()
    counts = [int(x) for x in re.findall(rb"/Type\s*/Pages\b[^>]*?/Count\s+(\d+)", data)]
    counts += [int(x) for x in re.findall(rb"/Count\s+(\d+)[^>]*?/Type\s*/Pages\b", data)]
    return max(counts) if counts else None


def block_of(page):
    blocks = re.findall(r'<nav id="volumes-index"[^>]*>.*?</nav>', page, re.S)
    return blocks


ITEM = re.compile(r'<li>([^<:]+): <a href="volumes/([^"]+)">PDF</a>, (\d+) pages · (?:(working draft) · )?<a href="#([^"]+)">section</a> · '
                  r'<a href="([^"#/]+\.html)">decision</a></li>')


def index_checks(page, tracked):
    """Every check on the block, as (description, ok, detail)."""
    out = []
    blocks = block_of(page)
    out.append(("1. exactly one index block", len(blocks) == 1, len(blocks)))
    if len(blocks) != 1:
        return out
    block = blocks[0]
    at = page.index(block)
    first_section = min(page.index(f'<h2 id="{v[3]}"') for v in VOLUMES if f'<h2 id="{v[3]}"' in page) \
        if any(f'<h2 id="{v[3]}"' in page for v in VOLUMES) else len(page)
    out.append(("1. it comes after the page heading and before the I–VII download link and every volume section",
                page.index("<h1>") < at < page.index('<p><a href="volumes/quantum_pcp_research_volumes_I_VII') and at < first_section,
                at))
    items = ITEM.findall(block)
    n_li = block.count("<li")
    out.append(("2. every list item has the title, PDF link, page count, section link and decision link form",
                len(items) == n_li, (len(items), n_li)))
    linked = [i[1] for i in items]
    out.append(("2. the block links exactly the tracked PDFs, one item each",
                set(linked) == tracked and len(linked) == len(set(linked)), (sorted(linked), sorted(tracked))))
    out.append(("2. in the order I–VII, VIII, IX, XI, XII, XIII, XV, XVI, with those titles",
                [(i[0], i[1]) for i in items] == [(v[0], v[1]) for v in VOLUMES], [(i[0], i[1]) for i in items]))
    by_name = {v[1]: v for v in VOLUMES}
    out.append(("6. the working-draft marker is on exactly the marked volumes",
                {i[0] for i in items if i[3]} == MARKED, sorted(i[0] for i in items if i[3])))
    for title, name, pages, _marker, anchor, dec in items:
        v = by_name.get(name)
        out.append((f"3. {title}: the PDF link resolves to a tracked file", name in tracked and (ROOT / "docs" / "volumes" / name).is_file(), name))
        out.append((f"3. {title}: the section link resolves to an id on this page", f'id="{anchor}"' in page and (v is None or anchor == v[3]), anchor))
        dp = ROOT / "docs" / dec
        out.append((f"3. {title}: the decision link resolves to its decision page, which links back to this page",
                    dp.is_file() and (v is None or dec == v[4]) and 'href="volumes.html' in dp.read_text(), dec))
        stated = int(pages)
        own = re.search(rf'<a href="volumes/{re.escape(name)}">[^<]*\(PDF, (\d+) pages', page)
        out.append((f"4. {title}: {stated} pages is the pinned count, the count in the PDF's bytes and the count in its own download link",
                    v is not None and stated == v[2] and (not (ROOT / "docs" / "volumes" / name).is_file() or stated == pdf_pages(name))
                    and own is not None and int(own.group(1)) == stated, (stated, v and v[2], own and own.group(1))))
    anchors = [v[3] for v in VOLUMES[1:]]
    pos = [page.find(f'<h2 id="{a}"') for a in anchors]
    out.append(("5. the volume sections appear in the same order as the block, after the I–VII part",
                all(p >= 0 for p in pos) and pos == sorted(pos) and page.index('id="download-status"') < pos[0], pos))
    text = plain(block)
    expected = "Published volumes " + " ".join(
        f"{t}: PDF, {p} pages · {MARKER + ' · ' if t in MARKED else ''}section · decision" for t, _, p, _, _ in VOLUMES)
    out.append(("6. the block's text is exactly titles, page counts and link labels", text == expected, text))
    out.append(("6. no claim word appears in the block", not CLAIM_WORDS.search(text), CLAIM_WORDS.search(text) and CLAIM_WORDS.search(text).group(0)))
    return out


page = (ROOT / "docs" / "volumes.html").read_text()
tracked = tracked_pdfs()
check("0. the tracked PDFs are the eight published files", tracked == {v[1] for v in VOLUMES}, sorted(tracked))
for desc, okay, detail in index_checks(page, tracked):
    check(desc, okay, detail)

block = (block_of(page) or [""])[0]
items = re.findall(r"      <li>.*?</li>\n", block)


def negative(label, mutated, tracked_set=tracked):
    failed = [d for d, ok, _ in index_checks(mutated, tracked_set) if not ok]
    check(f"negative: {label} fails", bool(failed), failed)


if block and len(items) == len(VOLUMES):
    negative("an item dropped", page.replace(items[4], "", 1))
    negative("an extra item for an untracked file", page.replace(
        items[5], items[5] + items[5].replace("XIII", "XIV"), 1))
    negative("a tracked PDF missing from the block", page, tracked | {"quantum_pcp_continuation_XIV.pdf"})
    negative("a wrong page count", page.replace(items[2], items[2].replace("216 pages", "215 pages"), 1))
    negative("a claim word", page.replace(items[1], items[1].replace("198 pages", "198 pages, reviewed"), 1))
    negative("a claim word in the heading", page.replace("<b>Published volumes</b>", "<b>Published and verified volumes</b>", 1))
    negative("a broken section anchor", page.replace(items[3], items[3].replace('href="#volume-xi"', 'href="#volume-x"'), 1))
    negative("a broken decision link", page.replace(items[3], items[3].replace("volumes-xi-decision.html", "volumes-x-decision.html"), 1))
    negative("a reordered list", page.replace(items[3] + items[4], items[4] + items[3], 1))
    negative("the block moved below the volume sections", page.replace(block, "", 1).replace("</main>", block + "</main>", 1))
    negative("a second block", page.replace(block, block + "\n" + block, 1))
    negative("the working-draft marker dropped", page.replace(items[6], items[6].replace(" · working draft", "", 1), 1))
    negative("the working-draft marker on another volume", page.replace(items[5], items[5].replace("270 pages · ", "270 pages · working draft · ", 1), 1))
    negative("another marker in place of it", page.replace(items[6], items[6].replace("working draft", "final", 1), 1))
else:
    check("negative cases could run (the block has one item per volume)", False, len(items))
print(f"{'FAILED' if fails else 'passed'}: {fails} failure(s)")
sys.exit(1 if fails else 0)
