#!/usr/bin/env python3
"""Shadow reporting for the automatic-merge decision model: READ-ONLY, decides nothing.

    automerge_shadow.py [<pr-number>...]      (GH_TOKEN and GITHUB_REPOSITORY; GET requests only)

For each open pull request against main (or the numbers given), it builds a snapshot from the
GitHub API and from Git objects, runs scripts/automerge_model.py, and prints one line per pull
request and the whole report as JSON. "eligible if enabled" is logged separately from the
activation conditions. It writes nothing anywhere: no merge, no dispatch, no comment, no label, no
status, no file.

COMPLETE, BOUNDED, STRICTLY PARSED LISTINGS (activation gate G3; REVIEW-AUTOMERGE-PLAN-R3 item 3).
Every response is parsed strictly (no repeated key, no NaN or Infinity, no overflow). Nothing is
taken from a first page alone; a listing that cannot be read completely within its bounds is
INCOMPLETE, reported as such, and never stands in for a complete one.

  input            source                                   limit / count               identity
  ---------------  ---------------------------------------  --------------------------  ---------------------------------
  M (main)         GET /commits/main, once per sweep        -                           a full commit sha, immutable
  maintainers      GET /contents/maintainers.json at M,     strict (maintainers.py),    numeric account ids. UNKNOWN (a
                   and the blob of scripts/maintainers.py   64 KiB; the reader's blob   missing, invalid or unparsable list,
                   at M, once per sweep                     at M must be the one run    or a reader at M that is not the
                                                                                        one running): incomplete, nothing
                                                                                        considered. A missing or malformed
                                                                                        author id: that PR waits
                                                                                        (incomplete), never "contributor"
  open PRs         GET /pulls?state=open&base=main, all     <= 10 pages of 100; read    identity: the PR NUMBER (a second
                   pages, enumerated TWICE                  twice; no total exists      entry for a number, whatever its
                                                                                        version: incomplete); version:
                                                                                        (head sha, updated_at), which must
                                                                                        be equal in both passes
  the PR           GET /pulls/{n}, read first and again     -                           head sha and updated_at must not
                   at the end                                                           change during collection
  files            Git trees, not /pulls/{n}/files (3,000   recursive tree: truncated   blob sha and mode per path, from
                   cap): the trees of M and of the test     means incomplete            immutable commits; the test merge's
                   merge commit, compared path by path                                  parents must be exactly [M, H]
  commits          GET /compare/M...H (immutable inputs),   250 listed; total_commits   commit shas, each listed ONCE
                   not /pulls/{n}/commits (250 cap)         must equal the number       (a repeated sha with a matching
                                                            listed                      count is incomplete)
  reviews          GET /pulls/{n}/reviews, all pages,       <= 10 pages of 100          identity: review id (a repeat is
                   enumerated TWICE                                                     incomplete); version: the consumed
                                                                                        fields (state, user, commit_id,
                                                                                        submitted_at), equal in both passes
  closing links    NOT READ (GraphQL is a POST; this        -                           closing_issues_complete stays false
                   client makes GETs only)
  lifecycle,       NOT READ here (gate G4)                  -                           unknown: the model waits
  claims, evidence

  budget           at most MAX_REQUESTS requests per sweep, and none while the rate-limit header shows
                   fewer than RESERVE remaining: what is left is "not considered", and the view is
                   incomplete. Nothing is cached across sweeps; nothing stale substitutes.

WHAT "COMPLETE" ASSERTS. listing_complete (one pull request) asserts that its files, commits and
reviews were each enumerated to the end within bounds, with every identity unique (a PR number, a
review id, a commit sha: a duplicate is incomplete, never deduplicated), the files from Git objects
at the captured M and the test merge [M, H]; that the reviews' consumed fields (state, user,
commit_id, submitted_at) were the same in both passes; and that the PR's head and updated_at did
not change during collection. complete_view (the sweep) asserts that the open pull requests were enumerated to the
end twice with the same result, and that every one received such a snapshot within the budget.
Neither asserts an atomic observation of mutable inputs (labels, reviews, body, lifecycle): those
can change after they were read, which is a stated residual. Neither covers the inputs not read
here: the decision for every pull request still waits on them. Coverage is not agreement.
"""

