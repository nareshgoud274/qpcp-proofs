#!/usr/bin/env python3
"""`check` on merge_group: the merge queue's event, taught to check.yml without turning anything on.

    python3 -I tests/test_merge_group.py

  1. Triggers and the one required status. check.yml runs on pull_request (branches [main], as before)
     and on merge_group (types [checks_requested], branches [main]). The required status is the job
     `check`, with no other name, on both events; no other job is called `check`. verify-main.yml still
     runs on push to main and not on merge_group; automerge.yml is still a forced dry run.
  2. Permissions and secrets. No secret is read and nothing may write: no `secrets.`, no `: write`.
     The top level stays `contents: read`; the only other grant is `pull-requests: read`, on the
     merge_group-only `group` job, and GH_TOKEN appears in that job only.
  3. One pull request per group, fail closed: the `group` step, executed against real Git fixtures
     (a file:// origin, as the runner's checkout has) and a stand-in gh. It accepts exactly a group
     commit with two parents, the group's base (main's current tip) and the head of the one pull
     request named by the queue's ref, open on main in this repository, and outputs that pull request's
     number, author's NUMERIC id (from the API), base and count of changed files. It refuses, writing
     no output: a malformed or foreign ref, another base branch, malformed shas, a run commit that is
     not the group's head, a stacked group (base not main's tip), main moved on, an octopus or
     squash-shaped group commit, a first parent that is not the base, a pull request whose head is not
     the second parent, an API failure, and every malformed or mismatching API answer.
  4. Routing by numeric id from the base. Every github.event.pull_request value in check.yml is, on
     merge_group, replaced by the `group` job's value (selected by event name) or sits in a step that
     runs on pull requests only. The route job's `who` step, executed for merge_group, decides from the
     queued pull request's author id (never the event's pull_request fields) against maintainers.json
     and scripts/maintainers.py read from the group's base: maintainer, contributor, or unknown for a
     missing id. The route job runs on merge_group only after `group` succeeded, and checks that its
     checkout is the group's base.
  5. The one-file gate on base_sha..head_sha. The pull-request job, on merge_group, first requires the
     checkout to be the group commit whose first parent is the base (so base...HEAD is
     base_sha..head_sha), then runs the unchanged gate with the group's base. Executed: one new proof
     passes even when main moved on after the pull request branched; a second file, a workflow change
     or a stacked group is refused.
  6. Hermetic fixtures (tests/hermetic_git.py), and the whole file again under a hostile Git
     environment aimed at a decoy, which stays unchanged.

Not covered here (needs a real queue; see the pull request's [to establish] items): the payload's exact
field values, the queue's construction of the group commit, and whether its merge fires push on main.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
import hermetic_git  # noqa: E402

hermetic_git.isolate("qpcp-merge-group-")
git = hermetic_git.git
fails = 0
GH_BASH = ["bash", "--noprofile", "--norc", "-eo", "pipefail", "-c"]   # GitHub's default `run` shell
OWNER_ID = 40625465
CHECK_YML = (ROOT / ".github/workflows/check.yml").read_text()
SEL = "github.event_name == 'merge_group' && "


def check(desc, okay, detail=""):
    global fails
    fails += not okay
    print(f"  {'ok  ' if okay else 'FAIL'}  {desc}" + ("" if okay else f": {str(detail)[:600]}"))


# ------------------------------------------------------------------ workflow text helpers (no YAML library)

def jobs(text):
    """{job id: its text}, from the `jobs:` block (two-space job keys)."""
    body = text.split("\njobs:\n", 1)[1]
    out, name, buf = {}, None, []
    for line in body.splitlines():
        m = re.match(r"^  ([A-Za-z0-9_-]+):\s*$", line)
        if m:
            if name:
                out[name] = "\n".join(buf)
            name, buf = m.group(1), []
        elif name:
            buf.append(line)
    if name:
        out[name] = "\n".join(buf)
    return out


def block(lines, start, indent):
    out = []
    for line in lines[start + 1:]:
        if line.strip() and len(line) - len(line.lstrip()) <= indent:
            break
        out.append(line[indent + 2:])
    while out and not out[-1].strip():
        out.pop()
    return out


def steps(job_text):
    """[(name or uses, if or '', env dict, run or None, raw text)] of a job's 6-space steps."""
    lines = job_text.splitlines()
    starts = [k for k, l in enumerate(lines) if l.startswith("      - ")]
    out = []
    for i, k in enumerate(starts):
        end = starts[i + 1] if i + 1 < len(starts) else len(lines)
        raw = lines[k:end]
        body = [l[8:] for l in raw[1:]]
        head = raw[0][8:]
        name = head[len("name: "):] if head.startswith("name: ") else head
        cond, env, run = "", {}, None
        for j, l in enumerate(body):
            if l.startswith("if: "):
                cond = l[4:]
            if l == "env:":
                env = dict(x.strip().split(": ", 1) for x in block(body, j, 0) if ": " in x)
            if l == "run: |":
                run = "\n".join(block(body, j, 0))
            elif l.startswith("run: "):
                run = l[5:]
        out.append((name, cond, env, run, "\n".join(raw)))
    return out


