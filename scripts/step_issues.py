#!/usr/bin/env python3
"""The main-controlled map from step id to issue (gate G1 of the activation plan; REVIEW-AUTOMERGE-PLAN-R3 item 1).

    step_issues.py --check            validate step-issues.json against steps.json (no network)
    step_issues.py --check-live       also confirm, read-only, that every mapped number is an ISSUE of
                                      this repository (not a pull request) whose title starts with
                                      "<id>:" (a consistency check only; the map is the authority)
    step_issues.py --emit-map         READ-ONLY: list the repository's existing issues and print a
                                      CANDIDATE map to stdout. It never creates, edits, labels or
                                      comments on anything; ambiguous or missing steps are reported
                                      on stderr and never chosen; exit 1 if any.

AUTHORITY. The reviewed step-issues.json on main is the authority. Discovery (--emit-map) only
proposes a candidate for a maintainer pull request to review; it supplies no authority. A title is
a consistency check, never the source of the mapping. Creating issues is scripts/create_issues.py,
a separate tool that is invoked explicitly and never by automation.

SCHEMA (strict; anything else is refused):
  {"schema": "qpcp-step-issues/1", "repository_id": <positive int>, "steps": {"S001": <positive int>, ...}}
  - exactly these three keys; strict JSON (no repeated key at any depth, no NaN or Infinity);
  - repository_id: the repository's numeric id (a positive int, never a bool or float);
  - steps: keys are canonical step ids (S followed by three to six digits), in increasing order,
    exactly the ids of steps.json; values are positive ints (never bools or floats), one-to-one;
  - the file is in its canonical bytes: json.dumps(indent=1, sort_keys=True) plus a newline.
"""

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAP = ROOT / "step-issues.json"
SCHEMA = "qpcp-step-issues/1"
STEP_ID = re.compile(r"S\d{3,6}")


class MapError(Exception):
    pass


def loads_strict(raw):
    def pairs(kv):
        keys = [k for k, _ in kv]
        if len(set(keys)) != len(keys):
            raise MapError("a repeated key")
        return dict(kv)

    def const(c):
        raise MapError(f"the non-JSON constant {c}")
    try:
        return json.loads(raw, object_pairs_hook=pairs, parse_constant=const)
    except ValueError as e:
        raise MapError(f"not JSON: {e}")


def _posint(v):
    return type(v) is int and v > 0


def canonical(doc):
    return json.dumps(doc, indent=1, sort_keys=True) + "\n"


def validate(text, step_ids, repository_id=None):
    """The parsed map, or MapError. `step_ids`: the ids of steps.json, in order."""
    doc = loads_strict(text)
    if not isinstance(doc, dict) or set(doc) != {"schema", "repository_id", "steps"}:
        raise MapError("the map is exactly schema, repository_id and steps")
    if doc["schema"] != SCHEMA:
        raise MapError(f"unknown schema {doc['schema']!r}")
    if not _posint(doc["repository_id"]):
        raise MapError("repository_id is not a positive integer")
    if repository_id is not None and doc["repository_id"] != repository_id:
        raise MapError(f"repository_id {doc['repository_id']} is not this repository's {repository_id}")
    steps = doc["steps"]
    if not isinstance(steps, dict):
        raise MapError("steps is not an object")
    bad = [k for k in steps if not STEP_ID.fullmatch(k)]
    if bad:
        raise MapError(f"non-canonical step ids: {bad[:5]}")
    if list(steps) != sorted(steps):
        raise MapError("step ids are not in sorted order (the canonical form sorts keys)")
    missing, extra = sorted(set(step_ids) - set(steps)), sorted(set(steps) - set(step_ids))
    if missing or extra:
        raise MapError(f"the map's steps differ from steps.json: missing {missing[:5]}, not steps {extra[:5]}")
    nonint = [k for k, v in steps.items() if not _posint(v)]
    if nonint:
        raise MapError(f"issue numbers that are not positive integers: {nonint[:5]}")
    seen = {}
    for k, v in steps.items():
        if v in seen:
            raise MapError(f"issue #{v} is mapped from both {seen[v]} and {k}")
        seen[v] = k
    if text != canonical(doc):
        raise MapError("the map is not in its canonical bytes")
    return doc


def step_ids():
    return [s["id"] for s in json.loads((ROOT / "steps.json").read_text())]


# ------------------------------------------------------------------ read-only discovery

