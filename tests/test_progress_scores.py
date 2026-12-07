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
  3. Both checks are made twice: on the source text, and on its displayed text (read with the standard library's
     HTML parser, html.parser, which respects quoted attributes: tags removed, inline elements joined, comments,
     scripts and styles dropped, HTML entities decoded, whitespace collapsed), so that a score
     written as "10&#47;100" or "<span>12</span>/100" is caught where a source scan alone would miss it. In the two
     permitted sections the quotation must still be found exactly once in both forms (REVIEW322 R1). Two
     stricter readings are checked as well: every tag removed with no gap, with Markdown emphasis marks and
     invisible format characters removed ("12/1<ins>0</ins>0", "**12**/100"); and attribute values such as alt
     and title, where no score may appear at all. The displayed text, a parsed no-gap reading and the attribute
     values come from the parser, so markup inside a score, such as
     <p>Progress: 10<span title="x > y">/</span>100</p>, cannot hide it (REVIEW322-R2 R1); the raw-source scan and
     the regex no-gap reading are kept as well. This is a check of the tracked source; it does not show that
     arbitrary JavaScript-generated output is free of scores.
  4. A feed built offline with the real scripts/build_status.py (stand-in GitHub data, as in
     test_feed_archive_io.py) contains no score, in its JSON text or in its decoded and displayed strings.
  Negative cases, on in-memory copies of the text: the score inserted into the index block, into another volume's
  section, into the homepage, into a decision page or into a feed fixture must each fail, in its literal,
  entity-encoded and tag-split forms; a second, encoded score in a permitted section must fail; and a score
  placed in the built feed must fail.
"""
import copy
import html
from html.parser import HTMLParser
import importlib.util
import io
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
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


INLINE = ("a abbr b bdi bdo cite code data dfn em i kbd mark q s samp small span strong sub sup time u var wbr "
          "font").split()


class _Reader(HTMLParser):
    """One pass of the standard library's HTML parser (quoted attributes respected, entities decoded): the
    displayed text (inline tags joined, other tags a space), the text with every tag removed with no gap, and the
    attribute values. Comments are dropped, and so are the contents of script and style elements."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.shown, self.nogap, self.attrs, self.skip = [], [], [], 0

    def _tag(self, tag, attrs=()):
        self.shown.append("" if tag in INLINE else " ")
        self.attrs += [v for _, v in attrs if v is not None]

    def handle_starttag(self, tag, attrs):
        self._tag(tag, attrs)
        if tag in ("script", "style"):
            self.skip += 1

    def handle_startendtag(self, tag, attrs):
        self._tag(tag, attrs)

    def handle_endtag(self, tag):
        self._tag(tag)
        if tag in ("script", "style") and self.skip:
            self.skip -= 1

    def handle_data(self, data):
        if not self.skip:
            self.shown.append(data)
            self.nogap.append(data)


def read(text):
    """Parse with html.parser. A "<![" (a marked section in SGML, a lookbehind in a Python regex) is read as text
    first: some Python versions raise on it and others hide what follows as a bogus comment, and reading it as
    text can only show more, never less. Any other parser error stops the test (it fails closed)."""
    r = _Reader()
    try:
        r.feed(text.replace("<![", "&lt;!["))
        r.close()
    except Exception as e:  # noqa: BLE001 - fail closed, naming the cause
        raise RuntimeError(f"html.parser could not read the text: {e!r}") from e
    return r


def displayed(text):
    """The text a reader sees, read by html.parser: comments, scripts and styles dropped, inline tags joined (no
    gap), other tags a space, entities decoded (named and numeric), whitespace collapsed."""
    return re.sub(r"\s+", " ", "".join(read(text).shown))


INVISIBLE = re.compile("[\u00ad\u200b-\u200f\u2060-\u2064\ufeff]")


def joined(text):
    """A stricter reading, kept from before as a conservative regex reading: every tag removed with no gap (so a
    block tag cannot split a score either), Markdown emphasis and code marks removed, entities decoded, invisible
    format characters removed."""
    t = html.unescape(re.sub(r"<[^>]*>", "", text))
    t = INVISIBLE.sub("", re.sub(r"[*_`]", "", t))
    return re.sub(r"\s+", " ", t)


