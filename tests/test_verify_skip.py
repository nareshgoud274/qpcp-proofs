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
  - a shallow history, an unknown commit: fail closed, no skip;
  - records (R188-1, R188-2): the site-data ref is pinned to one commit; every entry of records/
    must be a regular file named <sha>.json (a symbolic link, an executable, a folder: no skip);
    each record must have the published format and shape, ACCEPTED items only, run provenance,
    and the identity bindings to the tree at <sha> (toolchain, Mathlib, every contribution file
    with its blob). Every malformed shape (the minimal {"evidence": {"commit": V}}, null or list
    evidence, wrong types, invalid JSON, a repeated key, NaN, non-UTF-8, an unsupported format,
    a REJECTED item, a missing or extra or changed file, another toolchain) is a NoSkip, never
    another exception, and main() prints a structured no-skip for it;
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
sys.path.insert(0, str(ROOT / "tests"))
import hermetic_git  # noqa: E402  (the shared helper; #194)

BASE = hermetic_git.isolate("qpcp-verify-skip-")
os.environ["LC_ALL"] = "C"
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
        self.write("lean-toolchain", "leanprover/lean4:v4.36.0\n")
        self.write("lake-manifest.json", json.dumps({"packages": [{"name": "mathlib", "rev": "f" * 40}]}))
        self.write("QPCP/Proofs/S001.lean", "theorem x : True := trivial\n")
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
        test_records(R, V, c)


def record_for(R, sha, **change):
    """A record in the published shape for <sha>, from its own tree, then with `change` applied."""
    items = [{"kind": "proof", "id": "S001", "declaration": "QPCP.Proof.S001", "path": p, "blob": b, "verdict": "ACCEPTED",
              "statementDigest": "a" * 64, "dependsOn": ["QPCP.x"], "statementPath": "QPCP/Statements.lean",
              "statementLine": 3} for p, b in sorted(vs.vr.tree_contributions(R.d, sha).items())]
    doc = {"format": 1, "evidence": {"commit": sha, "toolchain": "leanprover/lean4:v4.36.0", "mathlib": "f" * 40,
                                     "items": items},
           "display": {"statementDefinitions": {}},
           "run": {"url": "https://github.com/o/r/actions/runs/1/attempts/1", "attempt": 1},
           "verifiedAt": "2026-11-29T00:00:00Z"}
    for k, v in change.items():
        doc = v(doc) if callable(v) else {**doc, k: v}
    return doc


def site_data(R, files, symlink=None, mode=None):
    """A fresh site-data commit holding exactly `files` (name -> bytes), returned by its sha."""
    g(R.d, "checkout", "-q", "--orphan", "sd-tmp")
    g(R.d, "rm", "-rqf", "--ignore-unmatch", ".")
    for p in R.d.iterdir():
        if p.name != ".git":
            subprocess.run(["rm", "-rf", str(p)], check=True)
    for name, data in files.items():
        f = R.d / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(data)
        if mode and name == mode[0]:
            os.chmod(f, mode[1])
    if symlink:
        (R.d / "records").mkdir(exist_ok=True)
        os.symlink(symlink[1], R.d / symlink[0])
    g(R.d, "add", "-A")
    g(R.d, "commit", "-q", "--allow-empty", "-m", "site-data")
    sha = g(R.d, "rev-parse", "HEAD")
    g(R.d, "checkout", "-q", "-f", "main")
    g(R.d, "branch", "-q", "-D", "sd-tmp")
    return sha


def as_json(doc):
    return json.dumps(doc).encode()