def step(job_text, name):
    for s in steps(job_text):
        if s[0] == name:
            return s
    raise KeyError(name)


def resolve(value, ctx):
    """${{ a.b }} and ${{ a.b == 'lit' && c.d || e.f }}, with GitHub's semantics (see test_maintainers)."""
    def path(p):
        v = ctx
        for part in p.split("."):
            v = v.get(part) if isinstance(v, dict) else None
        return v

    def one(m):
        expr = m.group(1).strip()
        sel = re.fullmatch(r"([A-Za-z0-9_.-]+) == '([^']*)' && ([A-Za-z0-9_.-]+) \|\| ([A-Za-z0-9_.-]+)", expr)
        if sel:
            x = path(sel.group(3)) if path(sel.group(1)) == sel.group(2) else None
            v = x if x not in (None, "", 0, False) else path(sel.group(4))
        else:
            assert re.fullmatch(r"[A-Za-z0-9_.-]+", expr), expr
            v = path(expr)
        return "" if v is None else str(v)
    return re.sub(r"\$\{\{\s*(.+?)\s*\}\}", one, value)


def run_step(env, run, cwd, ctx, extra_env=None):
    out = Path(tempfile.mkdtemp()) / "github_output"
    out.write_text("")
    e = {k: resolve(v, ctx) for k, v in env.items()}
    p = subprocess.run(GH_BASH + [run], cwd=cwd, capture_output=True, text=True,
                       env=dict(os.environ, GITHUB_OUTPUT=str(out), **e, **(extra_env or {})))
    outs = dict(l.split("=", 1) for l in out.read_text().splitlines() if "=" in l)
    return p.returncode, outs, p.stdout + p.stderr


J = jobs(CHECK_YML)


# ------------------------------------------------------------------ 1. triggers and the required status

def test_triggers():
    on = CHECK_YML.split("\non:\n", 1)[1].split("\n\n", 1)[0]
    check("1. check.yml triggers: pull_request on main (unchanged) and merge_group checks_requested on main",
          on == "  pull_request:\n    branches: [main]\n  merge_group:\n    types: [checks_requested]\n    branches: [main]", on)
    c = J.get("check", "")
    names = {j: re.search(r"^    name: (.*)$", b, re.M) for j, b in J.items()}
    check("1. the required status is the job `check`: no name override, so the same name on both events",
          "check" in J and names["check"] is None, names.get("check"))
    check("1. no other job is called `check`", all(m is None or m.group(1).strip() != "check" for j, m in names.items() if j != "check"),
          {j: m.group(1) for j, m in names.items() if m})
    check("1. `check` still needs every routed job, runs always, and has no event condition",
          "    needs: [route, research, pull-request, attack-tests]\n    if: always()\n" in c + "\n"
          and "event_name" not in c, c[:300])
    check("1. concurrency: the pull request's number as before, the queue ref for a merge group",
          "  group: check-${{ github.event.pull_request.number || github.ref }}\n  cancel-in-progress: true" in CHECK_YML)
    vm = (ROOT / ".github/workflows/verify-main.yml").read_text()
    von = vm.split("\non:\n", 1)[1].split("\npermissions:", 1)[0]
    check("1. verify-main still runs on push to main (a queue merge is a push to main), and not on merge_group",
          von.startswith("  push:\n    branches: [main]\n") and "merge_group" not in vm
          and "    if: github.ref == 'refs/heads/main'" in vm, von)
    am = (ROOT / ".github/workflows/automerge.yml").read_text()
    perms = am.split("\npermissions:\n", 1)[1].split("\n\n", 1)[0]
    runs = re.findall(r"^\s*run: (.*)$", am, re.M)
    check("1. automerge.yml is still a forced dry run: the sweep passes --dry-run, the dispatch step is off, "
          "permissions are read-only, and it has no merge_group",
          "python3 scripts/automerge.py --dry-run" in runs
          and all("--dry-run" in r for r in runs if "automerge.py" in r)
          and "        if: false  # disabled while automerge runs in dry-run mode only" in am
          and all(l.strip().endswith(": read") for l in perms.strip().splitlines()) and "merge_group" not in am,
          (runs, perms))


