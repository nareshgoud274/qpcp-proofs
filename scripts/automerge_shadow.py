#!/usr/bin/env python3
"""Shadow reporting for the automatic-merge decision model: READ-ONLY, decides nothing.

    automerge_shadow.py [<pr-number>...]      (GH_TOKEN and GITHUB_REPOSITORY; GET requests only)

For each open pull request against main (or the numbers given), it builds a snapshot from the
GitHub API, runs scripts/automerge_model.py, and prints one line per pull request and the whole
report as JSON. "eligible if enabled" is logged separately from the activation conditions, so a
case can be seen to qualify while merging is off. It writes nothing anywhere: no merge, no
dispatch, no comment, no label, no status, no file.

What it cannot read today, and says so in each snapshot (so the model waits or stays manual):
  - evidence: no trusted evidence producer exists in check.yml yet, so there is none;
  - the claims replay: no watermarked replay input exists, so it is incomplete;
  - the main-controlled step-to-issue mapping: none exists, so the issue is unknown;
  - manually linked closing issues: only the REST API is used here, so they are unread.
"""

import base64
import importlib.util
import json
import os
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
API = "https://api.github.com"


def _model():
    spec = importlib.util.spec_from_file_location("automerge_model", ROOT / "scripts" / "automerge_model.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise RuntimeError("redirect refused")


def get(path, token):
    req = urllib.request.Request(API + path, headers={"Accept": "application/vnd.github+json",
                                                      "Authorization": f"Bearer {token}"})
    with urllib.request.build_opener(_NoRedirect).open(req, timeout=30) as r:
        return json.loads(r.read(8 * 1024 * 1024))


def snapshot(repo, number, token, main_sha, steps_at_m, statements, status_feed):
    R = f"/repos/{repo}"
    pr = get(f"{R}/pulls/{number}", token)
    files = get(f"{R}/pulls/{number}/files?per_page=100", token)
    commits = get(f"{R}/pulls/{number}/commits?per_page=100", token)
    reviews = get(f"{R}/pulls/{number}/reviews?per_page=100", token)
    latest = {}
    for r in reviews:                       # the effective review: each reviewer's latest decisive state
        if r["state"] in ("APPROVED", "CHANGES_REQUESTED", "DISMISSED"):
            latest[r["user"]["login"]] = r["state"]
    sid = None
    m = re.match(r"^QPCP/(?:Proofs|Refutations)/(S\d{3,6})\.lean$", files[0]["filename"]) if files else None
    steps = {}
    if m:
        sid = m.group(1)
        st = next((x for x in steps_at_m if x["id"] == sid), None)
        live = next((x for x in status_feed.get("steps", []) if x["id"] == sid), {})
        steps[sid] = {"statement_at_M": f"def {sid} : Prop" in statements, "retired": bool(st and st.get("retired")),
                      "status": live.get("status", "unknown"), "disputed": bool(live.get("disputed")), "issue": None}
    return {"schema": "qpcp-automerge-snapshot/1",
            "repository": {"id": pr["base"]["repo"]["id"], "full_name": pr["base"]["repo"]["full_name"]},
            "main": {"sha": main_sha, "workflow_blob": get(f"{R}/contents/.github/workflows/check.yml?ref={main_sha}", token)["sha"]},
            "pr": {"number": number, "state": pr["state"], "draft": pr["draft"], "base_ref": pr["base"]["ref"],
                   "base_sha": pr["base"]["sha"], "head_sha": pr["head"]["sha"], "head_ref": pr["head"]["ref"],
                   "head_repo": (pr["head"].get("repo") or {}).get("full_name"), "author_id": str(pr["user"]["id"]),
                   "author_is_maintainer": pr.get("author_association") in ("OWNER", "MEMBER", "COLLABORATOR"),
                   "generation": None, "changed_files": pr["changed_files"],
                   "files": [{"filename": f["filename"], "status": f["status"], "sha": f["sha"]} for f in files],
                   "body": pr.get("body") or "", "labels": [l["name"] for l in pr["labels"]],
                   "closing_issues": [], "closing_issues_complete": False,
                   "effective_reviews": [{"user": u, "state": s} for u, s in sorted(latest.items())],
                   "commits": [{"sha": c["sha"], "message": c["commit"]["message"]} for c in commits]},
            "steps": steps, "claims": {"complete": False, "watermark": None, "holders": {}}, "other_results": [],
            "evidence": None,
            "system": {"enabled": False, "kill_switch": None, "server_gate": False, "health": None, "issue_mapping": None}}


def main(argv):
    token, repo = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN"), os.environ.get("GITHUB_REPOSITORY")
    if not token or not repo or not all(re.fullmatch(r"[1-9][0-9]{0,9}", a) for a in argv[1:]):
        print("usage: GH_TOKEN=... GITHUB_REPOSITORY=owner/repo automerge_shadow.py [<pr-number>...]")
        return 2
    model = _model()
    R = f"/repos/{repo}"
    main_sha = get(f"{R}/commits/main", token)["sha"]       # M, captured once; every read below is at M
    steps_at_m = json.loads(base64.b64decode(get(f"{R}/contents/steps.json?ref={main_sha}", token)["content"]))
    statements = base64.b64decode(get(f"{R}/contents/QPCP/Statements.lean?ref={main_sha}", token)["content"]).decode()
    try:
        feed = get(f"{R}/contents/status.json?ref=site-data", token)
        status_feed = json.loads(base64.b64decode(feed["content"]))
    except Exception:
        status_feed = {}
    numbers = [int(a) for a in argv[1:]] or [p["number"] for p in get(f"{R}/pulls?state=open&base=main&per_page=100", token)]
    out = []
    for n in numbers:
        try:
            d = model.decide(snapshot(repo, n, token, main_sha, steps_at_m, statements, status_feed))
        except Exception as e:      # a read failure is never evidence: this pull request waits
            d = {"pr": n, "decision": "wait", "eligible_if_enabled": False,
                 "case_reasons": [f"a read failed ({e.__class__.__name__})"], "activation_reasons": []}
        out.append(d)
        print(f"#{n}: {d['decision']}; eligible if enabled: {'yes' if d['eligible_if_enabled'] else 'no'}"
              + (f"; {d['case_reasons'][0]}" if d["case_reasons"] else ""))
    print(json.dumps({"main": main_sha, "decisions": out}, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