def parsed_joined(text):
    """The same strict reading made by html.parser (quoted attributes respected): every tag removed with no gap,
    comments, scripts and styles dropped, Markdown marks and invisible format characters removed."""
    t = INVISIBLE.sub("", re.sub(r"[*_`]", "", "".join(read(text).nogap)))
    return re.sub(r"\s+", " ", t)


def attributes(text):
    """Attribute values (alt, title, aria-label, ...), which a reader may also see, read by html.parser and
    decoded."""
    return INVISIBLE.sub("", " | ".join(read(text).attrs))


def forms(text):
    """The source text and the readings of it a reader may see: a score must be absent from (or exactly placed
    in) each."""
    return (("source", re.sub(r"\s+", " ", text)), ("displayed", displayed(text)), ("joined", joined(text)),
            ("parsed joined", parsed_joined(text)), ("attributes", attributes(text)))


def page_problems(page):
    out = []
    rest = page
    for anchor, score in ALLOWED.items():
        sec = section(page, anchor)
        if sec is None:
            out.append(f"section {anchor} missing")
            continue
        for form, t in forms(sec):
            found = SCORE.findall(t)
            if [re.sub(r"\s", "", f) for f in found] != ([] if form == "attributes" else [score]):
                out.append(f"{anchor} ({form}): {found}")
        rest = rest.replace(sec, "", 1)
    for form, t in forms(rest):
        if SCORE.search(t):
            out.append(f"elsewhere on the page ({form}): {SCORE.search(t).group(0)}")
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
        else:
            out += [f"{n} ({form}): {SCORE.search(t).group(0)}" for form, t in forms(text) if SCORE.search(t)]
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
ENCODED, SPLIT = "10&#47;100", "<span>12</span>/100"  # the two reproductions in REVIEW322 R1
QUOTED_GT = '<p>Progress: 10<span title="x > y">/</span>100</p>'  # the reproduction in REVIEW322-R2 R1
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

# The displayed-text check: each reproduction of R1 in a forbidden location fails; the allowed quotations pass.
check("3. the source scan alone misses both reproductions (the displayed-text check is what catches them)",
      not any(SCORE.search(x) for x in (ENCODED, SPLIT)) and all(SCORE.search(displayed(x)) for x in (ENCODED, SPLIT)))
for form in (ENCODED, SPLIT, "10&#x2F;100", "1<em>2</em>&sol;100", "12/1<ins>0</ins>0", "**12**/100",
             "10\u200b/100", '<img src="x.png" alt="10&#47;100">', '10<span title="x > y">/</span>100'):
    for label, mutate in (
            ("the volumes index block", lambda f: {**f, "docs/volumes.html": page.replace(
                nav, nav.replace("</ul>", f"<li>Progress: {form}</li></ul>"), 1)}),
            ("the Volume XIII section", lambda f: {**f, "docs/volumes.html": page.replace(
                '<li id="volume-xiii-ledger">', f'<li>Progress: {form}</li><li id="volume-xiii-ledger">', 1)}),
            ("the Volume XVI section, as a second score", lambda f: {**f, "docs/volumes.html": page.replace(
                '<li id="volume-xvi-ledger">', f'<li>Progress: {form}</li><li id="volume-xvi-ledger">', 1)}),
            ("the homepage", lambda f: {**f, "docs/index.html": f["docs/index.html"].replace(
                "</main>", f"<p>Progress: {form}</p></main>", 1)}),
            ("the README", lambda f: {**f, "README.md": f["README.md"] + f"\nProgress: {form}\n"})):
        m = mutate(files)
        check(f"negative: {form!r} in {label} fails", m != files and bool(repo_problems(m)), repo_problems(m)[:2])
# REVIEW322-R2 R1: a quoted ">" inside an attribute must not end the tag for the readings. The exact fragment,
# inserted where the reviewer's probe put it: before the homepage's </main>, and as a second score inside the
# Volume XVI section.
check("3. html.parser reads the REVIEW322-R2 fragment as 'Progress: 10/100' (displayed and parsed no-gap) with "
      "the attribute value 'x > y'",
      displayed(QUOTED_GT).strip() == "Progress: 10/100" and parsed_joined(QUOTED_GT).strip() == "Progress: 10/100"
      and attributes(QUOTED_GT) == "x > y", (displayed(QUOTED_GT), parsed_joined(QUOTED_GT), attributes(QUOTED_GT)))