def gh_get(path):
    """One GitHub REST GET through the signed-in gh CLI. Only GET: this tool never writes."""
    r = subprocess.run(["gh", "api", "--method", "GET", path], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        raise MapError(f"GET {path} failed: {r.stderr.strip()[:200]}")
    return loads_strict(r.stdout)


def list_issues(get, repo, page_limit=50):
    """Every issue of `repo` (open and closed), pull requests excluded; refuse a repeated page."""
    out, seen = [], set()
    for page in range(1, page_limit + 1):
        rows = get(f"/repos/{repo}/issues?state=all&per_page=100&page={page}")
        if not isinstance(rows, list):
            raise MapError("the issue listing is not a list")
        nums = [r.get("number") for r in rows]
        if any(n in seen for n in nums):
            raise MapError(f"page {page} repeats issues already listed")
        seen.update(nums)
        out.extend(r for r in rows if "pull_request" not in r)
        if len(rows) < 100:
            return out
    raise MapError(f"more than {page_limit} pages of issues: the listing is not complete")


def candidate(issues, ids):
    """(map, ambiguous, missing): a step maps only if exactly one issue's title starts with "<id>:"."""
    by = {}
    for i in issues:
        m = re.match(r"^(S\d{3,6}):", i.get("title") or "")
        if m:
            by.setdefault(m.group(1), []).append(i["number"])
    found, ambiguous, missing = {}, {}, []
    for sid in ids:
        nums = sorted(by.get(sid, []))
        if len(nums) == 1:
            found[sid] = nums[0]
        elif nums:
            ambiguous[sid] = nums
        else:
            missing.append(sid)
    return found, ambiguous, missing


def live_mismatches(doc, issues):
    """Each mapped number must be one of `issues` (pull requests already excluded) and its title must
    start with "<id>:". The title is a consistency check only: a mismatch is reported, never repaired."""
    titles = {i["number"]: i.get("title") or "" for i in issues}
    problems = [f"{sid} -> #{n}: not an issue of this repository (absent, or a pull request)"
                for sid, n in doc["steps"].items() if n not in titles]
    problems += [f"{sid} -> #{n}: its title does not start with '{sid}:'"
                 for sid, n in doc["steps"].items() if n in titles and not titles[n].startswith(f"{sid}:")]
    return problems


def main(argv):
    if argv[1:] == ["--check"]:
        try:
            doc = validate(MAP.read_text(), step_ids())
        except (OSError, MapError) as e:
            print(f"REFUSED: step-issues.json: {e}")
            return 1
        print(f"step-issues.json: {len(doc['steps'])} steps, one issue each, one-to-one")
        return 0
    if argv[1:] in (["--emit-map"], ["--check-live"]):
        repo = subprocess.run(["gh", "repo", "view", "--json", "nameWithOwner", "-q", ".nameWithOwner"],
                              cwd=ROOT, capture_output=True, text=True).stdout.strip()
        if not re.fullmatch(r"[A-Za-z0-9-]+/[A-Za-z0-9._-]+", repo):
            print(f"REFUSED: cannot tell this checkout's repository ({repo!r})", file=sys.stderr)
            return 1
        try:
            meta = gh_get(f"/repos/{repo}")
            rid = meta["id"]
            issues = list_issues(gh_get, repo)
        except (MapError, KeyError) as e:
            print(f"REFUSED: {e}", file=sys.stderr)
            return 1
        ids = step_ids()
        if argv[1] == "--emit-map":
            found, ambiguous, missing = candidate(issues, ids)
            for sid, nums in ambiguous.items():
                print(f"AMBIGUOUS: {sid}: issues {nums} all have its title prefix; none is chosen", file=sys.stderr)
            for sid in missing:
                print(f"MISSING: {sid}: no issue has its title prefix", file=sys.stderr)
            print(canonical({"schema": SCHEMA, "repository_id": rid, "steps": found}), end="")
            return 1 if (ambiguous or missing) else 0
        try:
            doc = validate(MAP.read_text(), ids, repository_id=rid)
        except (OSError, MapError) as e:
            print(f"REFUSED: step-issues.json: {e}")
            return 1
        problems = live_mismatches(doc, issues)
        for p in problems:
            print(f"MISMATCH: {p}")
        if problems:
            return 1
        print(f"step-issues.json: {len(doc['steps'])} steps; every number is an issue of {repo} with the step's title prefix")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
