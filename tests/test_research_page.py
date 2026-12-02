#!/usr/bin/env python3
"""The research-records page (docs/research.html) and its feed entries (scripts/build_status.py).

Markdown is not an authority for counting (REVIEW231 round 4): the page lists and links records and
check reports, and computes no claim, outcome, coverage or dispute from them.

  1. On a fixture repository: committed records (map entries, notes) and committed reports are listed
     with their current blob; an uncommitted file is not.
  2. Nothing is read from Markdown for counting:
     a. a report with a confident "outcome for this claim: confirmed" (and every claim of the record
        covered) changes no record row: every row's coverage is exactly the unavailable text;
     b. the record rows are identical with and without any report, and with conflicting reports;
     c. no feed row carries a claim, outcome, coverage count, dispute or binding field;
     d. the parsing entry points (read_claims, read_check, read_outcome, research_label) are gone.
  3. Attribution: a record added in the maintainer's pull request has the maintainer as PUBLISHER; its
     author is what it declares ("declared, unverified: ..."), or "unavailable", never the publisher; a
     report shows the account whose commit added it and its publisher, kept apart.
  4. Pinning: every record and report link is pinned to the feed's commit, and each carries its blob.
  5. On main: research records and reports are outside every count and credit total; every record row
     is "coverage unavailable"; every row says "not reviewed by a specialist" (notes: "agent-written
     research note, not reviewed by a specialist"); main's two reports are listed.
  6. The page: in the navigation, built only from the feed, fields inserted as text (no innerHTML), no
     unpinned /blob/main/ links, the Publisher / Author distinction stated, and the unavailable text.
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
for x in ("map", "notes", "checks"):
    (d / "research" / x).mkdir(parents=True)
MAP = "research/map/x.md"
(d / MAP).write_text("# Map entry x\n\n| Field | Value |\n|---|---|\n| Author | an outside author, by declaration |\n\n"
                     "## Claims\n\n**C1. One.**\n\n**C2. Two.**\n\n## Sources\n")
(d / "research" / "map" / "y.md").write_text("# entry y\n\nAuthor account: outside-author\n\n## Claims\n**C1. One.**\n")
(d / "research" / "map" / "z.md").write_text("# entry z, prose only\n")
(d / "research" / "notes" / "N9.md").write_text("# N9: a note\n\n## Claims\n\n**N9-C1. Only.**\n")
g(d, "add", "-A")
g(d, "commit", "-qm", "records")
blob = g(d, "rev-parse", f"HEAD:{MAP}")
UNAVAILABLE = "coverage unavailable: no canonical claim inventory or report"


def report(name, claim, outcome, record=MAP, rec_blob=None):
    (d / "research" / "checks" / name).write_text(
        f"**record:** [{record}](https://example.invalid) @ `{rec_blob or blob}`\n\n**claim:** {claim}\n\n"
        f"**outcome for this claim:** {outcome}\n\nchecker: outside-checker\n")


def commit_and_read(msg):
    g(d, "add", "-A")
    g(d, "commit", "-qm", msg, "--allow-empty")
    return {r["path"]: r for r in bs.read_research(d)}, bs.read_research_reports(d)


def rows(recs, reports, commit="c" * 40, credits=None, check_credits=None):
    tree = {"commit": commit, "research": list(recs.values()), "researchReports": reports,
            "researchCredits": credits or {}, "researchCheckCredits": check_credits or {}}
    return ([bs.research_row(r, tree, "o/r") for r in tree["research"]],
            [bs.research_report_row(c, tree, "o/r") for c in reports])


before, no_reports = commit_and_read("no reports")
(d / "research" / "notes" / "N10.md").write_text("# not committed\n")
(d / "research" / "checks" / "uncommitted.md").write_text("outcome for this claim: confirmed\n")
recs, reps = {r["path"]: r for r in bs.read_research(d)}, bs.read_research_reports(d)
check("1. the committed map entries and note are records; an uncommitted file is not",
      set(recs) == {MAP, "research/map/y.md", "research/map/z.md", "research/notes/N9.md"}, list(recs))
check("1. each record carries its current blob, kind and title",
      recs[MAP]["blob"] == blob and recs[MAP]["kind"] == "map entry" and recs[MAP]["title"] == "Map entry x"
      and recs["research/notes/N9.md"]["kind"] == "note", recs[MAP])
check("1. no report committed: none listed (an uncommitted report is not)", reps == [] and no_reports == [], reps)
(d / "research" / "notes" / "N10.md").unlink()
(d / "research" / "checks" / "uncommitted.md").unlink()

# 2a. a confident report, covering every claim, changes nothing
report("x-C1.md", "C1", "**confirmed**")
report("x-C2.md", "C2", "confirmed.")
report("n9.md", "N9-C1", "confirmed", record="research/notes/N9.md",
       rec_blob=g(d, "rev-parse", "HEAD:research/notes/N9.md"))
after, reps = commit_and_read("confident reports")
rec_rows, rep_rows = rows(after, reps)
check("2a. every record row's coverage is exactly the unavailable text, with confident 'confirmed' reports on every claim",
      all(r["coverage"] == UNAVAILABLE for r in rec_rows), [r["coverage"] for r in rec_rows])
check("2a. the confirmed reports are listed, by path and blob only",
      [c["path"] for c in reps] == ["research/checks/n9.md", "research/checks/x-C1.md", "research/checks/x-C2.md"]
      and all(set(c) == {"path", "blob"} and len(c["blob"]) == 40 for c in reps), reps)

# 2b. records are identical with no report, confident reports and conflicting reports
report("zz.md", "C1", "unsupported")
report("refuted.md", "C2", "refuted")
conflict, creps = commit_and_read("conflicting reports")
check("2b. the record entries do not depend on any report: none, confirming or conflicting",
      before == after == conflict, (before, conflict))
cr, crr = rows(conflict, creps)
text = json.dumps(cr)
check("2b. no outcome word reaches a record row: confirmed, unsupported, refuted or disputed",
      not any(w in text for w in ("confirmed", "unsupported", "refuted", "disputed", "cover ")), text[:400])

# 2c. no claim, outcome, coverage count, dispute or binding field on any row
banned = {"claims", "claim", "claimsProblem", "outcome", "checks", "label", "status", "explanation", "checker",
          "provenance", "record", "recordBlob", "disputed"}
check("2c. record rows carry no claim, outcome, coverage count or report binding",
      all(not (set(r) & banned) for r in cr), [sorted(set(r) & banned) for r in cr])
check("2c. report rows carry no record binding, claim or outcome",
      all(not (set(c) & banned) for c in crr) and not any("confirmed" in json.dumps(c) for c in crr),
      [sorted(set(c) & banned) for c in crr])

# 2d. the Markdown parsing entry points are gone
gone = [n for n in ("read_claims", "read_check", "read_outcome", "research_label", "OUTCOMES", "_CLAIM_LINE",
                    "_FIELD_LINE") if hasattr(bs, n)]
check("2d. build_status has no Markdown claim-inventory or report-outcome reader", gone == [], gone)
src = (ROOT / "scripts" / "build_status.py").read_text()
check("2d. build_status never names an outcome field to read", "outcome for this claim" not in src)

# 3. attribution: publisher, declared author, report adder kept apart (the maintainer republishes)
credits = {MAP: {"who": "maintainer", "prUrl": "https://example.invalid/9"},
           "research/map/z.md": {"who": "maintainer"}}
check_credits = {"research/checks/x-C1.md": {"who": "maintainer", "prUrl": "https://example.invalid/9",
                                             "commitAuthor": "outside-checker-account"}}
rr, rp = rows(conflict, creps, credits=credits, check_credits=check_credits)
by = {r["path"]: r for r in rr}
check("3. republished by the maintainer: Publisher is the maintainer; Author is the record's declaration, labelled",
      by[MAP]["publisher"] == "maintainer" and by[MAP]["author"] == "declared, unverified: an outside author, by declaration",
      by[MAP])
check("3. an 'Author account:' line is a declaration; no declaration is 'unavailable', never the publisher",
      by["research/map/y.md"]["author"] == "declared, unverified: outside-author"
      and by["research/map/z.md"]["author"] == "unavailable" and by["research/map/z.md"]["publisher"] == "maintainer",
      (by["research/map/y.md"]["author"], by["research/map/z.md"]["author"]))
x1 = [c for c in rp if c["path"] == "research/checks/x-C1.md"][0]
check("3. a report shows the account whose commit added it and its publisher, kept apart; neither is a record's author",
      x1["addedBy"] == "outside-checker-account" and x1["publisher"] == "maintainer"
      and x1["prUrl"] == "https://example.invalid/9" and "outside-checker" not in by[MAP]["author"], x1)

# 4. pinning
pin = f"https://github.com/o/r/blob/{'c' * 40}/"
check("4. every record and report link is pinned to the feed's commit, and each carries its blob",
      all(r["url"] == pin + r["path"] and len(r["blob"]) == 40 for r in rr)
      and all(c["url"] == pin + c["path"] and len(c["blob"]) == 40 for c in rp), (rr[:1], rp[:1]))
nr, np_ = rows(conflict, creps, commit="")
check("4. with no commit there is no link at all, never an unpinned one",
      all(r["url"] == "" for r in nr) and all(c["url"] == "" for c in np_))

# 5. on main
tree = bs.read_tree(ROOT)
with_r = bs.assemble(dict(tree, commit="d" * 40), [], [], [], [], record=None, repo="o/r")
without = bs.assemble(dict(tree, research=[], researchReports=[], commit="d" * 40), [], [], [], [], record=None,
                      repo="o/r")
check("5. the feed lists main's research records, each unavailable and pinned",
      len(with_r["research"]) == len(tree["research"]) >= 1
      and all(r["coverage"] == UNAVAILABLE and r["url"].startswith(f"https://github.com/o/r/blob/{'d' * 40}/")
              for r in with_r["research"]), with_r["research"][:1])
check("5. main's check reports are listed, pinned, with their blobs",
      {c["path"] for c in with_r["researchReports"]} >= {"research/checks/product-states-2-C1.md",
                                                         "research/checks/product-states-2-C3.md"}
      and all(c["url"].startswith(f"https://github.com/o/r/blob/{'d' * 40}/research/checks/") and len(c["blob"]) == 40
              for c in with_r["researchReports"]), with_r["researchReports"])
check("5. research records and reports change no count, step or credit total",
      with_r["count"] == without["count"] and with_r["steps"] == without["steps"]
      and with_r.get("people") == without.get("people"), (with_r["count"], without["count"]))
paths = {r["path"] for r in with_r["research"]} | {c["path"] for c in with_r["researchReports"]}
check("5. no research record or report appears among the steps", not any(s.get("path") in paths for s in with_r["steps"]))
check("5. every row carries the specialist line; notes say 'agent-written research note, not reviewed by a specialist'",
      all(r["specialist"] == ("agent-written research note, not reviewed by a specialist" if r["kind"] == "note"
                              else "not reviewed by a specialist") for r in with_r["research"]))
check("5. main today: no outcome from product-states' reports reaches its row",
      "confirmed" not in json.dumps({r["path"]: r for r in with_r["research"]}.get("research/map/product-states.md")))

# 6. the page
site = (ROOT / "docs" / "assets" / "site.js").read_text()
page = (ROOT / "docs" / "research.html").read_text()
script = page[page.index("<script>"):]
check("6. the page is in the navigation", '["research.html", "Research"]' in site)
check("6. the page reads only the published feed, inserts fields as text (no innerHTML), and links nothing unpinned",
      "Q.loadStatus()" in script and "innerHTML" not in page and "s.research" in script and "s.researchReports" in script
      and "/blob/main/" not in page)
check("6. the page says records are not proofs, not counted, admit nothing, and are not a whole-record outcome",
      "not proofs" in page and "not counted among the proved steps" in page and "admit nothing" in page
      and "Nothing here is a whole-record outcome" in page and "review by a specialist" in page)
check("6. the page shows exactly the unavailable text for coverage, and reads no outcome or claim from the feed",
      f'"{UNAVAILABLE}"' in script and not any(w in script for w in (".outcome", ".claim", ".checks", ".label")))
check("6. the page separates Publisher from Author and shows each report's adding account",
      "<th>Publisher</th>" in page and "<th>Author</th>" in page and "<th>Added by</th>" in page and "c.addedBy" in script)

check("the page says the earlier automatic 'C1 confirmed, C3 confirmed' display was withdrawn as an unsupported "
      "computation, not that the reports were retracted",
      'id="withdrawn-display"' in page and "unsupported computation" in page and "were not retracted" in page)

hermetic_git.self_check(Path(__file__).resolve(), check)
print(f"{'FAILED' if fails else 'passed'}: {fails} failure(s)")
sys.exit(1 if fails else 0)
