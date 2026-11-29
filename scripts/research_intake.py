#!/usr/bin/env python3
"""The research-intake validator, REPORT-ONLY (lanes addendum PR C; #176).

    research_intake.py <owner/repo> <pr-number>...     (reads GITHUB_TOKEN if set; read-only)

For each pull request it prints one decision, and the whole report as JSON on the last line.
It writes NOTHING: no commit status, no comment, no label, no ledger, no merge. It holds no
write token and asks for none. Nothing gates on it. It is not wired into any workflow: running it
in one needs a read-only `pull-requests: read` token, which is the maintainer's decision.

THE DECISION, PER PULL REQUEST (never per head commit). Each pull request is decided alone, from
its own number, head, base, author, file and blob. Two pull requests at the same head are two
decisions; a second one never holds or revokes the first (no shared-head blanket hold). A
duplicate blob or record path seen in another pull request of the same run is REPORTED, as
information, and decides nothing.

Every decision carries its full input identity (REVIEW179-R2, R2-C1 and R2-C2):
  repository and repository_id (the base repository), pr, head_sha, head_ref, head_repository,
  base_sha, base_ref, base_ref_sha (the base branch tip observed), author_id, path, mode,
  blob_sha, and validator: the Git blob id and SHA-256 of THIS file and of research_form.py (the
  code that decides), with the record schema. When main() cannot establish that identity, the
  validator is {"known": false} and the decision says `reusable: false`: evidence from unknown
  code is never reusable.

The result is ONLY for the base branch tip observed while reading (base_ref_sha). No client-side
read, however late, makes it an atomic merge authorisation.

The outcomes:
  report: form-accepted (machine-admissible | held for the curator)   the form only
  refused: <reason>        the change is not a research-only change, or its form is wrong
  undecided: <reason>      the reads were incomplete, inconsistent or changed: never guessed

READS (the review of the addendum, R2):
  - Pagination: the file list follows the API's `Link: rel="next"` pages, at most 31 pages of
    100. A short final page is normal and complete. The list must agree with the pull request's
    own `changed_files`. A count of 3,000 or more is undecided, because the endpoint stops there.
    One-file-only is never concluded from an incomplete list.
  - The comparison, defined once: the head must contain the CURRENT base branch tip
    (compare base...head: behind_by 0). If main has moved on without the head, the decision is
    undecided ("update the branch"), never a mix of the merge base, the old base and the head.
  - Modes come from the head commit's trees, walked one path segment at a time, bounded: a
    research record must be a 100644 blob. 100755, 120000 (symlink) and 160000 (submodule) are
    refused.
  - The blob is read as data (base64 from the git blobs endpoint), at most 16 KiB, and its id is
    checked against the tree. It is never written to disk, imported or run.
  - The pull request is read again at the end, and the base branch tip too. If any
    policy-relevant field changed (head sha, head ref or repository; base sha, base ref or
    repository; author; state; draft; the file count) or the base tip moved, undecided.
  - Redirects are refused: a redirected request is undecided, so a credential is never sent to
    another origin.
"""

import base64
import hashlib
import importlib.util
import json
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAX_PAGES = 31
FILE_LIMIT = 3000
MAX_BYTES = 16 * 1024
HEX40 = re.compile(r"^[0-9a-f]{40}$")


