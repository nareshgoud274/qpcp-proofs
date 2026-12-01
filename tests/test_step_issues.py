#!/usr/bin/env python3
"""The step-to-issue map (scripts/step_issues.py, step-issues.json; activation gate G1).

  1. The committed map is valid: strict schema, the repository id, exactly the steps of
     steps.json, canonical ids, positive integers, one-to-one, canonical bytes.
  2. Every refusal: a repeated key at any depth, NaN, a missing or extra top-level key, another
     schema, a bool, float, zero, negative or string issue number or repository id, a
     non-canonical id, a missing step, a step not in steps.json, two steps on one issue, keys out of
     order, non-canonical bytes, and the wrong repository id.
  3. Read-only discovery (--emit-map, on a stand-in API): pull requests are excluded; a step whose
     title prefix two issues share is reported AMBIGUOUS and never chosen; a step with no issue is
     MISSING; a repeated page and a listing past its page bound are refused, not truncated.
  4. --check-live on a stand-in: a mapped number that is a pull request or absent, and a title
     mismatch, are reported.
  5. Statically, the tool only reads: every gh call is `gh api --method GET`; no issue, label,
     comment or edit command; it never imports or calls create_issues.py.
"""
import importlib.util
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("step_issues", ROOT / "scripts" / "step_issues.py")
si = importlib.util.module_from_spec(spec)
spec.loader.exec_module(si)
fails = 0


def check(desc, okay, detail=""):
    global fails
    fails += not okay
    print(f"  {'ok  ' if okay else 'FAIL'}  {desc}" + ("" if okay else f": {str(detail)[:600]}"))


def refused(text, ids, rid=None):
    try:
        si.validate(text, ids, rid)
        return None
    except si.MapError as e:
        return str(e)


# 1.
ids = si.step_ids()
text = si.MAP.read_text()
doc = si.validate(text, ids)
check("1. step-issues.json is valid: exactly the steps of steps.json, one issue each, one-to-one",
      len(doc["steps"]) == len(ids) == 77 and len(set(doc["steps"].values())) == 77, len(doc["steps"]))
check("1. it names this repository's numeric id", doc["repository_id"] == 1469443592, doc["repository_id"])
check("1. it is in canonical bytes", text == si.canonical(doc))

# 2.
small_ids = ["S001", "S002"]
def mk(**over):
    d = {"schema": si.SCHEMA, "repository_id": 7, "steps": {"S001": 11, "S002": 12}}
    d.update(over)
    return si.canonical(d)
good = mk()
check("2. control: a small valid map passes", refused(good, small_ids) is None, refused(good, small_ids))
cases = {
    "a repeated key in steps": good.replace('"S002": 12', '"S001": 13,\n  "S002": 12'),
    "a repeated top-level key": good.replace('"schema"', '"repository_id": 7,\n "schema"', 1),
    "NaN": good.replace("11", "NaN"),
    "an extra top-level key": mk(extra=1),
    "another schema": mk(schema="qpcp-step-issues/2"),
    "a bool issue number": mk(steps={"S001": True, "S002": 12}),
    "a float issue number": mk(steps={"S001": 11.0, "S002": 12}),
    "a zero issue number": mk(steps={"S001": 0, "S002": 12}),
    "a negative issue number": mk(steps={"S001": -11, "S002": 12}),
    "a string issue number": mk(steps={"S001": "11", "S002": 12}),
    "a bool repository id": mk(repository_id=True),
    "a float repository id": mk(repository_id=7.0),
    "a non-canonical id": mk(steps={"S1": 11, "S002": 12}),
    "a lower-case id": mk(steps={"s001": 11, "S002": 12}),
    "a missing step": mk(steps={"S001": 11}),
    "a step not in steps.json": mk(steps={"S001": 11, "S002": 12, "S003": 13}),
    "two steps on one issue": mk(steps={"S001": 11, "S002": 11}),
    "keys out of order": '{\n "repository_id": 7,\n "schema": "qpcp-step-issues/1",\n "steps": {\n  "S002": 12,\n  "S001": 11\n }\n}\n',
    "non-canonical bytes (compact)": json.dumps({"schema": si.SCHEMA, "repository_id": 7, "steps": {"S001": 11, "S002": 12}}),
    "a top-level list": "[1]\n",
}
for name, t in cases.items():
    r = refused(t, small_ids)
    check(f"2. refused: {name}", r is not None, r)
