#!/usr/bin/env python3
"""The shadow's listings are complete, bounded and strictly parsed, or reported incomplete (gate G3;
REVIEW-AUTOMERGE-PLAN-R3 item 3). All on a stand-in GitHub; no network.

  1. A complete positive control: every listing read to the end; complete_view is true; the snapshot
     conforms to the model's schema, and the model still WAITS (unread inputs): coverage is not
     agreement.
  2. Open pull requests: 0, 1, 100, 101 and 250 are read completely, twice; a repeated entry across
     pages, a difference between the two passes (an update, a deletion replaced so the count is
     unchanged), and more than the page bound are incomplete.
  3. Files from Git objects: a regular added proof is "added"; an executable, a symbolic link and a
     submodule are not; a truncated tree, a test merge that is not exactly [M, H], no test merge,
     and a tree count that disagrees with the PR's are incomplete.
  4. Commits from compare M...H: fewer listed than total_commits is incomplete.
  5. Reviews: a repeated review id across pages, or a difference between passes, is incomplete.
  6. The pull request changing during collection (its head or updated_at) is incomplete.
  7. Budget: when the request budget is spent, or the rate-limit header falls below the reserve,
     the rest are NOT CONSIDERED and complete_view is false.
  8. Strict parsing: a response with a repeated key is a failed read: incomplete, never parsed loosely.
  9. Statically: the client makes GET requests only.
 11. Maintainer identity (maintainers.json at M, numeric ids): a listed author id is the maintainer
     (refused: merged by hand) whatever its login or association; an unlisted id is not, even as
     OWNER, MEMBER or COLLABORATOR (a deliberate tightening from the association test: under an
     organization every member is MEMBER). UNKNOWN is never "contributor": a missing, invalid,
     oversized or deeply nested list at M, or a reader blob at M that is not the reader running, makes
     the sweep INCOMPLETE (nothing considered); a missing or malformed author id makes that pull
     request wait as incomplete. In none of these is any pull request eligible. The list is read
     once, at M.
 10. REVIEW229: identity is separate from version. The same PR number with a different version on
     each side of a page boundary (in both passes) is incomplete, not a second PR; duplicate commit
     shas with a matching total are incomplete; a review whose consumed fields change between the
     passes (CHANGES_REQUESTED to DISMISSED, same id) is incomplete. Unique controls pass.
"""
import copy
import importlib.util
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("automerge_shadow", ROOT / "scripts" / "automerge_shadow.py")
sh = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sh)
model = sh._model()
fails = 0


def check(desc, okay, detail=""):
    global fails
    fails += not okay
    print(f"  {'ok  ' if okay else 'FAIL'}  {desc}" + ("" if okay else f": {str(detail)[:700]}"))


REPO = "o/r"
R = f"/repos/{REPO}"
M, H, MERGE = "a" * 40, "b" * 40, "c" * 40
import base64
import subprocess
b64 = lambda s: base64.b64encode(s.encode()).decode()
MAINTAINER_ID = 40625465
MAINTAINERS = json.dumps([{"id": MAINTAINER_ID, "login_at_review": "maint"}], indent=2) + "\n"
READER_BLOB = sh._blob_sha((ROOT / "scripts" / "maintainers.py").read_bytes())


