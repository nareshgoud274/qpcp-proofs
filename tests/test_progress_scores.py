#!/usr/bin/env python3
"""The volumes' own progress scores stay inside their own sections of the Research volumes page.

A manuscript's cover may print an informal self-assessment of the form "N/100". The site quotes it only inside that
volume's own section of docs/volumes.html, with the manuscript's qualification; it is not a measure the site adopts
and not a progress figure for the project.

  1. Each allowed score appears in its own volume section exactly once, and in no other section of the page.
  2. No score of the form "N/100" appears anywhere else in the repository's tracked text files: not in the feed
     builder or its fixtures, the homepage (docs/index.html, docs/assets/site.js), README, the index block at the top
     of docs/volumes.html, another volume's section, a decision page, the workflow or any data file. Only this test
     and the per-volume tests (which pin the quotation) may contain it.
  Negative cases, on copies of the text: the score inserted into the index block, into another volume's section,
  into the homepage, into a decision page or into a feed fixture must each fail.
"""
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# section anchor -> the one score it may quote
ALLOWED = {"volume-xv": "10/100", "volume-xvi": "12/100"}
TEST_FILES = {"tests/test_progress_scores.py", "tests/test_volume_xv.py", "tests/test_volume_xvi.py"}
SCORE = re.compile(r"(?<![\d/])\d{1,3}\s*/\s*100(?!\d)")
fails = 0


def check(desc, okay, detail=""):
    global fails
    fails += not okay
    print(f"  {'ok  ' if okay else 'FAIL'}  {desc}" + ("" if okay else f": {str(detail)[:400]}"))


def section(text, anchor):
    start = text.find(f'<h2 id="{anchor}"')
    if start < 0:
        return None
    ends = [i for i in (text.find("<h2", start + 1), text.find("</main>", start + 1)) if i >= 0]
    return text[start:min(ends)] if ends else None


def page_problems(page):
    out = []
    rest = page
    for anchor, score in ALLOWED.items():
        sec = section(page, anchor)
        if sec is None:
            out.append(f"section {anchor} missing")
            continue
        found = SCORE.findall(re.sub(r"\s+", " ", sec))
        if [re.sub(r"\s", "", f) for f in found] != [score]:
            out.append(f"{anchor}: {found}")
        rest = rest.replace(sec, "", 1)
    if SCORE.search(rest):
        out.append(f"elsewhere on the page: {SCORE.search(rest).group(0)}")
    return out


def tracked_text():
    names = subprocess.run(["git", "-C", str(ROOT), "ls-files"], capture_output=True, text=True).stdout.split("\n")
    out = {}
    for n in names:
        p = ROOT / n
        if not n or n in TEST_FILES or n.endswith(".pdf") or not p.is_file() or p.stat().st_size > 8_000_000:
            continue
        b = p.read_bytes()
        if b"\0" in b[:4096]:
            continue
        out[n] = b.decode("utf-8", errors="replace")
    return out


def repo_problems(files):
    out = []
    for n, text in files.items():
        if n == "docs/volumes.html":
            out += [f"{n}: {x}" for x in page_problems(text)]
        elif SCORE.search(text):
            out.append(f"{n}: {SCORE.search(text).group(0)}")
    return out


files = tracked_text()
check("0. the page, the homepage, the site script, the feed builder and the README are among the scanned files",
      all(f in files for f in ("docs/volumes.html", "docs/index.html", "docs/assets/site.js", "scripts/build_status.py", "README.md")),
      [f for f in ("docs/volumes.html", "docs/index.html", "docs/assets/site.js", "scripts/build_status.py", "README.md") if f not in files])
check(f"0. {len(files)} tracked text files scanned, including the feed fixtures under tests/",
      any(n.startswith("tests/research_fixtures/") for n in files) or not (ROOT / "tests" / "research_fixtures").exists())
problems = repo_problems(files)
check("1-2. each score only once, in its own volume section; no score anywhere else", not problems, problems)

page = files["docs/volumes.html"]
nav = re.search(r'<nav id="volumes-index".*?</nav>', page, re.S).group(0)
first = next(iter(ALLOWED.values()))
for label, mutate in (
        ("the score in the index block", lambda f: {**f, "docs/volumes.html": page.replace(nav, nav.replace("</ul>", f"<li>{first}</li></ul>"), 1)}),
        ("the score in the Volume XIII section", lambda f: {**f, "docs/volumes.html": page.replace(
            '<li id="volume-xiii-ledger">', f'<li>Current progress: {first}</li><li id="volume-xiii-ledger">', 1)}),
        ("the score twice in its own section", lambda f: {**f, "docs/volumes.html": page.replace(
            '<li id="volume-xv-ledger">', f'<li>{first}</li><li id="volume-xv-ledger">', 1)}),
        ("another score in the Volume XV section", lambda f: {**f, "docs/volumes.html": page.replace(
            '<li id="volume-xv-ledger">', '<li>Progress: 12 / 100</li><li id="volume-xv-ledger">', 1)}),
        ("the score on the homepage", lambda f: {**f, "docs/index.html": f["docs/index.html"] + f"\n<p>Progress {first}</p>"}),
        ("the score in the site script", lambda f: {**f, "docs/assets/site.js": f["docs/assets/site.js"] + f"\n// {first}\n"}),
        ("the score in the feed builder", lambda f: {**f, "scripts/build_status.py": f["scripts/build_status.py"] + f"\n# {first}\n"}),
        ("the score in a feed fixture", lambda f: {**f, "tests/research_fixtures/x.json": f'{{"progress": "{first}"}}'}),
        ("the score in a decision page", lambda f: {**f, "docs/volumes-xv-decision.html": f.get("docs/volumes-xv-decision.html", "") + first})):
    check(f"negative: {label} fails", bool(repo_problems(mutate(files))))
print(f"{'FAILED' if fails else 'passed'}: {fails} failure(s)")
sys.exit(1 if fails else 0)