def _form():
    spec = importlib.util.spec_from_file_location("research_form", ROOT / "scripts" / "research_form.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Undecided(Exception):
    pass


class Refused(Exception):
    pass


def next_link(headers):
    for part in (headers.get("Link") or headers.get("link") or "").split(","):
        m = re.match(r'\s*<([^>]+)>\s*;\s*rel="next"\s*$', part)
        if m:
            return m.group(1)
    return None


VALIDATOR_FILES = ("scripts/research_intake.py", "scripts/research_form.py")


def validator_identity(root=ROOT):
    """The code that decides: each file's Git blob id and SHA-256, and the record schema. Unknown
    (a file missing or unreadable) is {"known": false}: never reusable. These are the bytes this
    process loaded from; binding them to a trusted source commit is the deployment's job."""
    files = {}
    try:
        for rel in VALIDATOR_FILES:
            data = (root / rel).read_bytes()
            # The Git blob id, computed (no process is run): sha1 of "blob <size>\0" and the bytes.
            blob = hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()
            files[rel] = {"blob": blob, "sha256": hashlib.sha256(data).hexdigest()}
        schema = _form().SCHEMA
    except Exception:
        return {"known": False}
    return {"known": True, "files": files, "schema": schema}


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise Undecided("the API redirected the request; refused, so no credential leaves the API")


class GitHub:
    """The real, read-only client: GET only, and no redirect is followed."""

    def __init__(self, token=None):
        self.token = token

    def get(self, url):
        if not url.startswith("https://api.github.com/"):
            raise Undecided("a page link left the API")
        req = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json",
                                                   "X-GitHub-Api-Version": "2022-11-28",
                                                   **({"Authorization": f"Bearer {self.token}"} if self.token else {})})
        opener = urllib.request.build_opener(_NoRedirect)
        try:
            with opener.open(req, timeout=30) as r:
                body = r.read(4 * 1024 * 1024 + 1)
                if len(body) > 4 * 1024 * 1024:
                    raise Undecided("a response was too large")
                return json.loads(body), dict(r.headers)
        except Undecided:
            raise
        except Exception as e:      # an API failure is never evidence of anything
            raise Undecided(f"the API read failed ({e.__class__.__name__})")


def decide(api, repo, number, form, validator=None):
    """One pull request's decision, as a dict. Reads only; writes nothing."""
    A = f"https://api.github.com/repos/{repo}"
    known = isinstance(validator, dict) and validator.get("known") is True
    d = {"repository": repo, "pr": number, "validator": validator if known else {"known": False}, "reusable": known}
    try:
        pr, _ = api.get(f"{A}/pulls/{number}")
        head, base, base_ref = pr["head"]["sha"], pr["base"]["sha"], pr["base"]["ref"]
        observed = identity(pr)
        d.update(head_sha=head, base_sha=base, base_ref=base_ref, head_ref=observed[3],
                 head_repository=observed[4], repository_id=observed[2], author_id=str(pr["user"]["id"]),
                 state=pr["state"])
        if pr["base"]["repo"]["full_name"] != repo:
            raise Undecided("the pull request's base repository is not the one asked about")
        if not (HEX40.fullmatch(head) and HEX40.fullmatch(base)):
            raise Undecided("the head or base is not a commit id")
        if pr["state"] != "open":
            raise Undecided(f"the pull request is {pr['state']}")
        n = pr["changed_files"]
        if not isinstance(n, int) or n >= FILE_LIMIT:
            raise Undecided("the pull request has too many files for a complete list")
        # Pagination: every page, until there is no next link; never conclude from a partial list.
        files, url, pages = [], f"{A}/pulls/{number}/files?per_page=100", 0
        while url:
            pages += 1
            if pages > MAX_PAGES:
                raise Undecided("too many pages")
            page, headers = api.get(url)
            if not isinstance(page, list):
                raise Undecided("a page is not a list")
            files += page
            url = next_link(headers)
        if len(files) != n:
            raise Undecided(f"the file list has {len(files)} entries but the pull request counts {n}")
        research = [f for f in files if f["filename"] == "research" or f["filename"].startswith("research/")]
        if not research:
            raise Refused("not a research change (nothing under research/)")
        if n != 1:
            raise Refused(f"a research change is exactly one added file and nothing else; this changes {n}")
        f = files[0]
        path = f["filename"]
        d["path"] = path
        if f["status"] != "added":
            raise Refused(f"a research record is only ever added (this one is {f['status']})")
        if not form.PATH_RE.fullmatch(path):
            raise Refused("the path is not research/<type>/<id>.r<revision>.json")
        # The comparison: the head contains the current tip of the base branch.
        tip, _ = api.get(f"{A}/commits/{base_ref}")
        d["base_ref_sha"] = tip["sha"]
        cmp_, _ = api.get(f"{A}/compare/{tip['sha']}...{head}")
        if cmp_.get("behind_by") != 0:
            raise Undecided("the head does not contain the current base; update the branch")
        # The mode and blob, from the head commit's trees.
        commit, _ = api.get(f"{A}/git/commits/{head}")
        tree_sha = commit["tree"]["sha"]
        segments = path.split("/")
        for k, seg in enumerate(segments):
            tree, _ = api.get(f"{A}/git/trees/{tree_sha}")
            if tree.get("truncated"):
                raise Undecided("a tree listing was truncated")
            entry = [e for e in tree["tree"] if e["path"] == seg]
            if len(entry) != 1:
                raise Undecided("the path is not in the head's tree")
            e = entry[0]
            if k < len(segments) - 1:
                if e["mode"] != "040000" or e["type"] != "tree":
                    raise Refused(f"{seg} is not a directory")
                tree_sha = e["sha"]
        d["mode"], d["blob_sha"] = e["mode"], e["sha"]
        if e["mode"] != "100644" or e["type"] != "blob":
            raise Refused(f"a research record must be a regular file (Git mode 100644), not mode {e['mode']}")
        if f.get("sha") != e["sha"]:
            raise Undecided("the file list and the tree disagree about the blob")
        blob, _ = api.get(f"{A}/git/blobs/{e['sha']}")
        if not isinstance(blob.get("size"), int) or blob["size"] > MAX_BYTES:
            raise Refused(f"the record is larger than {MAX_BYTES} bytes")
        if blob.get("encoding") != "base64":
            raise Undecided("the blob is not base64")
        data = base64.b64decode(blob["content"], validate=False)
        if len(data) != blob["size"]:
            raise Undecided("the blob's size and content disagree")
        try:
            r = form.validate(path, data)
        except form.FormError as err:
            raise Refused(f"form: {err}")
        route = "machine-admissible" if r["type"] in form.MACHINE_ADMISSIBLE else "held for the curator"
        # Read the pull request and the base tip again: any policy-relevant change while reading,
        # a retargeted base at the same sha included, makes the decision undecided.
        again, _ = api.get(f"{A}/pulls/{number}")
        if identity(again) != observed:
            raise Undecided("the pull request changed while it was read")
        tip2, _ = api.get(f"{A}/commits/{base_ref}")
        if tip2["sha"] != tip["sha"]:
            raise Undecided("the base branch moved while the pull request was read")
        d.update(outcome="report", detail=f"form-accepted ({route})", record=f"{r['type']}/{r['id']}.r{r['revision']}")
    except Refused as e:
        d.update(outcome="refused", detail=str(e))
    except Undecided as e:
        d.update(outcome="undecided", detail=str(e))
    except (KeyError, TypeError, ValueError) as e:
        d.update(outcome="undecided", detail=f"an unexpected API response ({e.__class__.__name__})")
    return d


