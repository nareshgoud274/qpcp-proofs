#!/usr/bin/env python3
"""Proposals are "proposed, not admitted" (#160 plan revision 2, section 5; REVIEW160-PLAN-R2).

On the REAL feed (read_tree of this checkout), with three proposal issues added:
  #901 open, no pull request;  #902 open, with an open pull request adding QPCP/Lemmas/L902.lean;
  #903 still labelled "proposal" although QPCP/Lemmas/L903.lean is on main (the merge window).
  1. Every feed proposal carries exactly the label constant; #901 says "statement not yet submitted".
  2. #903 is not a proposal (it is a step row); count.proposals is 2: a deliberate change from the
     3 the old rule gave.
  3. (guard) Proposals change no other count, no program tally, no step and nobody's credit.
  4. accepting.statements is false; the site text has no "needs a reviewer", no "Awaiting statement
     review" and no sentence saying a reviewers.json approval opens a statement; the pages say
     contributed admission is not yet enabled. The browser fallback (site.js) builds no proposals.
  5. (guard) automerge.py still never merges a statement: the lemma skip in decide() is present.
"""
import copy
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
import hermetic_git  # noqa: E402

hermetic_git.isolate("qpcp-proposed-label-")
spec = importlib.util.spec_from_file_location("build_status", ROOT / "scripts" / "build_status.py")
bs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bs)
fails = 0


def check(desc, okay, detail=""):
    global fails
    fails += not okay
    print(f"  {'ok  ' if okay else 'FAIL'}  {desc}" + ("" if okay else f": {str(detail)[:600]}"))


def issue(n, title, labels):
    return {"number": n, "title": title, "state": "open", "labels": [{"name": l} for l in labels],
            "html_url": f"https://example.invalid/issues/{n}", "assignees": [], "created_at": f"2026-12-0{n - 900}T00:00:00Z",
            "user": {"login": f"proposer{n}"}}


tree = bs.read_tree(ROOT)
program = tree["programs"][0]["id"] if tree["programs"] else "foundations"
tree["lemmas"] = list(tree.get("lemmas", [])) + [{"id": "L903", "program": program, "title": "On main already"}]
props = [issue(901, "Proposal: no file yet", ("proposal",)), issue(902, "Proposal: submitted", ("proposal",)),
         issue(903, "Proposal: merged, label not yet changed", ("proposal",))]
open_pulls = [{"number": 950, "user": {"login": "proposer902"}, "title": "State it", "html_url": "https://example.invalid/pull/950",
               "base": {"ref": "main"}, "created_at": "2026-12-02T00:00:00Z",
               "files": [{"filename": "QPCP/Lemmas/L902.lean", "status": "added"}]}]
with_p = bs.assemble(copy.deepcopy(tree), props, [], open_pulls, [], record=None, repo="o/r")
without = bs.assemble(copy.deepcopy(tree), [], [], open_pulls, [], record=None, repo="o/r")
got = {p["id"]: p for p in with_p["proposals"]}

check("1. every feed proposal carries exactly the label constant 'proposed, not admitted'",
      bs.PROPOSAL_LABEL == "proposed, not admitted" and got and all(p.get("label") == bs.PROPOSAL_LABEL for p in got.values()),
      got)
check("1. #901 (no pull request) and #902 (its open pull request adds L902) are both listed, #902 with its link",
      set(got) >= {"L901", "L902"} and got["L901"]["prUrl"] == "" and got["L902"]["prUrl"] == "https://example.invalid/pull/950",
      got)
check("2. #903, whose L903.lean is on main, is not a proposal even with the label still on its issue",
      "L903" not in got, list(got))
check("2. count.proposals is 2 (the old rule gave 3): the one deliberate count change",
      with_p["count"]["proposals"] == 2 and without["count"]["proposals"] == 0, with_p["count"]["proposals"])
c1 = {k: v for k, v in with_p["count"].items() if k != "proposals"}
c0 = {k: v for k, v in without["count"].items() if k != "proposals"}
check("3. (guard) proposals change no other count", c1 == c0, (c1, c0))
LINK = ("issue", "url", "submission")
strip = lambda steps: [{k: v for k, v in s.items() if not (s["id"] == "L903" and k in LINK)} for s in steps]
l903 = [s for s in with_p["steps"] if s["id"] == "L903"]
check("3. (guard) proposals change no program tally, no step's status or credit, and nobody's credit; the only step "
      "difference is that the merged L903's row links its issue #903",
      with_p["programs"] == without["programs"] and strip(with_p["steps"]) == strip(without["steps"])
      and with_p.get("people") == without.get("people") and l903 and l903[0]["issue"] == 903)
check("4. accepting.statements is false; the legacy reviewer count is still published",
      with_p["accepting"]["statements"] is False and "statementReviewers" in with_p["accepting"])

pages = {n: (ROOT / "docs" / n).read_text() for n in ("index.html", "live.html", "how.html", "programs.html")}
bad = [(n, s) for n, t in pages.items()
       for s in ("needs a reviewer", "Awaiting statement review", "awaiting statement review", "reviewers.json approves",
                 "opens a statement;", "opens for proof only after")
       if s in t]
check("4. the site text has no reviewer-opens-a-statement promise", not bad, bad)
check("4. the homepage, How it works and Programs say contributed admission is not yet enabled",
      all("not yet enabled" in pages[n] for n in ("index.html", "how.html", "programs.html")))
live = pages["live.html"]
check("4. the Live page heads the list 'Proposed, not admitted' and shows the label from the feed",
      "<h2>Proposed, not admitted</h2>" in live and "p.label" in live and "statement not yet submitted" in live)
site = (ROOT / "docs" / "assets" / "site.js").read_text()
check("4. the browser fallback builds no proposals (so it cannot show one without the label)",
      "proposals: []" in site and "proposals: 0" in site)
auto = (ROOT / "scripts" / "automerge.py").read_text()
check("5. (guard) automerge.py still says a statement is merged by the maintainer by hand, never automatically",
      "a statement is merged by the maintainer by hand, never automatically" in auto)

hermetic_git.self_check(Path(__file__).resolve(), check)
print(f"{'FAILED' if fails else 'passed'}: {fails} failure(s)")
sys.exit(1 if fails else 0)