# ------------------------------------------------------------------ 2. permissions and secrets

def test_permissions():
    code = [l for l in CHECK_YML.splitlines() if not l.lstrip().startswith("#")]
    text = "\n".join(code)
    check("2. no secret is read", "secrets." not in text and "secrets[" not in text)
    check("2. nothing may write", not re.search(r":\s*write\b", text) and "write-all" not in text)
    grants = [l for l in code if re.match(r"^\s*(permissions|contents|pull-requests|statuses|actions|checks|issues|id-token|"
                                          r"deployments|packages|pages|repository-projects|security-events|attestations|models):", l)]
    check("2. permissions: top-level contents: read; the group job alone adds pull-requests: read",
          grants == ["permissions:", "  contents: read", "    permissions:", "      contents: read", "      pull-requests: read"]
          and "      pull-requests: read" in J["group"], grants)
    holders = [j for j, b in J.items() if "GH_TOKEN" in b or "github.token" in b]
    check("2. the token is handed to the group job only", holders == ["group"], holders)
    g = J["group"]
    conds = [s[1] for s in steps(g)]
    check("2. the group job is never skipped (a skipped job skips all that need it), but each of its steps runs on "
          "merge_group only; no credentials persisted; it runs no repository script",
          not re.search(r"^    if:", g, re.M) and conds == ["github.event_name == 'merge_group'"] * 2
          and "persist-credentials: false" in g
          and not re.search(r"scripts/|tests/|\./", step(g, "One pull request on main's tip, and its author's numeric id (API, read-only)")[3]),
          g[:300])


# ------------------------------------------------------------------ 3. the group step, executed

RESOLVE = "One pull request on main's tip, and its author's numeric id (API, read-only)"


class Queue:
    """origin (bare, file://) with main at B; a pull request branch that adds one proof; and the queue's
    group commit T = merge(B, pull request head), first parent B, as GitHub builds it for group size 1."""

    def __init__(self):
        self.root = Path(tempfile.mkdtemp())
        self.origin = self.root / "origin.git"
        git(self.root, "init", "-q", "--bare", "-b", "main", str(self.origin))
        git(self.origin, "config", "uploadpack.allowAnySHA1InWant", "true")
        self.url = self.origin.resolve().as_uri()
        self.dev = self.root / "dev"
        git(self.root, "init", "-q", "-b", "main", str(self.dev))
        self.write("README", "base\n")
        self.fork = self.commit("fork point")
        self.write("NOTES", "main moved on after the pull request branched\n")
        self.base = self.commit("main")
        git(self.dev, "checkout", "-q", "-b", "pr", self.fork)
        self.write("QPCP/Proofs/S777.lean", "theorem x : True := trivial\n")
        self.pr_head = self.commit("prove S777")
        git(self.dev, "checkout", "-q", "-b", "other", self.fork)
        self.write("QPCP/Proofs/S778.lean", "theorem y : True := trivial\n")
        self.other_head = self.commit("prove S778")
        self.group = self.merge(self.base, self.pr_head)
        self.push("main", self.base)
        self.push(f"gh-readonly-queue/main/pr-7-{self.base}", self.group)

    def write(self, rel, text):
        p = self.dev / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)

    def commit(self, msg):
        git(self.dev, "add", "-A")
        git(self.dev, "-c", "commit.gpgsign=false", "commit", "-q", "--allow-empty", "-m", msg)
        return git(self.dev, "rev-parse", "HEAD")

    def merge(self, *parents, msg="Merge pull request #7"):
        tree_src = parents
        git(self.dev, "checkout", "-q", "--detach", tree_src[0])
        git(self.dev, "-c", "commit.gpgsign=false", "merge", "-q", "--no-ff", "--no-edit", "-m", msg, *tree_src[1:])
        return git(self.dev, "rev-parse", "HEAD")

    def squash(self, base, head):
        git(self.dev, "checkout", "-q", "--detach", base)
        git(self.dev, "merge", "-q", "--squash", head)
        return self.commit("squashed")

    def push(self, ref, sha):
        git(self.dev, "push", "-q", "--force", self.url, f"{sha}:refs/heads/{ref}")

    def runner(self, base):
        """The runner's checkout: a clone of origin at the group's base (actions/checkout, depth 1)."""
        w = Path(tempfile.mkdtemp()) / "w"
        git(self.root, "clone", "-q", "--no-checkout", "--depth", "1", self.url, str(w))
        git(w, "fetch", "-q", "--depth", "1", "origin", base)
        git(w, "checkout", "-q", "--detach", base)
        return w