def identity(pr):
    """Every policy-relevant mutable field of a pull request, for the final comparison."""
    return (pr["head"]["sha"], pr["base"]["sha"], pr["base"]["repo"]["id"], pr["head"]["ref"],
            pr["head"]["repo"]["full_name"] if pr["head"].get("repo") else None, pr["base"]["ref"],
            pr["base"]["repo"]["full_name"], str(pr["user"]["id"]), pr["state"], pr.get("draft"),
            pr["changed_files"])


def report(api, repo, numbers, form, validator=None):
    out = [decide(api, repo, n, form, validator) for n in numbers]
    by_blob, by_path = {}, {}
    for d in out:
        if d.get("blob_sha"):
            by_blob.setdefault(d["blob_sha"], []).append(d["pr"])
        if d.get("path"):
            by_path.setdefault(d["path"], []).append(d["pr"])
    for d in out:
        others = sorted(set(by_blob.get(d.get("blob_sha"), []) + by_path.get(d.get("path"), [])) - {d["pr"]})
        d["also_in"] = others              # information only: it decides nothing
    return out


def main(argv, api=None, validator=None):
    """The CLI. `api` and `validator` are for tests only; the CLI computes the validator itself."""
    form = _form()
    if len(argv) < 3 or not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", argv[1]) \
            or not all(re.fullmatch(r"[1-9][0-9]{0,9}", a) for a in argv[2:]):
        print("usage: research_intake.py <owner/repo> <pr-number>...")
        return 2
    import os
    out = report(api or GitHub(os.environ.get("GITHUB_TOKEN")), argv[1], [int(a) for a in argv[2:]], form,
                 validator if validator is not None else validator_identity())
    for d in out:
        print(form.safe_line(f"#{d['pr']}: {d['outcome']}: {d.get('detail', '')}"
                             + (f" (also in {', '.join('#' + str(x) for x in d['also_in'])})" if d["also_in"] else "")))
    print(json.dumps(out, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
