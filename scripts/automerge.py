#!/usr/bin/env python3
"""Report which open pull requests the OLD automatic-merge rules would have merged. Report only.

This script no longer has any write path (REVIEW-AUTOMERGE-PLAN-R3 item 6): the dormant title
rewrite, squash merge, issue labelling, commenting and closing were removed, and it refuses to run
without --dry-run. automerge.yml runs it with --dry-run, as before; nothing it prints merges or
changes anything. Responses are parsed strictly (scripts/automerge_model.py's loads_strict). The
reviewed read-only decision model and its shadow report are scripts/automerge_model.py and
scripts/automerge_shadow.py; any future merger is a separate, reviewed component.

Runs in GitHub Actions from the main branch with GH_TOKEN and
GITHUB_REPOSITORY set. It never checks out or runs contributed code; it only
reads pull request metadata through the GitHub API and decides from that.

A pull request is merged only if ALL of these hold:

  * it targets main, is open and is not a draft;
  * it adds exactly one file, under QPCP/Proofs or QPCP/Refutations, and
    changes nothing else. Because nothing else changed, the `check` workflow
    that ran on it was main's own, unmodified;
  * the `check` workflow succeeded on the pull request's current head commit;
  * the step's issue is open, is labelled `step`, is not retired, and is not
    claimed by somebody else.

A new lemma statement (QPCP/Lemmas/L<N>.lean) is NEVER merged here, whatever
its reviews: statements, like definitions and the checker, are merged by the
maintainer by hand (#160). Anything that does not qualify is left alone for a
person to look at.

Usage: automerge.py --dry-run
"""

import importlib.util
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("qpcp_logsafe", ROOT / "scripts" / "logsafe.py")
_logsafe = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_logsafe)
log_safe = _logsafe.log_safe
_mspec = importlib.util.spec_from_file_location("qpcp_automerge_model", ROOT / "scripts" / "automerge_model.py")
_model = importlib.util.module_from_spec(_mspec)
_mspec.loader.exec_module(_model)
loads_strict = _model.loads_strict

ID = r"(?:S\d{3,6}|L\d{1,9})"
PROOF_RE = re.compile(rf"^QPCP/Proofs/({ID})\.lean$")
REFUTATION_RE = re.compile(rf"^QPCP/Refutations/({ID})\.lean$")
LEMMA_RE = re.compile(r"^QPCP/Lemmas/L(\d{1,9})\.lean$")
# The kinds this script may merge. A statement is not one of them (#160).
MERGEABLE = ("proof", "refutation")

QUERY = """
query($owner: String!, $name: String!, $cursor: String) {
  repository(owner: $owner, name: $name) {
    pullRequests(states: OPEN, first: 50, after: $cursor, baseRefName: "main") {
      pageInfo { hasNextPage endCursor }
      nodes {
        number isDraft changedFiles headRefOid
        author { login }
        files(first: 3) { nodes { path changeType } }
        commits(last: 1) { nodes { commit { oid checkSuites(first: 30) { nodes {
          conclusion
          workflowRun { event workflow { name } }
        } } } } }
      }
    }
  }
}
"""