for label, mutate in (
        ("before the homepage's </main>", lambda f: {**f, "docs/index.html": f["docs/index.html"].replace(
            "</main>", QUOTED_GT + "</main>", 1)}),
        ("in the Volume XVI section, as a second score", lambda f: {**f, "docs/volumes.html": page.replace(
            '<li id="volume-xvi-ledger">', QUOTED_GT + '<li id="volume-xvi-ledger">', 1)})):
    m = mutate(files)
    check(f"negative (REVIEW322-R2): {QUOTED_GT!r} {label} fails", m != files and bool(repo_problems(m)),
          repo_problems(m)[:2])
check("3. the allowed quotations pass in every form", not page_problems(page), page_problems(page))
for anchor, score in ALLOWED.items():
    check(f"3. the {anchor} quotation is found in the displayed text of its section",
          [re.sub(r"\s", "", x) for x in SCORE.findall(displayed(section(page, anchor) or ""))] == [score])
check("3. the displayed text decodes numeric and named entities and joins inline elements",
      displayed("<p>a&#47;b &amp; <span>c</span>d<!-- 9/100 --><script>'8/100'</script></p>") == " a/b & cd ",
      displayed("<p>a&#47;b &amp; <span>c</span>d<!-- 9/100 --><script>'8/100'</script></p>"))


# ---------------------------------------------------------------- 4. a feed built offline

sys.path.insert(0, str(ROOT / "tests"))
import hermetic_git  # noqa: E402

hermetic_git.isolate("qpcp-progress-scores-")
NOW = datetime(2026, 12, 2, 12, 0, 0, tzinfo=timezone.utc)


class FixedDatetime(datetime):
    @classmethod
    def now(cls, tz=None):
        return NOW if tz else NOW.replace(tzinfo=None)


def stand_in_api(steps, proofs):
    """Fixed GitHub data (the shape of test_feed_archive_io.py's stand-in): a claim, a report, a proposal, an open
    pull request with its files, a release, and a merged pull request for every contribution commit."""
    open_steps = [x["id"] for x in steps if x["id"] not in proofs] or ["S001"]

    def issue(n, title, labels, assignees=()):
        return {"number": n, "title": title, "state": "open", "labels": [{"name": l} for l in labels],
                "html_url": f"https://example.invalid/issues/{n}", "assignees": [{"login": a} for a in assignees],
                "created_at": "2026-11-20T00:00:00Z", "updated_at": "2026-11-21T00:00:00Z",
                "user": {"login": f"user{n}"}, "body": ""}
    issues = [issue(9001, f"{open_steps[0]}: claimed", ("step", "claimed"), ("holder",)),
              issue(9002, f"report {open_steps[0]}: a typo", ("report",)), issue(9003, "Proposal: one", ("proposal",))]
    pulls = [{"number": 9100, "user": {"login": "holder"}, "title": f"Prove {open_steps[0]}",
              "html_url": "https://example.invalid/pull/9100", "base": {"ref": "main"},
              "created_at": "2026-11-22T00:00:00Z", "head": {"sha": "0" * 40}, "draft": False}]
    releases = [{"tag_name": "v-test", "name": "Test release", "published_at": "2026-11-01T00:00:00Z",
                 "html_url": "https://example.invalid/releases/v-test", "body": "notes"}]

    def api(path, token, repo):
        if path.startswith("/commits/") and path.endswith("/pulls"):
            sha = path.split("/")[2]
            return [{"number": int(sha[:4], 16), "html_url": f"https://example.invalid/pull/{sha[:7]}",
                     "merged_at": "2026-11-15T00:00:00Z", "base": {"ref": "main"}, "user": {"login": "prover"}}]
        if path == "/pulls?state=open":
            return copy.deepcopy(pulls)
        if re.fullmatch(r"/pulls/\d+/files", path):
            return [{"filename": f"QPCP/Proofs/{open_steps[0]}.lean", "status": "added"}]
        if path == "/issues?state=all":
            return copy.deepcopy(issues)
        if re.fullmatch(r"/issues/\d+/comments", path):
            return [{"user": {"login": "holder"}, "created_at": "2026-11-25T00:00:00Z", "body": "working"}]
        if path == "/releases":
            return copy.deepcopy(releases)
        raise AssertionError(f"unexpected API path in the stand-in: {path}")

    def api_one(path, token, repo):
        return {"author": {"login": "committer"}, "commit": {"author": {"name": "Committer"}}}
    return api, api_one