def fake_gh(answer, fail=False):
    d = Path(tempfile.mkdtemp())
    (d / "answer.json").write_bytes(answer if isinstance(answer, bytes) else json.dumps(answer).encode())
    log = d / "gh.log"
    gh = d / "gh"
    gh.write_text("#!/bin/sh\n"
                  f"printf '%s\\n' \"$*\" >> '{log}'\n"
                  + ("exit 1\n" if fail else f"cat '{d / 'answer.json'}'\n"))
    gh.chmod(0o755)
    return d, log


def pr_answer(q, **over):
    a = {"number": 7, "state": "open", "merged": False, "user": {"id": 84180901, "login": "volunteer"},
         "base": {"ref": "main", "repo": {"id": 1469443592}}, "head": {"sha": q.pr_head}, "changed_files": 1}
    for k, v in over.items():
        if v is DROP:
            a.pop(k, None)
        else:
            a[k] = v
    return a


DROP = object()


def mg_ctx(q, base=None, head=None, head_ref=None, base_ref="refs/heads/main", sha=None, repo_id=1469443592):
    base = q.base if base is None else base
    head = q.group if head is None else head
    return {"github": {
        "event_name": "merge_group", "repository": "example/qpcp-proofs", "repository_id": repo_id, "token": "t",
        "sha": head if sha is None else sha,
        "event": {"merge_group": {"head_ref": f"refs/heads/gh-readonly-queue/main/pr-7-{base}" if head_ref is None else head_ref,
                                  "base_ref": base_ref, "base_sha": base, "head_sha": head}}}}


def resolve_group(q, ctx, answer=None, gh_fail=False, where=None):
    env, run = step(J["group"], RESOLVE)[2:4]
    d, log = fake_gh(pr_answer(q) if answer is None else answer, gh_fail)
    w = where or q.runner(q.base)
    rc, outs, text = run_step(env, run, w, ctx, {"PATH": f"{d}:{os.environ['PATH']}"})
    return rc, outs, text, (log.read_text() if log.exists() else "")


