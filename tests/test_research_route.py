#!/usr/bin/env python3
"""The research-only route of `check` (lanes addendum section 5, PR B; #176).

    python3 -I tests/test_research_route.py

  1. Classification, on real Git fixture repositories (merge commits made as GitHub makes them):
     one added regular research file takes the research route; a second file, a modification,
     a deletion, mode 100755, a symlink, a submodule, an odd or non-UTF-8 name, a mixed change,
     a disagreeing event count, or a merge commit not on the captured base is refused; a change
     outside research/ takes the contribution route; the maintainer's takes the maintainer
     route. When main has advanced, the one defined comparison (merge commit against its own
     first parent, the captured base) still sees only the pull request's file.
  2. Validation reads the one blob as data (bounded), and runs the form validator on it.
  3. The workflow, statically: the research route checks out only the base commit, never runs
     Lean, the cache, the sandbox or any pull-request content; every Lean step is in a job that
     the research route skips; no permission is added; the required status is still `check`.
  4. The aggregate `check` job's shell logic, executed for every combination of results: it
     passes exactly for the allowed combinations of each route.
  5. Hermetic fixtures (tests/hermetic_git.py): the whole file runs again with GIT_DIR,
     GIT_WORK_TREE, GIT_INDEX_FILE, GIT_OBJECT_DIRECTORY, HOME and a global config aimed at a
     decoy repository, which must stay unchanged (REVIEW179-R2, R2-B1).
"""

import importlib.util
import itertools
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
fails = 0


def check(desc, okay, detail=""):
    global fails
    fails += not okay
    print(f"  {'ok  ' if okay else 'FAIL'}  {desc}" + ("" if okay else f": {str(detail)[:500]}"))


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


route = load("research_route", ROOT / "scripts" / "research_route.py")
form = load("research_form", ROOT / "scripts" / "research_form.py")
T = load("test_research_helpers", ROOT / "tests" / "test_research.py")

sys.path.insert(0, str(ROOT / "tests"))
import hermetic_git  # noqa: E402  (shared with #194)

# REVIEW179-R2 R2-B1: before any fixture, no inherited GIT_* variable, no system or global config, a
# private HOME, and every temporary folder under one private root with a Git ceiling there; the
# script's own git calls (in research_route) run in this process, so this is process-wide.
hermetic_git.isolate("qpcp-research-route-")
ENV = dict(os.environ)


def g(repo, *args, data=None):
    p = subprocess.run(["git", "-C", str(repo), "-c", "commit.gpgsign=false", *args], input=data, capture_output=True, env=ENV)
    if p.returncode:
        raise RuntimeError(p.stderr.decode("utf-8", "replace")[:300])
    return p.stdout.decode("utf-8", "replace").strip()


GOOD = T.dump(T.attempt("a1"))
GOOD_PATH = "research/attempt-log/a1.r1.json"


class Repo:
    def __init__(self, tmp):
        self.d = Path(tmp)
        g(self.d, "init", "-q", "-b", "main")
        (self.d / "README").write_text("x\n")
        (self.d / "research/map").mkdir(parents=True)
        (self.d / "research/map/old.md").write_text("old\n")
        (self.d / "research/attempt-log").mkdir(parents=True)
        (self.d / "research/attempt-log/old.r1.json").write_bytes(GOOD.replace(b'"a1"', b'"old"'))
        g(self.d, "add", "-A")
        g(self.d, "commit", "-q", "-m", "base")
        self.base = g(self.d, "rev-parse", "HEAD")

    def pr(self, change, base=None):
        """A head branch from the base with `change` applied, and GitHub's merge commit of it into `base`."""
        base = base or self.base
        g(self.d, "checkout", "-q", "--detach", self.base)
        if change(self.d) != "index-only":
            g(self.d, "add", "-A")
        g(self.d, "commit", "-q", "--allow-empty", "-m", "head")
        head = g(self.d, "rev-parse", "HEAD")
        g(self.d, "checkout", "-q", "--detach", self.base)
        return merge_commit(self.d, base, head)