def test_records(R, V, c):
    good = {f"records/{V}.json": as_json(record_for(R, V))}
    sd = site_data(R, good)
    pinned, got = vs.verified_commits(R.d, sd)
    check("a record in the published shape, at a pinned site-data commit: V is verified, and the pin is returned",
          got == {V} and pinned == sd, (pinned, got))
    g(R.d, "branch", "-q", "-f", "site-data", sd)
    pinned, got = vs.verified_commits(R.d, "site-data")
    check("a ref is resolved once to its commit, and that commit is what is read", pinned == sd and got == {V}, pinned)
    no_display = record_for(R, V)
    del no_display["display"]
    check("the display metadata is optional (records before #155 have none)",
          vs.verified_commits(R.d, site_data(R, {f"records/{V}.json": as_json(no_display)}))[1] == {V})
    ev = lambda f: (lambda d: {**d, "evidence": f(dict(d["evidence"]))})
    item = lambda f: ev(lambda e: {**e, "items": [f(dict(e["items"][0]))] + e["items"][1:]})
    bad = {
        "the minimal object the old fixture used, {evidence: {commit: V}}": as_json({"evidence": {"commit": V}}),
        "evidence null": as_json(record_for(R, V, evidence=None)),
        "evidence a list": as_json(record_for(R, V, evidence=[])),
        "evidence naming another commit": as_json(record_for(R, V, e=ev(lambda e: {**e, "commit": c}))),
        "an item REJECTED": as_json(record_for(R, V, e=item(lambda i: {**i, "verdict": "REJECTED"}))),
        "an item with a number for its blob": as_json(record_for(R, V, e=item(lambda i: {**i, "blob": 7}))),
        "an item with an extra key": as_json(record_for(R, V, e=item(lambda i: {**i, "note": "x"}))),
        "items not a list": as_json(record_for(R, V, e=ev(lambda e: {**e, "items": {}}))),
        "no items, though the tree has a proof (incomplete)": as_json(record_for(R, V, e=ev(lambda e: {**e, "items": []}))),
        "an extra item, not in the tree": as_json(record_for(R, V, e=ev(lambda e: {**e, "items": e["items"] + [
            {**e["items"][0], "id": "S002", "declaration": "QPCP.Proof.S002", "path": "QPCP/Proofs/S002.lean"}]}))),
        "an item whose blob is not the file at V": as_json(record_for(R, V, e=item(lambda i: {**i, "blob": "0" * 40}))),
        "another toolchain": as_json(record_for(R, V, e=ev(lambda e: {**e, "toolchain": "leanprover/lean4:v4.0.0"}))),
        "another Mathlib revision": as_json(record_for(R, V, e=ev(lambda e: {**e, "mathlib": "e" * 40}))),
        "format 2": as_json(record_for(R, V, format=2)),
        "format as a string": as_json(record_for(R, V, format="1")),
        "format true": as_json(record_for(R, V, format=True)),
        "no run provenance": as_json({k: v for k, v in record_for(R, V).items() if k != "run"}),
        "run attempt 0": as_json(record_for(R, V, run={"url": "https://github.com/o/r/actions/runs/1/attempts/1", "attempt": 0})),
        "run url elsewhere": as_json(record_for(R, V, run={"url": "https://example.invalid/x", "attempt": 1})),
        "verifiedAt not a timestamp": as_json(record_for(R, V, verifiedAt=5)),
        "display a list": as_json(record_for(R, V, display=[])),
        "an unknown top-level key": as_json(record_for(R, V, extra=1)),
        "a top-level list": b"[]",
        "invalid JSON": b"{",
        "a repeated key": b'{"format": 1, "format": 1}',
        "NaN": as_json(record_for(R, V)).replace(b'"attempt": 1', b'"attempt": NaN'),
        "non-UTF-8 bytes": b'{"format": "\xff"}',
    }
    for what, data in bad.items():
        sd = site_data(R, {f"records/{V}.json": data})
        try:
            vs.verified_commits(R.d, sd)
            check(f"malformed record, {what}: no skip", False, "accepted")
        except vs.NoSkip:
            check(f"malformed record, {what}: no skip (a NoSkip, nothing else)", True)
        except Exception as e:  # R188-2: any other exception is itself a failure
            check(f"malformed record, {what}: no skip (a NoSkip, nothing else)", False, repr(e))
    layouts = {
        "a symbolic link at records/<V>.json whose text is the minimal JSON":
            dict(files={}, symlink=(f"records/{V}.json", json.dumps({"evidence": {"commit": V}}))),
        "an executable record": dict(files=good, mode=(f"records/{V}.json", 0o755)),
        "a folder inside records/": dict(files={**good, "records/sub/x.json": b"{}"}),
        "another name in records/": dict(files={**good, "records/latest.json": b"{}"}),
        "records/ a file, not a folder": dict(files={"records": b"{}"}),
        "no records/ at all": dict(files={"latest.json": b"{}"}),
    }
    for what, kw in layouts.items():
        sd = site_data(R, **kw)
        try:
            vs.verified_commits(R.d, sd)
            check(f"site-data layout, {what}: no skip", False, "accepted")
        except vs.NoSkip:
            check(f"site-data layout, {what}: no skip", True)
        except Exception as e:
            check(f"site-data layout, {what}: no skip", False, repr(e))
    for what, ref in (("an unknown ref", "no-such-ref"), ("an option-looking ref", "--all"), ("an empty ref", "")):
        try:
            vs.verified_commits(R.d, ref)
            check(f"{what}: no skip", False, "accepted")
        except vs.NoSkip:
            check(f"{what}: no skip", True)
    # main(): a structured no-skip for a malformed record, and for an unexpected exception.
    saved_root = vs.ROOT
    vs.ROOT = R.d
    import io
    import contextlib
    try:
        for what, ref in (("a malformed record", site_data(R, {f"records/{V}.json": b"[]"})),
                          ("a valid record", site_data(R, good))):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = vs.main(["verify_skip.py", "decide", c, ref])
            out = json.loads(buf.getvalue())
            want = (not out["skip"] and "fail closed" in out["reason"]) if what == "a malformed record" else \
                (out["skip"] and out["verified_upto"] == V and out["siteData"] == ref)
            check(f"main() with {what}: exit 0 and one structured decision", code == 0 and want, out)
        real = vs.verified_commits
        vs.verified_commits = lambda *a: (_ for _ in ()).throw(RuntimeError("boom"))
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = vs.main(["verify_skip.py", "decide", c, "site-data"])
        vs.verified_commits = real
        out = json.loads(buf.getvalue())
        check("main() with an unexpected exception: still a structured no-skip, with a bounded reason",
              code == 0 and out == {"skip": False, "commit": c, "reason": "fail closed: RuntimeError"}, out)
    finally:
        vs.ROOT = saved_root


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
    """Rerun this whole test with GIT_DIR and friends aimed at a decoy (tests/hermetic_git.py): the decoy's
    HEAD, refs, index, config, objects, status and files must be unchanged."""
    hermetic_git.self_check(Path(__file__).resolve(), check, timeout=900)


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