def test_group_step():
    env, run = step(J["group"], RESOLVE)[2:4]
    check("3. the group step reads the queue's head ref, base ref, base and head shas, the run's commit and the repository id",
          env == {"GH_TOKEN": "${{ github.token }}", "REPO": "${{ github.repository }}", "REPO_ID": "${{ github.repository_id }}",
                  "HEAD_REF": "${{ github.event.merge_group.head_ref }}", "BASE_REF": "${{ github.event.merge_group.base_ref }}",
                  "BASE_SHA": "${{ github.event.merge_group.base_sha }}", "HEAD_SHA": "${{ github.event.merge_group.head_sha }}",
                  "GROUP_SHA": "${{ github.sha }}"}, env)
    co = J["group"].split("    steps:\n", 1)[1].split("\n\n", 1)[0]
    check("3. the group job checks out the group's base, not the group commit",
          "ref: ${{ github.event.merge_group.base_sha }}" in co and "persist-credentials: false" in co, co)

    q = Queue()
    rc, outs, text, log = resolve_group(q, mg_ctx(q))
    check("3. one pull request on main's tip: accepted, with the API's author id and count, the base and the PR head",
          rc == 0 and outs == {"pr_number": "7", "author_id": "84180901", "changed_files": "1", "pr_head_sha": q.pr_head,
                               "base_sha": q.base}, (rc, outs, text[-400:]))
    check("3. ... the API read is GET repos/<repo>/pulls/<N> for the ref's number, and only that",
          log.strip() == "api repos/example/qpcp-proofs/pulls/7", log)
    rc, outs, text, _ = resolve_group(q, mg_ctx(q, head_ref=f"gh-readonly-queue/main/pr-7-{q.base}"))
    check("3. the same ref without refs/heads/ is accepted (its exact form is to be established)", rc == 0, text[-300:])

    def refused(what, ctx=None, answer=None, gh_fail=False, where=None, contains=""):
        rc, outs, text, _ = resolve_group(q, ctx or mg_ctx(q), answer, gh_fail, where)
        ok = rc == 1 and outs == {} and "::error::merge group refused: " in text and contains in text
        check(f"3. refused, no output: {what}", ok, (rc, outs, text[-400:]))

    for ref in ("refs/heads/feature", f"refs/heads/gh-readonly-queue/main/pr-07-{q.base}",
                f"refs/heads/gh-readonly-queue/dev/pr-7-{q.base}", "refs/heads/gh-readonly-queue/main/pr-7",
                f"refs/heads/gh-readonly-queue/main/pr-7-{q.base}\nx", f"refs/heads/gh-readonly-queue/main/pr-7-{q.base.upper()}", ""):
        refused(f"head ref {ref[:60]!r}", mg_ctx(q, head_ref=ref), contains="head ref")
    refused("a group that targets another branch", mg_ctx(q, base_ref="refs/heads/dev"), contains="does not target main")
    refused("a malformed base sha", mg_ctx(q, base="x" * 40), where=q.runner(q.base))
    refused("a malformed head sha", mg_ctx(q, head="abc", sha="abc"))
    refused("a run commit that is not the group's head", mg_ctx(q, sha=q.base), contains="not the group's head")
    refused("a malformed repository id", mg_ctx(q, repo_id="12 "))

    # Stacked: a group built on another group ahead of it (build concurrency > 1).
    q.push("gh-readonly-queue/main/pr-6-" + q.base, q.merge(q.base, q.other_head, msg="Merge pull request #6"))
    ahead = git(q.dev, "rev-parse", "HEAD")
    stacked = q.merge(ahead, q.pr_head)
    q.push(f"gh-readonly-queue/main/pr-7-{ahead}", stacked)
    refused("a stacked group (its base is the group ahead, not main's tip)", mg_ctx(q, base=ahead, head=stacked),
            where=q.runner(ahead), contains="not main's current tip")
    # main moved on after the group was built (a stale run).
    q.push("moved", q.base)
    newer = q.merge(q.base, q.other_head, msg="something else")
    q.push("main", newer)
    refused("main has moved on since the group was built", contains="not main's current tip")
    q.push("main", q.base)

    def group_with(sha, label):
        q.push(f"gh-readonly-queue/main/pr-7-{label}", sha)
        return sha

    octo = group_with(q.merge(q.base, q.pr_head, q.other_head), "octopus")
    refused("an octopus group commit (three parents)", mg_ctx(q, head=octo), contains="3 parent(s)")
    sq = group_with(q.squash(q.base, q.pr_head), "squash")
    refused("a squash-shaped group commit (one parent)", mg_ctx(q, head=sq), contains="1 parent(s)")
    rev = group_with(q.merge(q.pr_head, q.base), "reversed")
    refused("a group commit whose first parent is not the base", mg_ctx(q, head=rev), contains="first parent")
    refused("a pull request whose head is not the group's second parent", answer=pr_answer(q, head={"sha": q.other_head}),
            contains="at the group's second parent")
    refused("the API read fails", gh_fail=True, contains="could not be read from the API")
    for what, over, why in (
            ("closed", {"state": "closed"}, "open"), ("merged", {"merged": True}, "open"),
            ("no merged field", {"merged": DROP}, "open"), ("merged null", {"merged": None}, "open"),
            ("merged as the string \"true\"", {"merged": "true"}, "open"), ("merged as the integer 1", {"merged": 1}, "open"),
            ("merged as the string \"false\"", {"merged": "false"}, "open"), ("merged as the integer 0", {"merged": 0}, "open"),
            ("on another base branch", {"base": {"ref": "dev", "repo": {"id": 1469443592}}}, "on main"),
            ("in another repository", {"base": {"ref": "main", "repo": {"id": 5}}}, "on main"),
            ("another number", {"number": 8}, "the number"), ("a number as a string", {"number": "7"}, "the number"),
            ("a number as a bool", {"number": True}, "the number"),
            ("no author", {"user": DROP}, "author id"), ("an author id as a string", {"user": {"id": "84180901"}}, "author id"),
            ("an author id of 0", {"user": {"id": 0}}, "author id"), ("an author id as a bool", {"user": {"id": True}}, "author id"),
            ("an author id of 2**53", {"user": {"id": 2 ** 53}}, "author id"),
            ("no changed_files", {"changed_files": DROP}, "changed files"),
            ("changed_files as a string", {"changed_files": "1"}, "changed files")):
        refused(f"the API's pull request: {what}", answer=pr_answer(q, **over), contains=why)
    refused("the API's answer is not JSON", answer=b"<html>", contains="not JSON")
    refused("the API's answer is a list", answer=[pr_answer(q)])
    refused("the API's answer is over 1 MiB", answer=json.dumps(pr_answer(q, pad="x" * 1_100_000)).encode(), contains="too large")