class World:
    """A stand-in GitHub: a dict of path -> body, with overrides for pages and passes."""
    def __init__(self, n_open=1, proof_mode="100644"):
        self.calls, self.pass_no = [], {}
        self.headers = {"X-RateLimit-Remaining": "5000"}
        base_files = [{"path": "QPCP/Statements.lean", "mode": "100644", "type": "blob", "sha": "1" * 40},
                      {"path": "QPCP", "mode": "040000", "type": "tree", "sha": "2" * 40}]
        merged_files = base_files + [{"path": "QPCP/Proofs/S062.lean", "mode": proof_mode, "type": "blob", "sha": "3" * 40}]
        self.d = {
            f"{R}/commits/main": {"sha": M},
            f"{R}/contents/.github/workflows/check.yml?ref={M}": {"sha": "4" * 40},
            f"{R}/contents/maintainers.json?ref={M}": {"content": b64(MAINTAINERS)},
            f"{R}/contents/scripts/maintainers.py?ref={M}": {"sha": READER_BLOB},
            f"{R}/contents/steps.json?ref={M}": {"content": b64(json.dumps([{"id": "S062"}]))},
            f"{R}/contents/QPCP/Statements.lean?ref={M}": {"content": b64("def S062 : Prop := True\n")},
            f"{R}/contents/status.json?ref=site-data": {"content": b64(json.dumps({"steps": [{"id": "S062", "status": "open"}]}))},
            f"{R}/git/commits/{M}": {"sha": M, "tree": {"sha": "5" * 40}, "parents": []},
            f"{R}/git/trees/{'5' * 40}?recursive=1": {"truncated": False, "tree": base_files},
            f"{R}/git/commits/{MERGE}": {"sha": MERGE, "tree": {"sha": "6" * 40}, "parents": [{"sha": M}, {"sha": H}]},
            f"{R}/git/trees/{'6' * 40}?recursive=1": {"truncated": False, "tree": merged_files},
            f"{R}/compare/{M}...{H}": {"total_commits": 1, "commits": [{"sha": H, "commit": {"message": "Prove S062"}}]},
        }
        self.open = [self.pr(n) for n in range(1, n_open + 1)]
        self.reviews = {n: [] for n in range(1, n_open + 1)}
        self.pr_override = {}

    def pr(self, n):
        return {"number": n, "state": "open", "draft": False, "changed_files": 1, "body": "", "labels": [],
                "author_association": "NONE", "user": {"id": 7}, "updated_at": "2026-12-01T00:00:00Z",
                "merge_commit_sha": MERGE, "base": {"ref": "main", "sha": M, "repo": {"id": 1, "full_name": REPO}},
                "head": {"sha": H, "ref": "prove", "repo": {"full_name": "x/r"}}}

    def fetch(self, path):
        self.calls.append(path)
        m = re.match(rf"^{R}/pulls\?state=open&base=main&per_page=100&page=(\d+)$", path)
        if m:
            k = self.pass_no.setdefault(("open", m.group(1)), 0)
            self.pass_no[("open", m.group(1))] += 1
            rows = self.open_pass(k)
            p = int(m.group(1))
            return rows[(p - 1) * 100:p * 100], self.headers
        m = re.match(rf"^{R}/pulls/(\d+)/reviews\?per_page=100&page=(\d+)$", path)
        if m:
            n, p = int(m.group(1)), int(m.group(2))
            k = self.pass_no.setdefault(("rev", n, p), 0)
            self.pass_no[("rev", n, p)] += 1
            rows = self.reviews_pass(n, k)
            return rows[(p - 1) * 100:p * 100], self.headers
        m = re.match(rf"^{R}/pulls/(\d+)$", path)
        if m:
            n = int(m.group(1))
            k = self.pass_no.setdefault(("pr", n), 0)
            self.pass_no[("pr", n)] += 1
            return self.pr_override.get((n, k), self.pr(n)), self.headers
        if path not in self.d:
            raise KeyError(path)
        return copy.deepcopy(self.d[path]), self.headers

    def open_pass(self, k):
        return self.open

    def reviews_pass(self, n, k):
        return self.reviews[n]


def run(world, numbers=(), **budget):
    return sh.sweep(sh.Reader(world.fetch, **budget), REPO, list(numbers), model, "2026-12-01T00:00:00Z")


def reasons(rep):
    return [r for d in rep["decisions"] for r in d["case_reasons"]]


# 1. a complete positive control
w = World()
rep = run(w)
d = rep["decisions"][0] if rep["decisions"] else {}
check("1. complete: every listing read to the end, complete_view true", rep["complete_view"] is True and
      rep["open_pulls_complete"] is True and not any(r.startswith("incomplete") for r in reasons(rep)), rep)
pr, files, commits, reviews = sh.collect(sh.Reader(World().fetch), REPO, 1, M, sh.tree_of(sh.Reader(World().fetch), REPO, M)[1])
snap = sh.snapshot(pr, files, commits, reviews, REPO, M, "4" * 40, [{"id": "S062"}], "def S062 : Prop", {"steps": []},
                   "2026-12-01T00:00:00Z", maintainer_ids=frozenset({MAINTAINER_ID}))
