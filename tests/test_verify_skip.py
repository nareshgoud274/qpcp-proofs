#!/usr/bin/env python3
"""The verification-skip contract (lanes protocol note 2, section 7; #176), not turned on.

    python3 -I tests/test_verify_skip.py

On real Git fixture repositories:
  - research-only changes since the last verified commit: skip, showing V and the paths;
  - a core change C1 then research C2: no skip at C2;
  - a core change, its revert, then research: no skip (the endpoint diff is empty);
  - a merge into main bringing a core change from a side branch: no skip;
  - a verified commit only on a merged side branch is never a baseline;
  - an older success recorded late never moves V backward; the nearest verified commit is V;
  - no verified commit, or one beyond the chain bound: no skip;
  - a cancelled run (no record) followed by research: the history predicate decides (no skip);
  - mode 100755, a symlink, a submodule, a non-UTF-8 name, a rename across the boundary, a
    change to research itself: not research-only;
  - a shallow history, an unknown commit, a malformed record, a record naming another commit:
    fail closed, no skip;
  - the commit itself verified: nothing to skip.
Statically: the script writes nothing and runs only read-only git commands; no workflow calls it
yet; verify-main's publish job is still the only writer of records; no Lean module, Lake file or
checker script names research/ (a trusted-input invariant, reviewed with checker changes).
"""

import importlib.util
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


spec = importlib.util.spec_from_file_location("verify_skip", ROOT / "scripts" / "verify_skip.py")
vs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vs)

# Hermetic git. Every fixture lives under one private base folder, and git runs with no inherited GIT_*
# variable (GIT_DIR, GIT_WORK_TREE, GIT_INDEX_FILE, GIT_OBJECT_DIRECTORY, ...), no system or global
# config, a private HOME, and GIT_CEILING_DIRECTORIES at the base, so that nothing in the real checkout
# or the caller's environment can reach a fixture repository. The script's own git calls run in this
# process, so the same scrubbed environment is installed here, process-wide, before any test runs.
BASE = Path(tempfile.mkdtemp(prefix="qpcp-verify-skip-"))
(BASE / "home").mkdir()
for _k in [k for k in os.environ if k.startswith("GIT_")]:
    del os.environ[_k]
os.environ.update(HOME=str(BASE / "home"), GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
                  GIT_CEILING_DIRECTORIES=str(BASE), LC_ALL="C")
ENV = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid", GIT_COMMITTER_NAME="t",
           GIT_COMMITTER_EMAIL="t@example.invalid")


def tmpdir():
    return tempfile.TemporaryDirectory(dir=BASE)


def g(d, *args, data=None):
    p = subprocess.run(["git", "-C", str(d), "-c", "commit.gpgsign=false", *args], input=data, capture_output=True, env=ENV)
    if p.returncode:
        raise RuntimeError(p.stderr.decode("utf-8", "replace")[:300])
    return p.stdout.decode("utf-8", "replace").strip()


class Repo:
    def __init__(self, tmp):
        self.d = Path(tmp)
        g(self.d, "init", "-q", "-b", "main")
        self.write("QPCP/Core.lean", "def x := 1\n")
        self.write("research/map/a.md", "a\n")
        self.root = self.commit("root")

    def write(self, path, text, mode=None):
        p = self.d / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
        if mode:
            os.chmod(p, mode)

    def commit(self, msg):
        g(self.d, "add", "-A")
        g(self.d, "commit", "-q", "--allow-empty", "-m", msg)
        return g(self.d, "rev-parse", "HEAD")


def run(R, c, verified):
    return vs.decide(R.d, c, set(verified))


def fresh(tmp):
    R = Repo(tmp)
    R.write("QPCP/Core.lean", "def x := 2\n")
    V = R.commit("V: verified")
    return R, V