# ------------------------------------------------------------------ 4. routing by numeric id from the base

def test_routing():
    code = [l for l in CHECK_YML.splitlines() if not l.lstrip().startswith("#")]
    bad = []
    for j, body in J.items():
        for name, cond, env, run, raw in steps(body):
            for l in raw.splitlines():
                if "github.event.pull_request." not in l or l.lstrip().startswith("#"):
                    continue
                selected = re.search(r"\$\{\{ github\.event_name == 'merge_group' && needs\.(group|route)\.outputs\.[a-z_]+ "
                                     r"\|\| github\.event\.pull_request\.[a-z_.]+ \}\}", l)
                if not selected and "github.event_name == 'pull_request'" not in cond:
                    bad.append(f"{j}/{name}: {l.strip()}")
    outside = [l for l in code if "github.event.pull_request." in l and not l.startswith("      ")]
    check("4. every github.event.pull_request read is replaced on merge_group by the group's value, or is in a "
          "pull-request-only step (the concurrency key falls back to the queue ref)",
          not bad and outside == ["  group: check-${{ github.event.pull_request.number || github.ref }}"], (bad, outside))
    uses = []
    for j, body in J.items():
        for name, cond, env, run, raw in steps(body):
            for l in raw.splitlines():
                if ("needs.group.outputs." in l or "queue_" in l) and not l.lstrip().startswith("#"):
                    if SEL not in l and "github.event_name == 'merge_group'" not in cond:
                        uses.append(f"{j}/{name}: {l.strip()}")
    check("4. the group job's values are used only on merge_group", not uses, uses)
    ro = J["route"]
    check("4. route needs `group` and runs only if it succeeded (no condition of its own, so nothing downstream is skipped)",
          "    needs: group\n" in ro and not re.search(r"^    if:", ro, re.M), ro[:500])
    check("4. route passes the group's base and count on (empty on pull_request)",
          "      queue_base_sha: ${{ needs.group.outputs.base_sha }}" in ro
          and "      queue_changed_files: ${{ needs.group.outputs.changed_files }}" in ro)
    names = [s[0] for s in steps(ro)]
    check("4. route: checkout, who, then (merge_group) the checkout is the group's base, before any script runs",
          names[1:3] == ["Is the author a listed maintainer (numeric id; the base commit's reader and list)",
                         "The checkout is the group's base commit (merge_group)"], names)
    for job in ("route", "research"):
        _, cond, env, run, _ = step(J[job], "The checkout is the group's base commit (merge_group)")
        bad_cases = []
        for base, head_is, want in (("a" * 40, "a" * 40, 0), ("a" * 40, "b" * 40, 1), ("", "a" * 40, 1), ("A" * 40, "A" * 40, 1)):
            d = Path(tempfile.mkdtemp())
            (d / "git").write_text(f"#!/bin/sh\necho {head_is}\n")
            (d / "git").chmod(0o755)
            rc, _, _ = run_step({"BASE_SHA": base}, run, d, {}, {"PATH": f"{d}:{os.environ['PATH']}"})
            if rc != want:
                bad_cases.append((base[:4], head_is[:4], rc))
        check(f"4. {job}: the base-checkout guard runs on merge_group only and refuses any other checkout",
              cond == "github.event_name == 'merge_group'" and not bad_cases, (cond, bad_cases))

    # The who step, executed for merge_group: the queued pull request's author id from the group job.
    name, cond, env, run, _ = step(ro, "Is the author a listed maintainer (numeric id; the base commit's reader and list)")
    d = Path(tempfile.mkdtemp())
    (d / "scripts").mkdir()
    shutil.copy(ROOT / "scripts" / "maintainers.py", d / "scripts" / "maintainers.py")
    shutil.copy(ROOT / "maintainers.json", d / "maintainers.json")
    git(d, "init", "-q", "-b", "main")
    git(d, "add", "-A")
    git(d, "-c", "commit.gpgsign=false", "commit", "-q", "-m", "base")
    base = git(d, "rev-parse", "HEAD")
    w = Path(tempfile.mkdtemp())      # the who step needs no checkout of its own: it reads base objects
    git(w, "init", "-q")
    git(w, "fetch", "-q", str(d), base)
    listed = json.loads((ROOT / "maintainers.json").read_text())
    owner = listed[0]["id"] if isinstance(listed, list) and listed and isinstance(listed[0], dict) else OWNER_ID

    def ctx(author, pr_user=None):
        return {"github": {"event_name": "merge_group", "event": {"pull_request": {"user": {"id": pr_user}, "base": {"sha": "f" * 40}}} if pr_user else {}},
                "needs": {"group": {"outputs": {"author_id": author, "base_sha": base}}}}

    for what, c, want in (("the queued pull request's author is listed at the base", ctx(owner), "true"),
                          ("an unlisted author", ctx(84180901), "false"),
                          ("an unlisted author, with a listed id in stray pull_request fields", ctx(84180901, owner), "false"),
                          ("no author id from the group job", ctx(""), "unknown"),
                          ("a malformed author id", ctx("40625465 "), "unknown")):
        rc, outs, text = run_step(env, run, w, c)
        check(f"4. who on merge_group: {what}: maintainer={want}", rc == 0 and outs.get("maintainer") == want, (rc, outs, text[-300:]))
    rc, outs, text = run_step(env, run, w, {"github": {"event_name": "merge_group"},
                                            "needs": {"group": {"outputs": {"author_id": owner, "base_sha": "e" * 40}}}})
    check("4. who on merge_group: a base the runner does not have: unknown", outs.get("maintainer") == "unknown", outs)


