#!/usr/bin/env python3
"""The research-records page (docs/research.html) and its feed entries (scripts/build_status.py).

  1. On a fixture repository: a map entry with three claims and a note; a check bound to the map
     entry's current blob counts; a check of an older blob of the same path does not; a check with
     unbolded fields is read like a bolded one. Labels: "checked: C1 confirmed; coverage 1 of 3 claims
     (partial)" and "internal, unchecked". Uncommitted files are not records.
  2. On main: the feed lists the research records, and they are outside every count and credit
     total: count, steps and people are identical with and without them.
  3. The page: listed in the navigation, built only from the published feed (status.json), and it
     inserts every field as text (no innerHTML), so a record's title cannot inject markup.
"""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
import hermetic_git  # noqa: E402

hermetic_git.isolate("qpcp-research-page-")
spec = importlib.util.spec_from_file_location("build_status", ROOT / "scripts" / "build_status.py")
bs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bs)
fails = 0


def check(desc, okay, detail=""):
    global fails
    fails += not okay
    print(f"  {'ok  ' if okay else 'FAIL'}  {desc}" + ("" if okay else f": {str(detail)[:600]}"))


def g(d, *a):
    return subprocess.run(["git", "-C", str(d), *a], capture_output=True, text=True, check=True).stdout.strip()


# 1. a fixture repository
d = Path(tempfile.mkdtemp())
g(d, "init", "-q")
(d / "research" / "map").mkdir(parents=True)
(d / "research" / "notes").mkdir(parents=True)
(d / "research" / "checks").mkdir(parents=True)
(d / "research" / "map" / "x.md").write_text("# Map entry x\n\n**C1. One.**\n\n**C2. Two.**\n\n**C3. Three.**\n")
(d / "research" / "notes" / "N9.md").write_text("# N9: a note\n\n**N9-C1. Only.**\n")
g(d, "add", "-A")
g(d, "commit", "-qm", "v1")
old_blob = g(d, "rev-parse", "HEAD:research/map/x.md")
(d / "research" / "map" / "x.md").write_text("# Map entry x\n\n**C1. One, revised.**\n\n**C2. Two.**\n\n**C3. Three.**\n")
g(d, "add", "-A")
g(d, "commit", "-qm", "v2")
blob = g(d, "rev-parse", "HEAD:research/map/x.md")
(d / "research" / "checks" / "x-C1.md").write_text(
    f"**record:** [research/map/x.md](https://example.invalid) @ `{blob}`\n\n**claim:** C1\n\n"
    "**outcome for this claim:** **confirmed** - fine.\n")
(d / "research" / "checks" / "x-C2-old.md").write_text(
    f"record: [research/map/x.md](https://example.invalid) @ `{old_blob}`\n\nclaim: C2\n\n"
    "outcome for this claim: **confirmed**\n")
g(d, "add", "-A")
g(d, "commit", "-qm", "checks")
(d / "research" / "notes" / "N10.md").write_text("# not committed\n")
recs = {r["path"]: r for r in bs.read_research(d)}
check("1. the committed map entry and note are records; an uncommitted file is not",
      set(recs) == {"research/map/x.md", "research/notes/N9.md"}, list(recs))
check("1. claims are read from the record: C1 to C3, and N9-C1",
      recs["research/map/x.md"]["claims"] == ["C1", "C2", "C3"] and recs["research/notes/N9.md"]["claims"] == ["N9-C1"])
check("1. a check of the current blob counts; a check of an older blob does not",
      [c["claim"] for c in recs["research/map/x.md"]["checks"]] == ["C1"], recs["research/map/x.md"]["checks"])
check("1. labels: checked with coverage, and internal, unchecked",
      bs.research_label(recs["research/map/x.md"]) == "checked: C1 confirmed; coverage 1 of 3 claims (partial)"
      and bs.research_label(recs["research/notes/N9.md"]) == "internal, unchecked",
      [bs.research_label(r) for r in recs.values()])
(d / "research" / "checks" / "x-C2.md").write_text(
    f"record: [research/map/x.md](https://example.invalid) @ `{blob}`\n\nclaim: C2\n\noutcome for this claim: unsupported\n")
(d / "research" / "checks" / "x-C3.md").write_text(
    f"**record:** [research/map/x.md](https://example.invalid) @ `{blob}`\n\n**claim:** C3\n\n**outcome for this claim:** unknown\n")
g(d, "add", "-A")
g(d, "commit", "-qm", "more checks")
full = {r["path"]: r for r in bs.read_research(d)}["research/map/x.md"]
check("1. unbolded and bolded fields are read alike; full coverage has no 'partial'",
      bs.research_label(full) == "checked: C1 confirmed, C2 unsupported, C3 unknown; coverage 3 of 3 claims",
      bs.research_label(full))

# 2. on main: outside every count and credit total
tree = bs.read_tree(ROOT)
with_r = bs.assemble(tree, [], [], [], [], record=None, repo="o/r")
without = bs.assemble(dict(tree, research=[]), [], [], [], [], record=None, repo="o/r")
check("2. the feed lists main's research records, each with a label and a link",
      len(with_r["research"]) == len(tree["research"]) >= 1
      and all(r["label"] and r["url"].startswith("https://github.com/o/r/blob/") for r in with_r["research"]),
      with_r["research"][:1])
check("2. research records change no count, step or credit total",
      with_r["count"] == without["count"] and with_r["steps"] == without["steps"]
      and with_r.get("people") == without.get("people"),
      (with_r["count"], without["count"]))
paths = {r["path"] for r in with_r["research"]}
check("2. no research record appears among the steps", not any(s.get("path") in paths for s in with_r["steps"]))

# 3. the page
site = (ROOT / "docs" / "assets" / "site.js").read_text()
page = (ROOT / "docs" / "research.html").read_text()
script = page[page.index("<script>"):]
check("3. the page is in the navigation", '["research.html", "Research"]' in site)
check("3. the page reads only the published feed, and inserts fields as text (no innerHTML)",
      "Q.loadStatus()" in script and "innerHTML" not in script and "s.research" in script)
check("3. the page says records are not proofs, not counted and admit nothing",
      "not proofs" in page and "not counted among the proved steps" in page and "admit nothing" in page)

hermetic_git.self_check(Path(__file__).resolve(), check)
print(f"{'FAILED' if fails else 'passed'}: {fails} failure(s)")
sys.exit(1 if fails else 0)