def merge_commit(d, base, head):
    """A merge commit of head into base, as GitHub makes one: built from trees, nothing checked out."""
    tree = g(d, "merge-tree", "--write-tree", base, head).splitlines()[0]
    return g(d, "commit-tree", tree, "-p", base, "-p", head, "-m", "merge")


def write(path, data, mode=None):
    def f(d):
        p = d / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
        if mode:
            os.chmod(p, mode)
    return f


def non_utf8(d):
    """A path that is not UTF-8, made in the index (some file systems refuse it on disk)."""
    blob = g(d, "hash-object", "-w", "--stdin", data=GOOD)
    p = subprocess.run([b"git", b"-C", os.fsencode(str(d)), b"update-index", b"--add", b"--cacheinfo",
                        b"100644," + blob.encode() + b",research/attempt-log/\xff.r1.json"], capture_output=True, env=ENV)
    if p.returncode:
        raise RuntimeError(p.stderr.decode()[:300])
    return "index-only"


def classify(repo, base, merge, changed, maintainer=False):
    try:
        return route.classify_entries(route.delta(base, merge, repo=repo.d), changed, maintainer, form)
    except route.RouteError as e:
        return ("REJECTED", str(e))


def test_classification():
    with tempfile.TemporaryDirectory() as tmp:
        R = Repo(tmp)
        m = R.pr(write(GOOD_PATH, GOOD))
        check("1. one added regular research file: the research route", classify(R, R.base, m, 1) == ("research", GOOD_PATH),
              classify(R, R.base, m, 1))
        check("1. ... but not if the event counts 2 changed files", classify(R, R.base, m, 2)[0] == "REJECTED")
        check("1. ... the maintainer's pull request keeps the maintainer route", classify(R, R.base, m, 1, True)[0] == "maintainer")
        cases = {
            "mode 100755": write(GOOD_PATH, GOOD, 0o755),
            "a second research file": lambda d: (write(GOOD_PATH, GOOD)(d), write("research/attempt-log/a2.r1.json", GOOD.replace(b'"a1"', b'"a2"'))(d)),
            "a research file and a Lean file": lambda d: (write(GOOD_PATH, GOOD)(d), write("QPCP/Proofs/S031.lean", b"x\n")(d)),
            "a modified research file": write("research/attempt-log/old.r1.json", GOOD.replace(b'"a1"', b'"old"') + b"\n"),
            "a deleted research file": lambda d: (d / "research/attempt-log/old.r1.json").unlink(),
            "a modified map entry": write("research/map/old.md", b"new\n"),
            "a name of another form": write("research/attempt-log/A1.r1.json", GOOD),
            "a name with a space": write("research/attempt-log/a 1.r1.json", GOOD),
            "a name with a newline": write("research/attempt-log/a1.r1.json\nx", GOOD),
            "an unknown type directory": write("research/notes/a1.r1.json", GOOD),
            "a non-UTF-8 name": non_utf8,
            "a symlink": lambda d: (d / "research/attempt-log").joinpath("a1.r1.json").symlink_to("old.r1.json"),
        }
        for name, change in cases.items():
            try:
                m2 = R.pr(change)
            except (RuntimeError, OSError) as e:
                check(f"1. refused: {name}", False, f"fixture failed: {e}")
                continue
            got = classify(R, R.base, m2, 1)
            check(f"1. refused: {name}", got[0] == "REJECTED", got)

        def submodule(d):
            g(d, "update-index", "--add", "--cacheinfo", f"160000,{R.base},research/attempt-log/a1.r1.json")
        g(R.d, "checkout", "-q", "--detach", R.base)
        submodule(R.d)
        g(R.d, "commit", "-q", "-m", "gitlink")
        head = g(R.d, "rev-parse", "HEAD")
        g(R.d, "checkout", "-q", "--detach", R.base)
        m3 = merge_commit(R.d, R.base, head)
        check("1. refused: a submodule entry at a research path", classify(R, R.base, m3, 1)[0] == "REJECTED", classify(R, R.base, m3, 1))

        mc = R.pr(write("QPCP/Proofs/S031.lean", b"theorem x : True := trivial\n"))
        check("1. a change outside research/: the contribution route (today's gate decides)",
              classify(R, R.base, mc, 1) == ("contribution", None), classify(R, R.base, mc, 1))
        got = classify(R, R.base, R.base, 1)
        check("1. refused: a 'merge' whose first parent is not the captured base", got[0] == "REJECTED", got)

        # main advances after the pull request branched: the comparison is the merge commit
        # against its own first parent, so only the pull request's file is seen.
        g(R.d, "checkout", "-q", "--detach", R.base)
        (R.d / "OTHER").write_text("main moved\n")
        g(R.d, "add", "-A")
        g(R.d, "commit", "-q", "-m", "main advances")
        base2 = g(R.d, "rev-parse", "HEAD")
        m4 = R.pr(write(GOOD_PATH, GOOD), base=base2)
        check("1. main advanced: the merge into the new base still shows only the research file",
              classify(R, base2, m4, 1) == ("research", GOOD_PATH), classify(R, base2, m4, 1))
        check("1. main advanced: compared with a stale base, the run is refused, never mixed",
              classify(R, R.base, m4, 1)[0] == "REJECTED", classify(R, R.base, m4, 1))

        # 2. validation: the blob as data, bounded, through the form validator
        got = route.read_blob(m, GOOD_PATH, repo=R.d)
        check("2. the blob is read as the exact committed bytes", got == GOOD)
        r = form.validate(GOOD_PATH, got)
        check("2. and the form validator accepts it", r["id"] == "a1")
        mb = R.pr(write(GOOD_PATH, GOOD.replace(b'"stopped": "limit"', b'"stopped": "a story"')))
        try:
            form.validate(GOOD_PATH, route.read_blob(mb, GOOD_PATH, repo=R.d))
            check("2. a malformed record is refused by the form", False, "accepted")
        except form.FormError as e:
            check("2. a malformed record is refused by the form", "stopped" in str(e), e)
        mbig = R.pr(write(GOOD_PATH, b" " * (16 * 1024 + 1)))
        try:
            route.read_blob(mbig, GOOD_PATH, repo=R.d)
            check("2. an oversized blob is refused before it is read", False, "read")
        except route.RouteError as e:
            check("2. an oversized blob is refused before it is read", "bytes" in str(e), e)