# ------------------------------------------------------------------ 5. the one-file gate on base_sha..head_sha

BIND = "The tested commit is the group commit on its base (merge_group)"
GATE = "Refuse anything but one new contribution file"


def test_gate():
    pr = J["pull-request"]
    names = [s[0] for s in steps(pr)]
    check("5. pull-request: the group-commit binding comes right before the gate",
          BIND in names and GATE in names and names.index(BIND) + 1 == names.index(GATE), names)
    _, bcond, benv, brun, _ = step(pr, BIND)
    _, gcond, genv, grun, _ = step(pr, GATE)
    check("5. the binding runs on merge_group only, with the group's base and the run's commit",
          bcond == "github.event_name == 'merge_group'"
          and benv == {"BASE_SHA": "${{ needs.route.outputs.queue_base_sha }}", "GROUP_SHA": "${{ github.sha }}"}, (bcond, benv))
    check("5. the gate itself is unchanged, and on merge_group gets the group's base",
          gcond == "needs.route.outputs.maintainer != 'true'" and grun == 'scripts/ci_contribution.sh gate "$BASE_SHA"'
          and genv == {"BASE_SHA": "${{ github.event_name == 'merge_group' && needs.route.outputs.queue_base_sha "
                                   "|| github.event.pull_request.base.sha }}"}, (gcond, grun, genv))
    for name in ("Prepare the statement preview", "Upload the statement preview"):
        cond = step(pr, name)[1]
        check(f"5. {name}: pull requests only", cond == "success() && github.event_name == 'pull_request' && "
                                                       "needs.route.outputs.maintainer != 'true'", cond)

    def tree_repo():
        d = Path(tempfile.mkdtemp()) / "r"
        d.mkdir()
        (d / "scripts").mkdir()
        for f in ("ci_contribution.sh", "logsafe.py"):
            shutil.copy(ROOT / "scripts" / f, d / "scripts" / f)
        (d / "README").write_text("x\n")
        git(d, "init", "-q", "-b", "main")
        git(d, "add", "-A")
        git(d, "-c", "commit.gpgsign=false", "commit", "-q", "-m", "fork point")
        return d

    def commit(d, files, msg):
        for rel, text in files.items():
            (d / rel).parent.mkdir(parents=True, exist_ok=True)
            (d / rel).write_text(text)
        git(d, "add", "-A")
        git(d, "-c", "commit.gpgsign=false", "commit", "-q", "-m", msg)
        return git(d, "rev-parse", "HEAD")

    def merge(d, first, second, msg="group"):
        git(d, "checkout", "-q", "--detach", first)
        git(d, "-c", "commit.gpgsign=false", "merge", "-q", "--no-ff", "--no-edit", "-m", msg, second)
        return git(d, "rev-parse", "HEAD")

    def build(pr_files):
        d = tree_repo()
        fork = git(d, "rev-parse", "HEAD")
        base = commit(d, {"NOTES": "main moved on\n"}, "main")
        git(d, "checkout", "-q", "-b", "pr", fork)
        head = commit(d, pr_files, "pr")
        return d, base, head, merge(d, base, head)

    def run_both(d, base, group):
        git(d, "checkout", "-q", "--detach", group)
        rc1, _, t1 = run_step(benv, brun, d, {"github": {"sha": group}, "needs": {"route": {"outputs": {"queue_base_sha": base}}}})
        rc2, _, t2 = run_step(genv, grun, d, {"github": {"event_name": "merge_group"}, "needs": {"route": {"outputs": {"queue_base_sha": base}}}})
        return rc1, rc2, t1 + t2

    d, base, _, group = build({"QPCP/Proofs/S777.lean": "theorem x : True := trivial\n"})
    rc1, rc2, text = run_both(d, base, group)
    check("5. one new proof, with main moved on since the branch: binding and gate pass on base_sha..head_sha",
          (rc1, rc2) == (0, 0) and "gate: one new contribution file" in text and f"{base}..{group}" in text, text[-400:])
    d, base, _, group = build({"QPCP/Proofs/S777.lean": "x\n", "QPCP/Proofs/S778.lean": "y\n"})
    rc1, rc2, text = run_both(d, base, group)
    check("5. two files in the one pull request: the gate refuses", rc1 == 0 and rc2 == 1 and "changes 2" in text, text[-300:])
    d, base, _, group = build({".github/workflows/check.yml": "x\n"})
    rc1, rc2, text = run_both(d, base, group)
    check("5. a workflow change: the gate refuses", rc1 == 0 and rc2 == 1 and "REJECTED" in text, text[-300:])
    # Stacked: another group's pull request ahead of this one; with the main base given, the binding
    # refuses, and the gate would see both pull requests' files.
    d, base, head, _ = build({"QPCP/Proofs/S777.lean": "x\n"})
    git(d, "checkout", "-q", "-b", "other", base)
    other = commit(d, {"QPCP/Proofs/S778.lean": "y\n"}, "other")
    ahead = merge(d, base, other)
    stacked = merge(d, ahead, head)
    rc1, rc2, text = run_both(d, base, stacked)
    check("5. a stacked group checked against main's base: the binding refuses (and the gate sees 2 files)",
          rc1 == 1 and "first parent is not the base" in text and rc2 == 1, text[-300:])
    git(d, "checkout", "-q", "--detach", base)
    sq = commit(d, {"QPCP/Proofs/S777.lean": "x\n"}, "squash-shaped")
    rc1, _, text = run_both(d, base, sq)
    check("5. a single-parent group commit: the binding refuses", rc1 == 1 and "not a merge of exactly two parents" in text, text[-300:])


def main():
    print("check on merge_group (.github/workflows/check.yml)")
    for t in (test_triggers, test_permissions, test_group_step, test_routing, test_gate):
        try:
            t()
        except Exception as e:      # one part failing does not hide the others
            import traceback
            traceback.print_exc()
            check(f"{t.__name__} ran to completion", False, repr(e))
    hermetic_git.self_check(Path(__file__).resolve(), check)
    print(f"{'FAILED' if fails else 'passed'}: {fails} failure(s)")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