def build_feed():
    """Clone HEAD, load the clone's scripts/build_status.py from its file and run its main(); return the feed."""
    base = Path(hermetic_git.BASE)
    clone = base / "clone"
    subprocess.run(["git", "clone", "-q", "--no-hardlinks", str(ROOT), str(clone)], check=True, capture_output=True)
    items = []
    for line in hermetic_git.git(clone, "ls-tree", "HEAD", "--", "QPCP/Proofs/", "QPCP/Refutations/").splitlines():
        meta, path = line.split("\t", 1)
        if path.endswith(".lean"):
            kind = "proof" if path.startswith("QPCP/Proofs/") else "refutation"
            ns = "QPCP.Proof" if kind == "proof" else "QPCP.Refutation"
            items.append({"kind": kind, "id": Path(path).stem, "declaration": f"{ns}.{Path(path).stem}",
                          "path": path, "blob": meta.split()[2], "verdict": "ACCEPTED", "statementDigest": "d" * 64,
                          "dependsOn": [], "statementPath": "QPCP/Statements.lean", "statementLine": 1})
    record = {"format": 1, "run": {"url": "https://example.invalid/run/1", "attempt": 1},
              "verifiedAt": "2026-12-01T00:00:00Z",
              "evidence": {"commit": hermetic_git.git(clone, "rev-parse", "HEAD"), "toolchain": "", "mathlib": "",
                           "items": items}}
    record_path, out_path = base / "record.json", base / "status.json"
    record_path.write_text(json.dumps(record))
    proofs = {Path(x).stem for x in hermetic_git.git(clone, "ls-tree", "--name-only", "HEAD", "--",
                                                     "QPCP/Proofs/").splitlines()}
    api, api_one = stand_in_api(json.loads((clone / "steps.json").read_text()), proofs)
    os.environ.update(GH_TOKEN="stand-in", GITHUB_REPOSITORY="example/qpcp-proofs")
    old_cwd = os.getcwd()
    os.chdir(clone)
    try:
        spec = importlib.util.spec_from_file_location("build_status_progress", clone / "scripts" / "build_status.py")
        bs = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(bs)
        bs.datetime = FixedDatetime  # only the network and the clock are replaced
        bs.api, bs.api_one = api, api_one
        sink, real = io.StringIO(), sys.stdout
        sys.stdout = sink
        try:
            rc = bs.main(["build_status.py", str(out_path), str(record_path)])
        finally:
            sys.stdout = real
    finally:
        os.chdir(old_cwd)
    assert rc == 0, f"main returned {rc}: {sink.getvalue()[-400:]}"
    return out_path.read_text()


def strings(x):
    if isinstance(x, dict):
        for k, v in x.items():
            yield str(k)
            yield from strings(v)
    elif isinstance(x, list):
        for v in x:
            yield from strings(v)
    elif x is not None:
        yield str(x)


def feed_problems(raw):
    """A score in the feed's JSON text, in its decoded strings, or in their displayed text."""
    texts = [("JSON text", raw)]
    try:
        decoded = "\n".join(strings(json.loads(raw)))
        texts += [("decoded strings", decoded), ("displayed strings", displayed(decoded)),
                  ("joined strings", joined(decoded)), ("parsed joined strings", parsed_joined(decoded)),
                  ("attribute values", attributes(decoded))]
    except ValueError as e:
        return [f"not JSON: {e}"]
    return [f"{form}: {SCORE.search(t).group(0)}" for form, t in texts if SCORE.search(t)]


feed = build_feed()
check("4. the feed was built (its steps are present)",
      '"steps"' in feed and len(json.loads(feed).get("steps", [])) > 0, feed[:200])
check("4. no score in the built feed (JSON text; decoded, displayed and joined strings; attribute values)",
      not feed_problems(feed), feed_problems(feed))
fobj = json.loads(feed)
for label, value in (("literal", first), ("JSON-escaped", None), ("entity-encoded", ENCODED), ("tag-split", SPLIT)):
    if value is None:
        bad = feed.replace('"steps":', '"note":"10\\u002f100","steps":', 1)
    else:
        bad = json.dumps(dict(fobj, note=f"Progress: {value}"), separators=(",", ":"))
    check(f"negative: the score, {label}, in the built feed fails", bad != feed and bool(feed_problems(bad)),
          feed_problems(bad))
print(f"{'FAILED' if fails else 'passed'}: {fails} failure(s)")
sys.exit(1 if fails else 0)