check("1. the snapshot conforms to the model's schema, with the proof file 'added' from Git objects",
      model.schema_errors(snap) == [] and files == [{"filename": "QPCP/Proofs/S062.lean", "status": "added", "sha": "3" * 40}],
      (model.schema_errors(snap), files))
check("1. ... and the model still waits (lifecycle, claims, evidence unread): coverage is not agreement",
      d.get("decision") == "wait" and d.get("eligible_if_enabled") is False, d)

# 2. open pull requests
for n in (0, 1, 100, 101, 250):
    w = World(n_open=n)
    rep = run(w, max_requests=5000)
    check(f"2. {n} open pull requests are read completely, twice", rep["open_pulls_complete"] is True
          and len(rep["decisions"]) == n, (rep.get("incomplete"), len(rep["decisions"])))
w = World(n_open=150)
w.open_pass = lambda k: w.open[:100] + [w.open[99]] + w.open[101:]
rep = run(w, max_requests=5000)
check("2. an entry repeated across pages is incomplete", rep["open_pulls_complete"] is False and "repeats" in rep.get("incomplete", ""), rep.get("incomplete"))
w = World(n_open=3)
w.open_pass = lambda k: w.open if k == 0 else [w.open[0], dict(w.open[1], updated_at="2026-12-01T00:00:01Z"), w.open[2]]
rep = run(w)
check("2. an update between the two passes is incomplete", "changed while it was read" in rep.get("incomplete", ""), rep.get("incomplete"))
w = World(n_open=3)
w.open_pass = lambda k: w.open if k == 0 else [w.open[0], w.pr(9), w.open[2]]
rep = run(w)
check("2. a deletion replaced by another entry (same count) is incomplete", "changed while it was read" in rep.get("incomplete", ""), rep.get("incomplete"))
w = World(n_open=1100)
rep = run(w, max_requests=50000)
check("2. more than the page bound (10 pages) is incomplete", "more than 10 pages" in rep.get("incomplete", ""), rep.get("incomplete"))

# 3. files from Git objects
for mode, label in (("100755", "an executable"), ("120000", "a symbolic link"), ("160000", "a submodule")):
    w = World(proof_mode=mode)
    w.d[f"{R}/git/trees/{'6' * 40}?recursive=1"]["tree"][-1]["type"] = "commit" if mode == "160000" else "blob"
    rep = run(w)
    st = [f["status"] for f in sh.collect(sh.Reader(w.fetch), REPO, 1, M, sh.tree_of(sh.Reader(w.fetch), REPO, M)[1])[1]]
    check(f"3. {label} ({mode}) is not 'added'", st == [f"added-mode-{mode}"] and rep["decisions"][0]["decision"] != "eligible", st)
w = World()
w.d[f"{R}/git/trees/{'6' * 40}?recursive=1"]["truncated"] = True
rep = run(w)
check("3. a truncated tree is incomplete", any("truncated" in r for r in reasons(rep)) and rep["complete_view"] is False, reasons(rep))
w = World()
w.d[f"{R}/git/commits/{MERGE}"]["parents"] = [{"sha": "9" * 40}, {"sha": H}]
rep = run(w)
check("3. a test merge that is not exactly [M, H] (main moved) is incomplete", any("[M, H]" in r for r in reasons(rep)), reasons(rep))
w = World()
w.pr_override[(1, 0)] = dict(w.pr(1), merge_commit_sha=None)
rep = run(w)
check("3. no test merge yet is incomplete", any("no test merge" in r for r in reasons(rep)), reasons(rep))
w = World()
w.pr_override[(1, 0)] = dict(w.pr(1), changed_files=2)
rep = run(w)
check("3. a tree count that disagrees with the pull request's count is incomplete", any("changed files" in r for r in reasons(rep)), reasons(rep))