check("2. refused: the wrong repository id", refused(good, small_ids, rid=8) is not None)

# 3. discovery on a stand-in API
def issue(n, title, pr=False):
    d = {"number": n, "title": title}
    if pr:
        d["pull_request"] = {"url": "x"}
    return d
def api(pages):
    calls = []
    def get(path):
        calls.append(path)
        m = re.search(r"[?&]page=(\d+)", path)
        return pages[int(m.group(1)) - 1] if m and int(m.group(1)) <= len(pages) else []
    return get, calls
rows = [issue(1, "S001: one"), issue(2, "S002: two"), issue(3, "S002: two again"), issue(4, "S003: a PR", pr=True),
        issue(5, "Review: S004 is fine"), issue(6, "S005: five")]
get, calls = api([rows])
issues = si.list_issues(get, "o/r")
found, ambiguous, missing = si.candidate(issues, ["S001", "S002", "S003", "S004", "S005"])
check("3. pull requests are excluded from discovery", all(i["number"] != 4 for i in issues))
check("3. one title match maps; two are AMBIGUOUS and none is chosen; no match is MISSING; a title not starting "
      "with the id is not a match", found == {"S001": 1, "S005": 6} and ambiguous == {"S002": [2, 3]}
      and missing == ["S003", "S004"], (found, ambiguous, missing))
check("3. discovery only lists (GET paths)", all(c.startswith("/repos/o/r/issues?state=all") for c in calls), calls)
full = [issue(n, f"X{n}") for n in range(1, 101)]
get, _ = api([full, full])
try:
    si.list_issues(get, "o/r")
    ok3 = False
except si.MapError as e:
    ok3 = "repeats" in str(e)
check("3. a repeated page is refused, not merged into the listing", ok3)
get, _ = api([[issue(100 * p + k, "x") for k in range(100)] for p in range(5)])
try:
    si.list_issues(get, "o/r", page_limit=3)
    ok4 = False
except si.MapError as e:
    ok4 = "not complete" in str(e)
check("3. a listing past its page bound is refused as incomplete, never truncated", ok4)

# 4. the live check's comparisons, on a stand-in issue list
doc4 = {"steps": {"S001": 1, "S002": 4, "S003": 9, "S005": 6}}
get, _ = api([[issue(1, "S001: one"), issue(4, "S002: a pull request", pr=True), issue(6, "S006: six")]])
mism = si.live_mismatches(doc4, si.list_issues(get, "o/r"))
check("4. a number that is a pull request (#4) or absent (#9), and a title mismatch (#6), are all reported",
      [m.split(" ")[0] for m in mism] == ["S002", "S003", "S005"] and "pull request" in mism[0], mism)

# 5. static: the tool only reads
src = (ROOT / "scripts" / "step_issues.py").read_text()
code = "\n".join(l.split("#", 1)[0] for l in src.split('"""', 2)[2].splitlines())
gh_calls = re.findall(r'\["gh",[^\]]*\]', code)
check("5. every gh call is either `gh api --method GET` or `gh repo view`",
      gh_calls and all(('"api", "--method", "GET"' in c) or ('"repo", "view"' in c) for c in gh_calls), gh_calls)
check("5. no create, edit, label, comment, close, POST, PATCH, PUT or DELETE, and no create_issues",
      not re.search(r'"(create|edit|close|comment|label)"|POST|PATCH|PUT|DELETE|create_issues', code))

print(f"{'FAILED' if fails else 'passed'}: {fails} failure(s)")
sys.exit(1 if fails else 0)