def test():
    with tmpdir() as t:
        R, V = fresh(t)
        R.write("research/attempt-log/a1.r1.json", "{}\n")
        c1 = R.commit("research 1")
        R.write("research/map/a.md", "b\n")
        c2 = R.commit("research 2")
        d = run(R, c2, {V})
        check("research-only since V: skip, with V and the paths", d["skip"] and d["verified_upto"] == V
              and d["paths"] == ["research/attempt-log/a1.r1.json", "research/map/a.md"], d)
        check("the display says when Lean verification last completed", "last completed at " + V[:7] in d.get("display", ""), d)
        check("the commit itself verified: nothing to skip", not run(R, c2, {V, c2})["skip"])
        check("no verified commit: no skip", not run(R, c2, set())["skip"])

    with tmpdir() as t:
        R, V = fresh(t)
        R.write("QPCP/Core.lean", "def x := 3\n")
        R.commit("C1: core change")
        R.write("research/map/a.md", "c\n")
        c2 = R.commit("C2: research")
        check("a core change C1, then research C2: no skip at C2", not run(R, c2, {V})["skip"], run(R, c2, {V}))
        check("... a cancelled run at C1 (no record) followed by research: no skip", not run(R, c2, {V})["skip"])

    with tmpdir() as t:
        R, V = fresh(t)
        R.write("QPCP/Core.lean", "def x := 99\n")
        R.commit("core change")
        R.write("QPCP/Core.lean", "def x := 2\n")
        R.commit("revert")
        R.write("research/map/a.md", "d\n")
        c = R.commit("research")
        endpoint = g(R.d, "diff", "--name-only", V, c)
        check("a core change, its revert, then research: no skip (the endpoint diff alone shows only research)",
              not run(R, c, {V})["skip"] and endpoint == "research/map/a.md", (run(R, c, {V}), endpoint))

    with tmpdir() as t:
        R, V = fresh(t)
        g(R.d, "checkout", "-q", "-b", "side")
        R.write("QPCP/Core.lean", "def x := 5\n")
        side = R.commit("side: core change")
        g(R.d, "checkout", "-q", "main")
        R.write("research/map/a.md", "e\n")
        R.commit("main: research")
        g(R.d, "merge", "-q", "--no-ff", "--no-edit", "side")
        m = g(R.d, "rev-parse", "HEAD")
        check("a merge bringing a core change from a side branch: no skip", not run(R, m, {V})["skip"], run(R, m, {V}))
        check("a verified commit only on a merged side branch is never a baseline",
              run(R, m, {side})["skip"] is False and "no verified commit" in run(R, m, {side})["reason"], run(R, m, {side}))

    with tmpdir() as t:
        R, V_old = fresh(t)
        R.write("research/map/a.md", "f\n")
        V_new = R.commit("V_new: research, verified later")
        R.write("research/map/a.md", "g\n")
        c = R.commit("research")
        d1 = run(R, c, {V_new})
        d2 = run(R, c, {V_new, V_old})
        check("an older success recorded late does not move V backward", d1["verified_upto"] == d2["verified_upto"] == V_new, (d1, d2))

    with tmpdir() as t:
        R, V = fresh(t)
        cases = {}
        R.write("research/x.sh", "#!/bin/sh\n", 0o755)
        cases["mode 100755 under research/"] = R.commit("exec")
        g(R.d, "reset", "-q", "--hard", V)
        (R.d / "research" / "link").symlink_to("../QPCP/Core.lean")
        cases["a symlink under research/"] = R.commit("symlink")
        g(R.d, "reset", "-q", "--hard", V)
        g(R.d, "update-index", "--add", "--cacheinfo", f"160000,{V},research/sub")
        g(R.d, "commit", "-q", "-m", "submodule")
        cases["a submodule under research/"] = g(R.d, "rev-parse", "HEAD")
        g(R.d, "reset", "-q", "--hard", V)
        g(R.d, "mv", "QPCP/Core.lean", "research/Core.lean")
        cases["a rename from QPCP/ into research/"] = R.commit("rename")
        g(R.d, "reset", "-q", "--hard", V)
        blob = g(R.d, "hash-object", "-w", "--stdin", data=b"x\n")
        p = subprocess.run([b"git", b"-C", os.fsencode(str(R.d)), b"update-index", b"--add", b"--cacheinfo",
                            b"100644," + blob.encode() + b",research/\xff.json"], capture_output=True, env=ENV)
        g(R.d, "commit", "-q", "-m", "non-utf8")
        cases["a non-UTF-8 name under research/"] = g(R.d, "rev-parse", "HEAD")
        g(R.d, "reset", "-q", "--hard", V)
        (R.d / "research").rename(R.d / "research-moved")
        R.write("research", "a file named research\n")
        cases["a file named research itself"] = R.commit("research file")
        for name, c in cases.items():
            check(f"not research-only: {name}", not run(R, c, {V})["skip"], run(R, c, {V}))

    with tmpdir() as t:
        R, V = fresh(t)
        for i in range(vs.MAX_CHAIN + 2):
            R.write("research/map/a.md", f"{i}\n")
            g(R.d, "add", "-A")
            g(R.d, "commit", "-q", "-m", f"r{i}")
        c = g(R.d, "rev-parse", "HEAD")
        check(f"a baseline beyond the chain bound ({vs.MAX_CHAIN}): no skip", not run(R, c, {V})["skip"], run(R, c, {V}))

    with tmpdir() as t:
        R, V = fresh(t)
        R.write("research/map/a.md", "h\n")
        c = R.commit("research")
        check("an unknown commit: fail closed", not vs.decide(R.d, "0" * 40, {V})["skip"])
        check("a short commit id: fail closed", not vs.decide(R.d, c[:12], {V})["skip"])
        shallow = Path(t) / "shallow"
        subprocess.run(["git", "clone", "-q", "--depth", "1", f"file://{R.d}", str(shallow)], capture_output=True, env=ENV)
        check("a shallow history: fail closed", not vs.decide(shallow, c, {V})["skip"] and "shallow" in vs.decide(shallow, c, {V})["reason"])
        # records on a site-data branch
        g(R.d, "checkout", "-q", "--orphan", "site-data")
        g(R.d, "rm", "-rqf", ".")
        (R.d / "records").mkdir()
        (R.d / "records" / f"{V}.json").write_text(json.dumps({"evidence": {"commit": V}}))
        R.commit("records")
        g(R.d, "checkout", "-q", "main")
        check("the verified set is read from records/<sha>.json", vs.verified_commits(R.d, "site-data") == {V})
        g(R.d, "checkout", "-q", "site-data")
        (R.d / "records" / f"{c}.json").write_text(json.dumps({"evidence": {"commit": V}}))
        R.commit("a record naming another commit")
        g(R.d, "checkout", "-q", "main")
        try:
            vs.verified_commits(R.d, "site-data")
            check("a record whose evidence names another commit: fail closed", False, "accepted")
        except vs.NoSkip:
            check("a record whose evidence names another commit: fail closed", True)