import base64
import datetime
import hashlib
import importlib.util
import json
import os
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
API = "https://api.github.com"
PAGE = 100
MAX_PAGES = 10          # 1,000 entries per listing
MAX_REQUESTS = 400      # per sweep (the documented GITHUB_TOKEN allowance is 1,000 per hour per repository)
RESERVE = 200           # never spend below this many remaining requests, as the rate-limit header reports
LIMITS = ("read-only, strictly parsed; every listing complete or reported incomplete (open pull requests and "
          "reviews read to the end twice, files from Git trees at M and the test merge [M, H], commits from "
          "compare M...H); not read: manual closing links, the lifecycle generation, the claims replay and "
          "evidence; not an atomic observation of mutable inputs")


class Incomplete(Exception):
    """An input could not be read completely within its bounds: reported, never guessed."""


def _maintainers():
    spec = importlib.util.spec_from_file_location("maintainers", ROOT / "scripts" / "maintainers.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _blob_sha(data):
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def maintainer_ids_at(reader, repo, main_sha):
    """The maintainer ids of maintainers.json at M, or Incomplete: maintainer identity UNKNOWN.
    Here "maintainer" is the restrictive outcome (the model refuses a maintainer's pull request),
    so an unreadable, invalid or unparsable list is never read as "nobody": the sweep is incomplete
    and no pull request is eligible. The reader and the data are those of the same commit M: the
    blob of scripts/maintainers.py at M must be the file this process runs."""
    m = _maintainers()
    try:
        here = _blob_sha((ROOT / "scripts" / "maintainers.py").read_bytes())
        at_m = reader.get(f"/repos/{repo}/contents/scripts/maintainers.py?ref={main_sha}")["sha"]
    except (KeyError, TypeError, OSError) as e:
        raise Incomplete(f"maintainer identity unknown: the reader at M could not be read ({e.__class__.__name__})")
    if at_m != here:
        raise Incomplete("maintainer identity unknown: scripts/maintainers.py at M is not the reader running here")
    try:
        raw = base64.b64decode(reader.get(f"/repos/{repo}/contents/maintainers.json?ref={main_sha}")["content"])
        return m.parse(raw)
    except (m.ListError, KeyError, TypeError, ValueError, RecursionError, MemoryError) as e:
        raise Incomplete(f"maintainer identity unknown: maintainers.json at M is missing or invalid ({e.__class__.__name__})")


def author_is_maintainer(pr, maintainer_ids):
    """True or False for a well-formed numeric author id; Incomplete (this pull request waits) for a
    missing or malformed one, which is UNKNOWN, never "contributor"."""
    user = pr.get("user")
    uid = user.get("id") if isinstance(user, dict) else None
    if type(uid) is not int or not _maintainers().valid_event_id(uid):
        raise Incomplete("maintainer identity unknown: the pull request's author id is missing or malformed")
    return _maintainers().is_maintainer(uid, maintainer_ids)


def _model():
    spec = importlib.util.spec_from_file_location("automerge_model", ROOT / "scripts" / "automerge_model.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def loads_strict(data):
    """The model's strict parser: a duplicate key or a non-finite number in any response is refused."""
    return _model().loads_strict(data)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise RuntimeError("redirect refused")


def http_get(path, token):
    """One GET: (parsed body, headers). Never anything but GET."""
    req = urllib.request.Request(API + path, method="GET", headers={
        "Accept": "application/vnd.github+json", "Authorization": f"Bearer {token}"})
    with urllib.request.build_opener(_NoRedirect).open(req, timeout=30) as r:
        return loads_strict(r.read(8 * 1024 * 1024)), dict(r.headers)


class Reader:
    """GETs within a budget. `fetch(path) -> (data, headers)` is http_get, or a stand-in in tests."""

    def __init__(self, fetch, max_requests=MAX_REQUESTS, reserve=RESERVE):
        self.fetch, self.max, self.reserve, self.used, self.remaining = fetch, max_requests, reserve, 0, None

    def get(self, path):
        if self.used >= self.max:
            raise Incomplete(f"the request budget ({self.max} per sweep) is spent")
        if self.remaining is not None and self.remaining < self.reserve:
            raise Incomplete(f"the rate limit is low ({self.remaining} remaining, reserve {self.reserve})")
        self.used += 1
        try:
            data, headers = self.fetch(path)
        except Exception as e:      # a failed or malformed read is never evidence
            raise Incomplete(f"a read failed ({e.__class__.__name__})")
        rem = {k.lower(): v for k, v in (headers or {}).items()}.get("x-ratelimit-remaining")
        if rem is not None:
            self.remaining = int(rem) if str(rem).isdigit() else 0
        return data


def all_pages(reader, path, uniq):
    """Every page of `path`, until a short page. `uniq` is the entry's IDENTITY (a PR number, a review
    id): a second entry with the same identity, whatever its other fields, is Incomplete, never
    deduplicated. More than MAX_PAGES is Incomplete."""
    sep = "&" if "?" in path else "?"
    out, seen = [], set()
    for page in range(1, MAX_PAGES + 1):
        rows = reader.get(f"{path}{sep}per_page={PAGE}&page={page}")
        if not isinstance(rows, list):
            raise Incomplete(f"{path}: page {page} is not a list")
        for r in rows:
            k = uniq(r)
            if k in seen:
                raise Incomplete(f"{path}: an entry repeats across pages ({k})")
            seen.add(k)
        out.extend(rows)
        if len(rows) < PAGE:
            return out
    raise Incomplete(f"{path}: more than {MAX_PAGES} pages")


def stable_pages(reader, path, uniq, version):
    """all_pages twice. Identity (uniq) and version are separate: each pass must have unique
    identities, and the two passes must hold the same identities in the same order with the same
    VERSION of each (the fields the snapshot consumes). Any difference is Incomplete."""
    a = all_pages(reader, path, uniq)
    b = all_pages(reader, path, uniq)
    if [(uniq(x), version(x)) for x in a] != [(uniq(x), version(x)) for x in b]:
        raise Incomplete(f"{path}: the listing changed while it was read")
    return b


def review_version(r):
    """The review fields the snapshot consumes: a change in any of them between passes is refused."""
    return (r.get("state"), (r.get("user") or {}).get("login"), r.get("commit_id"), r.get("submitted_at"))


def tree_of(reader, repo, commit_sha):
    """(commit, {path: (mode, type, sha)}) from Git objects; a truncated tree is Incomplete."""
    c = reader.get(f"/repos/{repo}/git/commits/{commit_sha}")
    t = reader.get(f"/repos/{repo}/git/trees/{c['tree']['sha']}?recursive=1")
    if t.get("truncated") is not False:
        raise Incomplete(f"the tree of {commit_sha[:12]} is truncated or of unknown completeness")
    return c, {e["path"]: (e["mode"], e["type"], e["sha"]) for e in t["tree"] if e["type"] != "tree"}


def file_changes(base, merged):
    """Path-by-path differences, mode-aware. A new path is "added" only as a regular file (100644);
    any other mode is reported with it, which is never "added"."""
    out = []
    for path in sorted(set(base) | set(merged)):
        a, b = base.get(path), merged.get(path)
        if a == b:
            continue
        if a is None:
            status = "added" if b[0] == "100644" else f"added-mode-{b[0]}"
        elif b is None:
            status = "removed"
        elif a[0] != b[0]:
            status = f"mode-changed-{a[0]}-to-{b[0]}"
        else:
            status = "modified"
        out.append({"filename": path, "status": status, "sha": (b or a)[2]})
    return out


def collect(reader, repo, number, main_sha, base_tree):
    """The listings of one pull request at M: (pr, files, commits, reviews), or Incomplete."""
    R = f"/repos/{repo}"
    pr = reader.get(f"{R}/pulls/{number}")
    head, merge = pr["head"]["sha"], pr.get("merge_commit_sha")
    if not merge:
        raise Incomplete("GitHub has no test merge for this pull request yet")
    mc, merged_tree = tree_of(reader, repo, merge)
    if [p["sha"] for p in mc["parents"]] != [main_sha, head]:
        raise Incomplete("the test merge is not exactly [M, H]: main moved since GitHub computed it, or it is stale")
    files = file_changes(base_tree, merged_tree)
    if len(files) != pr["changed_files"]:
        raise Incomplete(f"the trees show {len(files)} changed files, the pull request counts {pr['changed_files']}")
    cmp = reader.get(f"{R}/compare/{main_sha}...{head}")
    commits = cmp["commits"]
    if cmp["total_commits"] != len(commits):
        raise Incomplete(f"compare lists {len(commits)} of {cmp['total_commits']} commits")
    shas = [c["sha"] for c in commits]
    if len(set(shas)) != len(shas):
        raise Incomplete("compare lists a commit sha twice: the count matches, the set does not")
    reviews = stable_pages(reader, f"{R}/pulls/{number}/reviews", lambda r: r["id"], review_version)
    again = reader.get(f"{R}/pulls/{number}")
    if (again["head"]["sha"], again["updated_at"]) != (head, pr["updated_at"]):
        raise Incomplete("the pull request changed while it was read")
    return pr, files, commits, reviews


def snapshot(pr, files, commits, reviews, repo, main_sha, workflow_blob, steps_at_m, statements, status_feed,
             captured_at, *, maintainer_ids):
    """`maintainer_ids`: maintainers.json at M (maintainer_ids_at). The author is a maintainer when
    the pull request's author id is listed; never by login or author_association, under which every
    organization member or collaborator would count. A missing or malformed author id raises
    Incomplete (author_is_maintainer): the pull request waits."""
    is_maintainer = author_is_maintainer(pr, maintainer_ids)
    latest = {}
    for r in reviews:                       # the effective review: each reviewer's latest decisive state
        if r["state"] in ("APPROVED", "CHANGES_REQUESTED", "DISMISSED"):
            latest[r["user"]["login"]] = r["state"]
    m = re.match(r"^QPCP/(?:Proofs|Refutations)/(S\d{3,6})\.lean$", files[0]["filename"]) if files else None
    steps = {}
    if m:
        sid = m.group(1)
        st = next((x for x in steps_at_m if x["id"] == sid), None)
        live = next((x for x in status_feed.get("steps", []) if x["id"] == sid), {})
        steps[sid] = {"statement_at_M": f"def {sid} : Prop" in statements, "retired": bool(st and st.get("retired")),
                      "status": live.get("status", "unknown"), "disputed": bool(live.get("disputed")), "issue": None}
    return {"schema": "qpcp-automerge-snapshot/2", "captured_at": captured_at,
            "repository": {"id": pr["base"]["repo"]["id"], "full_name": pr["base"]["repo"]["full_name"]},
            "main": {"sha": main_sha, "workflow_blob": workflow_blob},
            "pr": {"number": pr["number"], "state": pr["state"], "draft": pr["draft"], "base_ref": pr["base"]["ref"],
                   "base_sha": pr["base"]["sha"], "head_sha": pr["head"]["sha"], "head_ref": pr["head"]["ref"],
                   "head_repo": (pr["head"].get("repo") or {}).get("full_name"), "author_id": str(pr["user"]["id"]),
                   "author_is_maintainer": is_maintainer,
                   "generation": None, "changed_files": pr["changed_files"], "listing_complete": True,
                   "files": files, "body": pr.get("body") or "", "labels": [l["name"] for l in pr["labels"]],
                   "closing_issues": [], "closing_issues_complete": False,
                   "effective_reviews": [{"user": u, "state": s} for u, s in sorted(latest.items())],
                   "commits": [{"sha": c["sha"], "message": c["commit"]["message"]} for c in commits]},
            "steps": steps, "claims": {"complete": False, "watermark": None, "provenance": None, "observed_at": None,
                                     "expires_at": None, "holders": {}}, "other_results": [],
            "evidence": None,
            "system": {"enabled": False, "kill_switch": None, "server_gate": False, "health": None, "issue_mapping": None}}


def sweep(reader, repo, numbers, model, now):
    """The whole report (a dict). Pure over `reader`."""
    R = f"/repos/{repo}"
    report = {"captured_at": now, "limits": LIMITS, "complete_view": False, "open_pulls_complete": False,
              "decisions": [], "not_considered": [], "requests": 0}
    try:
        main_sha = reader.get(f"{R}/commits/main")["sha"]     # M, captured once; every read below is at M
        report["main"] = main_sha
        workflow_blob = reader.get(f"{R}/contents/.github/workflows/check.yml?ref={main_sha}")["sha"]
        maintainer_ids = maintainer_ids_at(reader, repo, main_sha)
        steps_at_m = loads_strict(base64.b64decode(reader.get(f"{R}/contents/steps.json?ref={main_sha}")["content"]))
        statements = base64.b64decode(reader.get(f"{R}/contents/QPCP/Statements.lean?ref={main_sha}")["content"]).decode()
        try:
            status_feed = loads_strict(base64.b64decode(reader.get(f"{R}/contents/status.json?ref=site-data")["content"]))
        except Incomplete:
            status_feed = {}
        _, base_tree = tree_of(reader, repo, main_sha)
        if numbers:
            listed = [{"number": n} for n in numbers]
        else:
            listed = stable_pages(reader, f"{R}/pulls?state=open&base=main",
                                  lambda p: p["number"], lambda p: (p["head"]["sha"], p["updated_at"]))
            report["open_pulls_complete"] = True
    except Incomplete as e:
        report["incomplete"] = str(e)
        report["requests"] = reader.used
        return report
    all_complete = True
    for p in listed:
        n = p["number"]
        try:
            pr, files, commits, reviews = collect(reader, repo, n, main_sha, base_tree)
            d = model.decide(snapshot(pr, files, commits, reviews, repo, main_sha, workflow_blob, steps_at_m,
                                      statements, status_feed, now, maintainer_ids=maintainer_ids))
        except Incomplete as e:
            all_complete = False
            if "budget" in str(e) or "rate limit" in str(e):
                report["not_considered"].append({"pr": n, "why": str(e)})
                continue
            d = {"pr": n, "decision": "wait", "eligible_if_enabled": False,
                 "case_reasons": [f"incomplete: {e}"], "activation_reasons": []}
        report["decisions"].append(d)
    report["complete_view"] = bool(report["open_pulls_complete"] and all_complete and not report["not_considered"])
    report["requests"] = reader.used
    return report


def main(argv):
    token, repo = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN"), os.environ.get("GITHUB_REPOSITORY")
    if not token or not repo or not all(re.fullmatch(r"[1-9][0-9]{0,9}", a) for a in argv[1:]):
        print("usage: GH_TOKEN=... GITHUB_REPOSITORY=owner/repo automerge_shadow.py [<pr-number>...]")
        return 2
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    print(f"Shadow report, read-only: {LIMITS}.")
    report = sweep(Reader(lambda path: http_get(path, token)), repo, [int(a) for a in argv[1:]], _model(), now)
    if "incomplete" in report:
        print(f"INCOMPLETE: {report['incomplete']}; no pull request was considered.")
    for d in report["decisions"]:
        print(f"#{d['pr']}: {d['decision']}; eligible if enabled: {'yes' if d['eligible_if_enabled'] else 'no'}"
              + (f"; {d['case_reasons'][0]}" if d["case_reasons"] else ""))
    for x in report["not_considered"]:
        print(f"#{x['pr']}: NOT CONSIDERED ({x['why']})")
    print(f"complete view: {'yes' if report['complete_view'] else 'NO'}; {report['requests']} requests")
    print(json.dumps(report, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