# 4. commits
w = World()
w.d[f"{R}/compare/{M}...{H}"] = {"total_commits": 251, "commits": [{"sha": H, "commit": {"message": "x"}}] * 250}
rep = run(w)
check("4. compare listing fewer commits than total_commits is incomplete", any("250 of 251" in r for r in reasons(rep)), reasons(rep))

# 5. reviews
w = World()
rv = [{"id": i, "state": "COMMENTED", "user": {"login": "u"}} for i in range(1, 101)]
w.reviews[1] = rv + [rv[5]]
rep = run(w)
check("5. a review id repeated across pages is incomplete", any("repeats" in r for r in reasons(rep)), reasons(rep))
w = World()
w.reviews_pass = lambda n, k: [] if k == 0 else [{"id": 1, "state": "CHANGES_REQUESTED", "user": {"login": "u"}}]
rep = run(w)
check("5. a review added between the two passes is incomplete", any("changed while it was read" in r for r in reasons(rep)), reasons(rep))

# 6. the pull request changing during collection
for what, over in (("its head", {"head": {"sha": "d" * 40, "ref": "prove", "repo": {"full_name": "x/r"}}}),
                   ("its updated_at", {"updated_at": "2026-12-01T00:00:09Z"})):
    w = World()
    w.pr_override[(1, 1)] = dict(w.pr(1), **over)
    rep = run(w)
    check(f"6. the pull request changing {what} during collection is incomplete",
          any("changed while it was read" in r for r in reasons(rep)), reasons(rep))

# 7. budget and rate limit
w = World(n_open=5)
rep = run(w, max_requests=20)
check("7. a spent request budget leaves the rest NOT CONSIDERED, and the view incomplete",
      rep["not_considered"] and rep["complete_view"] is False and rep["requests"] <= 20, (rep["not_considered"], rep["requests"]))
w = World(n_open=3)
w.headers = {"X-RateLimit-Remaining": "150"}
rep = run(w)
check("7. a rate limit below the reserve stops reading: incomplete, never a guess",
      rep["complete_view"] is False and ("rate limit" in rep.get("incomplete", "") or rep["not_considered"]), rep.get("incomplete"))

# 8. strict parsing (through the real parser)
raw_dup = b'{"sha": "' + M.encode() + b'", "sha": "' + H.encode() + b'"}'
try:
    sh.loads_strict(raw_dup)
    dup_ok = False
except Exception:
    dup_ok = True
w = World()
real_fetch = w.fetch
w.fetch = lambda path: (sh.loads_strict(raw_dup), {}) if path == f"{R}/compare/{M}...{H}" else real_fetch(path)
rep = run(w)
check("8. a response with a repeated key is refused by the strict parser, and the read is incomplete",
      dup_ok and any("read failed" in r for r in reasons(rep)), reasons(rep))

# 10. identity separate from version (REVIEW229)
w = World(n_open=100)
dup_v2 = dict(w.pr(1), head={"sha": "e" * 40, "ref": "prove", "repo": {"full_name": "x/r"}}, updated_at="2026-12-01T00:00:05Z")
w.open_pass = lambda k: w.open + [dup_v2]            # PR 1 on page 1, another version of PR 1 on page 2, both passes
rep10 = run(w, max_requests=5000)
check("10. the same PR number with a different version across a page boundary is incomplete, never a 101st PR",
      rep10["open_pulls_complete"] is False and "repeats" in rep10.get("incomplete", "") and rep10["complete_view"] is False,
      (rep10.get("incomplete"), len(rep10["decisions"])))
w = World(n_open=101)
rep10c = run(w, max_requests=5000)
check("10. control: 101 distinct PRs across the same page boundary are complete",
      rep10c["open_pulls_complete"] is True and len(rep10c["decisions"]) == 101, rep10c.get("incomplete"))
w = World()
w.d[f"{R}/compare/{M}...{H}"] = {"total_commits": 2, "commits": [{"sha": H, "commit": {"message": "x"}}] * 2}
rep10d = run(w)
check("10. duplicate commit shas with a matching total are incomplete", any("sha twice" in r for r in reasons(rep10d))
      and rep10d["complete_view"] is False, reasons(rep10d))