# ------------------------------------------------------------------ 3. the workflow, statically

def jobs(text):
    """{job name: its text}, from the `jobs:` block of a workflow (two-space job keys)."""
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


LEAN = ("install_elan", "lake ", "install_sandbox", "sandbox_verify", "ci_contribution", "run_tests.sh", "upload-artifact")


def test_workflow():
    text = (ROOT / ".github/workflows/check.yml").read_text()
    J = jobs(text)
    # `group` runs on merge_group only (tests/test_merge_group.py).
    check("3. the jobs: group, route, research, pull-request, attack-tests, check",
          set(J) == {"group", "route", "research", "pull-request", "attack-tests", "check"}, sorted(J))
    r = J.get("research", "")
    check("3. the research job runs only on the research route", "if: needs.route.outputs.route == 'research'" in r)
    check("3. the research job checks out the base commit, never the pull request's",
          "ref: ${{ github.event_name == 'merge_group' && needs.route.outputs.queue_base_sha "
          "|| github.event.pull_request.base.sha }}" in r and "persist-credentials: false" in r
          and r.count("actions/checkout@") == 1, r[:400])
    check("3. the research job runs no Lean, cache, sandbox, build, gate or artifact step",
          not any(x in r for x in LEAN), [x for x in LEAN if x in r])
    ro = J.get("route", "")
    check("3. the route job checks out the base commit only, with no credentials",
          "ref: ${{ github.event_name == 'merge_group' && needs.group.outputs.base_sha "
          "|| github.event.pull_request.base.sha }}" in ro and "persist-credentials: false" in ro and not any(x in ro for x in LEAN))
    pr = J.get("pull-request", "")
    check("3. the full job never runs on the research route (nor on unknown identity)",
          "needs: route" in pr and "if: needs.route.outputs.route == 'contribution' || needs.route.outputs.route == 'maintainer'" in pr, pr[:300])
    for name, body in J.items():
        if any(x in body for x in LEAN):
            ok = name == "attack-tests" or "if: needs.route.outputs.route == 'contribution' || needs.route.outputs.route == 'maintainer'" in body
            check(f"3. the Lean steps in job `{name}` are skipped on the research route", ok)
    check("3. attack-tests still runs only on the maintainer's pull requests (the route job's maintainer output)",
          "needs: route" in J.get("attack-tests", "") and "if: needs.route.outputs.maintainer == 'true'" in J.get("attack-tests", ""))
    perms = [l for l in text.splitlines() if re.match(r"^\s*(permissions|contents|pull-requests|statuses|actions|checks|issues|id-token):", l)]
    # The one exception: the merge_group-only `group` job reads the queued pull request (read-only).
    check("3. no permission is added: the top-level `contents: read`, and read-only for the merge_group-only `group` job",
          perms == ["permissions:", "  contents: read", "    permissions:", "      contents: read", "      pull-requests: read"]
          and J["group"].count("permissions:") == 1 and "      pull-requests: read" in J["group"], perms)
    check("3. the required status is still the job named `check`", "\n  check:\n" in text and "needs: [route, research, pull-request, attack-tests]" in J.get("check", ""))