class Api:
    """Reads only: REST GETs without a body, and the one fixed GraphQL query open_pulls sends (a POST
    that reads; see _the_fixed_query). No write method exists."""
    def __init__(self, token, repo):
        self.token, self.repo = token, repo
        self.owner, self.name = repo.split("/", 1)

    def _the_fixed_query(self, body):
        """True only for the one GraphQL request open_pulls makes: exactly the QUERY document (the same
        string, compared whole, not by prefix), and variables that are exactly this repository's owner
        and name and a cursor that is None or a string. No operationName or any other key: a document
        is never parsed, so a different document, or a selected operation, is refused outright."""
        if not isinstance(body, dict) or set(body) != {"query", "variables"} or body["query"] != QUERY:
            return False
        v = body["variables"]
        return (isinstance(v, dict) and set(v) == {"owner", "name", "cursor"} and v["owner"] == self.owner
                and v["name"] == self.name and (v["cursor"] is None or isinstance(v["cursor"], str)))

    def call(self, method, url, body=None):
        reading = (method == "GET" and body is None) or (
            method == "POST" and url == "/graphql" and self._the_fixed_query(body))
        if not reading:
            raise ValueError(f"automerge.py only reads: refusing {method} {url}")
        if not url.startswith("https://"):
            url = f"https://api.github.com{url}"
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(url, data=data, method=method, headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {self.token}",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "qpcp-automerge",
        })
        with urllib.request.urlopen(req, timeout=60) as r:
            raw = r.read()
            return loads_strict(raw) if raw else None

    def get(self, path):
        return self.call("GET", f"/repos/{self.repo}{path}")

    def open_pulls(self):
        cursor, out = None, []
        while True:
            res = self.call("POST", "/graphql", {
                "query": QUERY,
                "variables": {"owner": self.owner, "name": self.name, "cursor": cursor},
            })
            if res.get("errors"):
                raise RuntimeError(f"GraphQL: {res['errors']}")
            page = res["data"]["repository"]["pullRequests"]
            out.extend(page["nodes"])
            if not page["pageInfo"]["hasNextPage"]:
                return out
            cursor = page["pageInfo"]["endCursor"]

    def step_issue_for(self, ident, cache):
        """The issue of a step. Lemma L<N> is issue N; founding steps are found by title."""
        if ident.startswith("L"):
            try:
                return self.get(f"/issues/{ident[1:]}")
            except urllib.error.HTTPError:
                return None
        if "founding" not in cache:
            found, page = {}, 1
            while True:
                rows = self.get(f"/issues?labels=step&state=all&per_page=100&page={page}")
                for i in rows:
                    m = re.match(r"^(S\d{3,6}):", i.get("title") or "")
                    if m and "pull_request" not in i:
                        found[m.group(1)] = i
                if len(rows) < 100:
                    break
                page += 1
            cache["founding"] = found
        return cache["founding"].get(ident)


def labels(issue):
    return {l["name"] for l in issue.get("labels", [])}


def check_passed(pr):
    """True if main's `check` workflow succeeded on the current head commit."""
    commits = pr["commits"]["nodes"]
    if not commits or commits[0]["commit"]["oid"] != pr["headRefOid"]:
        return False
    for suite in commits[0]["commit"]["checkSuites"]["nodes"]:
        run = suite.get("workflowRun")
        if (run and run["workflow"]["name"] == "check" and run["event"] == "pull_request"
                and suite["conclusion"] == "SUCCESS"):
            return True
    return False


def decide(pr, api, cache):
    """Return (action, detail). action is 'skip' or a kind in MERGEABLE: proof or refutation."""
    author = (pr.get("author") or {}).get("login")
    if not author or pr["isDraft"]:
        return "skip", "draft or no author"
    files = pr["files"]["nodes"]
    if pr["changedFiles"] != 1 or len(files) != 1:
        return "skip", f"changes {pr['changedFiles']} files"
    path, change = files[0]["path"], files[0]["changeType"]
    if change != "ADDED":
        return "skip", f"{path} is {change.lower()}, not added"
    if not check_passed(pr):
        return "skip", "check has not succeeded on the head commit"

    m = PROOF_RE.match(path) or REFUTATION_RE.match(path)
    if m:
        kind = "proof" if PROOF_RE.match(path) else "refutation"
        ident = m.group(1)
        issue = api.step_issue_for(ident, cache)
        if not issue or "pull_request" in issue:
            return "skip", f"no step issue for {ident}"
        names = labels(issue)
        if issue["state"] != "open" or "step" not in names or "retired" in names:
            return "skip", f"step {ident} is not open"
        holders = {a["login"] for a in issue.get("assignees", [])}
        if holders and author not in holders:
            return "skip", f"step {ident} is claimed by {', '.join(sorted(holders))}"
        return kind, {"ident": ident, "issue": issue["number"], "author": author}

    if LEMMA_RE.match(path):
        # Never merged automatically, whatever its reviews (#160).
        return "skip", "a statement is merged by the maintainer by hand, never automatically"
    return "skip", f"{path} is not a contribution file"


def main(argv):
    if argv[1:] != ["--dry-run"]:
        print("automerge.py has no write path; run it as `automerge.py --dry-run` (report only)", file=sys.stderr)
        return 2
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    repo = os.environ.get("GITHUB_REPOSITORY")
    if not token or not repo:
        print("GH_TOKEN and GITHUB_REPOSITORY must be set", file=sys.stderr)
        return 2
    api, cache = Api(token, repo), {}
    for pr in api.open_pulls():
        kind, detail = decide(pr, api, cache)
        if kind == "skip":
            # File names in `detail` are the contributor's: make them safe to log.
            print(log_safe(f"#{pr['number']}: left alone ({detail})"))
            continue
        print(log_safe(f"#{pr['number']}: the old rules would merge this {kind} of {detail['ident']} by "
                       f"{detail['author']}; this script has no write path, so nothing is merged"))
    print("merged 0 pull request(s) (dry run)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