w = World()
w.d[f"{R}/compare/{M}...{H}"] = {"total_commits": 2, "commits": [{"sha": "f" * 40, "commit": {"message": "x"}},
                                                                   {"sha": H, "commit": {"message": "Prove S062"}}]}
rep10e = run(w)
check("10. control: two distinct commits with a matching total are complete",
      rep10e["complete_view"] is True and not any(r.startswith("incomplete") for r in reasons(rep10e)), reasons(rep10e))
w = World()
w.reviews_pass = lambda n, k: [{"id": 5, "state": "CHANGES_REQUESTED" if k == 0 else "DISMISSED", "user": {"login": "u"},
                                "commit_id": H, "submitted_at": "2026-12-01T00:00:00Z"}]
rep10f = run(w)
check("10. a review whose state changes between passes (same id) is incomplete",
      any("changed while it was read" in r for r in reasons(rep10f)) and rep10f["complete_view"] is False, reasons(rep10f))
w = World()
w.reviews_pass = lambda n, k: [{"id": 5, "state": "DISMISSED", "user": {"login": "u"}, "commit_id": H,
                                "submitted_at": "2026-12-01T00:00:00Z"}]
rep10g = run(w)
check("10. control: an unchanged review in both passes is complete", rep10g["complete_view"] is True, reasons(rep10g))

# 11. maintainer identity: numeric ids from maintainers.json at M
def author(world, uid, assoc, login="someone"):
    world.pr = (lambda base: lambda n: dict(base(n), user={"id": uid, "login": login}, author_association=assoc))(world.pr)
    return world


MREF = "a maintainer's pull request: merged by hand"
for uid, assoc, login, want, what in (
        (MAINTAINER_ID, "OWNER", "maint", True, "the listed id (OWNER today)"),
        (MAINTAINER_ID, "MEMBER", "renamed-login", True, "the listed id after a rename and a move (MEMBER)"),
        (MAINTAINER_ID, "NONE", "x", True, "the listed id whatever its association"),
        (7, "OWNER", "maint", False, "an unlisted id with association OWNER and the old login"),
        (7, "MEMBER", "member", False, "an unlisted organization member (MEMBER)"),
        (7, "COLLABORATOR", "collab", False, "an unlisted collaborator (COLLABORATOR)"),
        (7, "NONE", "x", False, "an unlisted contributor")):
    w = author(World(), uid, assoc, login)
    rep11 = run(w)
    d = rep11["decisions"][0] if rep11["decisions"] else {}
    check(f"11. {what}: {'a maintainer (refused, merged by hand)' if want else 'not a maintainer'}",
          rep11["complete_view"] is True and (MREF in d.get("case_reasons", [])) == want, (rep11.get("incomplete"), d))
for what, body in (("missing", None), ("not canonical", json.dumps([{"id": MAINTAINER_ID, "login_at_review": "m"}])),
                   ("empty", "[]\n"), ("a string id", json.dumps([{"id": str(MAINTAINER_ID), "login_at_review": "m"}], indent=2) + "\n")):
    w = author(World(), 7, "NONE")
    if body is None:
        del w.d[f"{R}/contents/maintainers.json?ref={M}"]
    else:
        w.d[f"{R}/contents/maintainers.json?ref={M}"] = {"content": b64(body)}
    rep11 = run(w)
    check(f"11. maintainers.json at M {what}: the sweep is incomplete, nothing considered, never 'nobody is a maintainer'",
          "incomplete" in rep11 and not rep11["decisions"] and rep11["complete_view"] is False, rep11.get("incomplete"))
w = World(n_open=3)
run(w)
check("11. the list is read once per sweep, at M (not from a pull request)",
      w.calls.count(f"{R}/contents/maintainers.json?ref={M}") == 1
      and not any("maintainers.json" in c and c != f"{R}/contents/maintainers.json?ref={M}" for c in w.calls), w.calls)