# ------------------------------------------------------------------ 4. the aggregate logic, executed

def aggregate_script():
    body = jobs((ROOT / ".github/workflows/check.yml").read_text())["check"]
    run = body.split("        run: |\n", 1)[1]
    return "\n".join(l[10:] if l.startswith("          ") else l for l in run.splitlines())


def test_aggregate():
    script = aggregate_script()
    results = ("success", "failure", "skipped", "cancelled")
    allowed = {("research", "false", "success", "success", "skipped", "skipped"),
               ("contribution", "false", "success", "skipped", "success", "skipped"),
               ("maintainer", "true", "success", "skipped", "success", "success")}
    wrong = []
    for rt, mp, route_res, research, prj, att in itertools.product(("research", "contribution", "maintainer", "", "other"),
                                                                    ("true", "false"), results, results, results, results):
        env = dict(os.environ, ROUTE=rt, MAINTAINER_PR=mp, ROUTE_RESULT=route_res, RESEARCH=research,
                   PULL_REQUEST=prj, ATTACK_TESTS=att)
        p = subprocess.run(["bash", "-c", "set -euo pipefail\n" + script], env=env, capture_output=True, text=True)
        want = (rt, mp, route_res, research, prj, att) in allowed
        if (p.returncode == 0) != want:
            wrong.append((rt, mp, route_res, research, prj, att, p.returncode))
    check(f"4. the aggregate passes exactly the 3 allowed combinations of 2,560", not wrong, wrong[:5])


def main():
    print("The research-only route of check (scripts/research_route.py, .github/workflows/check.yml)")
    try:
        test_classification()
        test_workflow()
        test_aggregate()
    except Exception as e:
        import traceback
        traceback.print_exc()
        check("the test ran to completion", False, repr(e))
    # The decoy self-check: this whole file again with GIT_DIR and friends aimed at a decoy.
    hermetic_git.self_check(Path(__file__).resolve(), check)
    print(f"{'FAILED' if fails else 'passed'}: {fails} failure(s)")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