def test_static():
    src = (ROOT / "scripts" / "verify_skip.py").read_text()
    cmds = set(re.findall(r'git\(\w+, "([a-z-]+)"', src))
    check("it runs only read-only git commands", cmds <= {"ls-tree", "show", "rev-parse", "cat-file", "rev-list", "diff-tree"}, cmds)
    check("it writes no file and pushes nothing", not re.search(r"open\([^)]*['\"][wa]|write_text|write_bytes|\bpush\b|update-ref|commit-tree", src))
    wf = "\n".join(p.read_text() for p in (ROOT / ".github" / "workflows").glob("*.yml"))
    calls = re.findall(r"scripts/verify_skip\.py|verify_skip\.py decide", wf)
    check("no workflow calls it yet (not turned on); only its test runs, in attack-tests",
          not calls and "tests/test_verify_skip.py" in wf, calls)
    vm = (ROOT / ".github" / "workflows" / "verify-main.yml").read_text()
    check("verify-main still builds every commit (no skip step)", "skip" not in vm.lower().replace("skipped", ""))
    inputs = [ROOT / "lakefile.toml", ROOT / "lake-manifest.json", ROOT / "lean-toolchain"] + sorted((ROOT / "QPCP").rglob("*.lean")) \
        + [ROOT / "scripts" / n for n in ("check.py", "sandbox_verify.py", "verification_record.py", "verify_export.py",
                                          "ci_contribution.sh", "install_elan.sh", "install_sandbox.sh")]
    missing = [str(p.relative_to(ROOT)) for p in inputs if not p.exists()]
    check("every listed checker input exists (none silently skipped)", not missing, missing)
    named = [str(p.relative_to(ROOT)) for p in inputs if p.exists() and re.search(r"\bresearch/", p.read_text(errors="replace"))]
    check("no Lean module, Lake file or checker script names research/ (a reviewed trusted-input invariant)", not named, named)


def test_hermetic():
    """Rerun this whole test with a hostile git environment pointing at a decoy repository."""
    if os.environ.get("QPCP_VERIFY_SKIP_HOSTILE_CHILD"):
        return
    decoy = BASE / "decoy"
    decoy.mkdir()
    g(decoy, "init", "-q", "-b", "main")
    (decoy / "f").write_text("decoy\n")
    g(decoy, "add", "f")
    g(decoy, "commit", "-q", "-m", "decoy")
    before = (g(decoy, "rev-parse", "HEAD"), g(decoy, "status", "--porcelain"), (decoy / ".git" / "HEAD").read_text())
    hostile = dict(os.environ, QPCP_VERIFY_SKIP_HOSTILE_CHILD="1", GIT_DIR=str(decoy / ".git"), GIT_WORK_TREE=str(decoy),
                   GIT_INDEX_FILE=str(decoy / ".git" / "index"), GIT_CEILING_DIRECTORIES="/")
    r = subprocess.run([sys.executable, "-I", str(Path(__file__).resolve())], env=hostile, capture_output=True, text=True,
                       timeout=900)
    after = (g(decoy, "rev-parse", "HEAD"), g(decoy, "status", "--porcelain"), (decoy / ".git" / "HEAD").read_text())
    check("hermetic: the whole test passes under a hostile GIT_DIR, GIT_WORK_TREE and GIT_INDEX_FILE, and the decoy "
          "repository they point at is unchanged", r.returncode == 0 and "passed: 0 failure(s)" in r.stdout and before == after,
          (r.returncode, r.stdout[-300:], r.stderr[-300:], before == after))


def main():
    print("The verification-skip contract (scripts/verify_skip.py), not turned on")
    try:
        test()
        test_static()
        test_hermetic()
    except Exception as e:
        import traceback
        traceback.print_exc()
        check("the test ran to completion", False, repr(e))
    print(f"{'FAILED' if fails else 'passed'}: {fails} failure(s)")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