# 11. the UNKNOWN identity state: never "contributor", never eligible
for what, body in (("deeply nested (a resource error)", "[" * 200000 + "]" * 200000 + "\n"),
                   ("larger than 64 KiB", MAINTAINERS + " " * 70000),
                   ("not base64", None)):
    w = author(World(), 7, "NONE")
    w.d[f"{R}/contents/maintainers.json?ref={M}"] = {"content": b64(body) if body is not None else "!!!not base64!!!"}
    rep11 = run(w)
    check(f"11. maintainers.json at M {what}: incomplete ('maintainer identity unknown'), nothing considered or eligible",
          "maintainer identity unknown" in rep11.get("incomplete", "") and not rep11["decisions"]
          and rep11["complete_view"] is False, rep11.get("incomplete"))
w = author(World(), 7, "NONE")
w.d[f"{R}/contents/scripts/maintainers.py?ref={M}"] = {"sha": "9" * 40}
rep11 = run(w)
check("11. the reader at M is not the one running (reader and list from different commits): incomplete, nothing considered",
      "not the reader running here" in rep11.get("incomplete", "") and not rep11["decisions"], rep11.get("incomplete"))
w = author(World(), 7, "NONE")
del w.d[f"{R}/contents/scripts/maintainers.py?ref={M}"]
rep11 = run(w)
check("11. no reader at M (a main before step 1): incomplete, nothing considered",
      "incomplete" in rep11 and not rep11["decisions"] and rep11["complete_view"] is False, rep11.get("incomplete"))
check("11. the reader's blob id is Git's (git hash-object)",
      READER_BLOB == subprocess.run(["git", "hash-object", str(ROOT / "scripts" / "maintainers.py")], capture_output=True,
                                    text=True).stdout.strip())
for what, user in (("a missing author id", {"login": "x"}), ("a null author id", {"id": None}),
                   ("a string author id", {"id": "7"}), ("a bool author id", {"id": True}), ("a zero author id", {"id": 0}),
                   ("an author id of 2**53", {"id": 2 ** 53}), ("no user at all", None)):
    w = World(n_open=2)
    w.pr = (lambda base: lambda n: dict(base(n), user=user) if n == 1 else base(n))(w.pr)
    w.open = [w.pr(n) for n in (1, 2)]
    rep11 = run(w)
    ds = {d["pr"]: d for d in rep11["decisions"]}
    d1 = ds.get(1, {})
    check(f"11. {what}: that pull request waits (incomplete, identity unknown), never eligible; the other is decided; "
          "the view is not complete",
          d1.get("decision") == "wait" and d1.get("eligible_if_enabled") is False
          and any("maintainer identity unknown" in r for r in d1.get("case_reasons", []))
          and 2 in ds and not any("maintainer identity unknown" in r for r in ds[2]["case_reasons"])
          and rep11["complete_view"] is False, (d1, rep11.get("incomplete")))
eligible = []
for body in (None, "[]\n", "[" * 200000 + "]" * 200000 + "\n"):
    for user in ({"id": 7}, {"id": None}, None):
        w = World()
        if body is None:
            del w.d[f"{R}/contents/maintainers.json?ref={M}"]
        else:
            w.d[f"{R}/contents/maintainers.json?ref={M}"] = {"content": b64(body)}
        w.pr = (lambda base, u: lambda n: dict(base(n), user=u))(w.pr, user)
        eligible += [d["pr"] for d in run(w)["decisions"] if d["eligible_if_enabled"]]
check("11. with an unknown list or an unknown author, the shadow never marks a pull request eligible", not eligible, eligible)
src11 = (ROOT / "scripts" / "automerge_shadow.py").read_text()
check("11. the shadow never reads author_association (no such key is read)", not re.search(r"[\x27\"]author_association[\x27\"]", src11))

# 9. statically: GET only
src = (ROOT / "scripts" / "automerge_shadow.py").read_text()
code = "\n".join(l.split("#", 1)[0] for l in src.split('"""', 2)[2].splitlines())
check("9. the client makes GET requests only (no POST, PATCH, PUT or DELETE; no GraphQL)",
      'method="GET"' in code and not re.search(r"\b(POST|PATCH|PUT|DELETE)\b|graphql", code))

print(f"{'FAILED' if fails else 'passed'}: {fails} failure(s)")
sys.exit(1 if fails else 0)
