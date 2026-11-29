#!/usr/bin/env python3
"""Source-scanner cases that need no Lean: tests/scanner/*.lean.

    python3 -I tests/test_scanner.py

Each file starts with `-- expect: <text>`: ACCEPTED, or a part of the reason
the scanner must give. An optional second line `-- as: <kind> <id>` scans it
as that contribution (default: proof S030). Also checks that the scanner's
output is safe to print in a CI log.

Then, on a throwaway clone with this checkout's scripts (#114): a merged
lemma whose program has since closed still passes the record scan
(`scan-all`), with the proofs and refutations around it; admission still
refuses a new lemma for a closed program, also on a maintainer's pull
request (`scan-all <base>`, as check.yml runs it, #175); and a merged lemma
whose program is no longer in programs.json at all is refused.
"""

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
import hermetic_git  # noqa: E402

# Before any fixture: no inherited GIT_* variable, no system or global config, a private HOME,
# and every temporary folder under one private root with a Git ceiling (tests/hermetic_git.py).
hermetic_git.isolate()


def scan(kind, ident, path):
    r = subprocess.run([sys.executable, "-I", str(ROOT / "scripts" / "check.py"), "scan-file", kind, ident, str(path)],
                       capture_output=True, text=True)
    return r.returncode, r.stdout.strip()


def main():
    fails = 0
    for path in sorted((ROOT / "tests" / "scanner").glob("*.lean")):
        lines = path.read_text(encoding="utf-8").splitlines()
        expect = lines[0].removeprefix("-- expect: ")
        kind, ident = ("proof", "S030")
        if len(lines) > 1 and lines[1].startswith("-- as: "):
            kind, ident = lines[1].removeprefix("-- as: ").split()
        code, out = scan(kind, ident, path)
        if expect == "ACCEPTED":
            okay = code == 0 and out.startswith("ACCEPTED")
        else:
            okay = code == 1 and out.startswith("REJECTED") and expect in out
        fails += not okay
        print(f"  {'ok  ' if okay else 'FAIL'}  {path.name}: {out[:150]}")
    fails += record_scan_cases()
    print(f"failed {fails}")
    return 1 if fails else 0


GIT = ["git", "-c", "user.name=qpcp-test", "-c", "user.email=qpcp-test@example.invalid", "-c", "commit.gpgsign=false"]


def record_scan_cases():
    """#114, on a clone of this checkout with its scripts copied in."""
    fails = 0
    honest = (ROOT / "tests" / "honest" / "L900001.lean").read_text(encoding="utf-8")
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp) / "repo"
        subprocess.run(["git", "clone", "-q", str(ROOT), str(repo)], check=True, capture_output=True)
        for f in (ROOT / "scripts").glob("*.py"):
            shutil.copy2(f, repo / "scripts" / f.name)
        run = lambda *a, **k: subprocess.run([*GIT, "-C", str(repo), *a], check=True, capture_output=True, **k)

        def programs(edit):
            path = repo / "programs.json"
            data = json.loads(path.read_text())
            path.write_text(json.dumps(edit(data), indent=1) + "\n")

        def scan(*args):
            r = subprocess.run([sys.executable, "-I", str(repo / "scripts" / "check.py"), *args],
                               capture_output=True, text=True, cwd=repo)
            return r.returncode, r.stdout.strip()

        def report(desc, good, out):
            nonlocal fails
            fails += not good
            print(f"  {'ok  ' if good else 'FAIL'}  {desc}: {out[:160]}")

        # A lemma of `foundations` is merged while the program is open.
        lemma = honest.replace("L900001", "L7001")
        (repo / "QPCP" / "Lemmas" / "L7001.lean").write_text(lemma, encoding="utf-8")
        run("add", "-A")
        run("commit", "-qm", "merge L7001 (foundations)")
        code, out = scan("scan-all")
        report("record scan, program open: the merged lemma passes", code == 0 and "lemma" in out, out)

        # The program closes afterwards.
        programs(lambda d: [dict(p, open=False) if p["id"] == "foundations" else p for p in d])
        run("commit", "-qam", "close foundations")
        code, out = scan("scan-all")
        report("record scan, program since closed: the merged lemma and every proof and refutation still pass (#114)",
               code == 0 and out.startswith("ACCEPTED") and "lemma" in out and "proof" in out, out)

        # Admission still applies the open-program rule.
        new = Path(tmp) / "L7002.lean"
        new.write_text(honest.replace("L900001", "L7002"), encoding="utf-8")
        code, out = scan("scan-file", "lemma", "L7002", str(new))
        report("admission (scan-file), closed program: a new lemma is refused",
               code == 1 and "not an open program" in out, out)
        base = subprocess.run([*GIT, "-C", str(repo), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
        shutil.copy2(new, repo / "QPCP" / "Lemmas" / "L7002.lean")
        run("add", "-A")
        run("commit", "-qm", "propose L7002 (foundations, closed)")
        code, out = scan("scan", base)
        report("admission (scan, as CI runs it), closed program: a new lemma is refused",
               code == 1 and "not an open program" in out, out)
        # The maintainer's path (#175): check.yml runs `scan-all <base>` over the whole tree of a
        # maintainer's pull request. A lemma new on it (absent from the base) gets the admission
        # rules, so a program closed THEN a new lemma added is refused.
        code, out = scan("scan-all", base)
        report("maintainer path (scan-all <base>), program closed then a new lemma added: refused",
               code == 1 and "not an open program" in out, out)
        code, out = scan("scan-all")
        report("the same tree with no base (verify-main's merged record): the closed program is not re-checked",
               code == 0 and out.startswith("ACCEPTED"), out)
        head = subprocess.run([*GIT, "-C", str(repo), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
        code, out = scan("scan-all", head)
        report("maintainer path, a lemma the base already has: the closed program is not re-checked",
               code == 0 and out.startswith("ACCEPTED"), out)
        code, out = scan("scan-all", "0" * 40)
        report("maintainer path with a base that cannot be read: a fault, never a relaxed scan",
               code == 2 and "cannot read the base" in out, out)
        run("reset", "-q", "--hard", base)

        # Merged lemma, program closed afterwards, on the maintainer path: still accepted.
        code, out = scan("scan-all", base)
        report("maintainer path, lemma merged THEN its program closed (no new lemma): accepted",
               code == 0 and "lemma" in out, out)

        # A merged lemma whose program is gone from programs.json is still refused.
        programs(lambda d: [p for p in d if p["id"] != "foundations"])
        run("commit", "-qam", "remove foundations")
        code, out = scan("scan-all")
        report("record scan, program removed from programs.json: refused",
               code == 1 and "is not a program in programs.json" in out, out)
    # check.yml's maintainer branch passes its trusted base to scan-all.
    wf = (ROOT / ".github" / "workflows" / "check.yml").read_text()
    good = 'python3 scripts/check.py scan-all "$BASE_SHA"' in wf and "\n            python3 scripts/check.py scan-all\n" not in wf
    fails += not good
    print(f"  {'ok  ' if good else 'FAIL'}  check.yml runs scan-all with the pull request's base on maintainer pull requests")
    def check(desc, okay, detail=""):
        nonlocal fails
        fails += not okay
        print(f"  {'ok  ' if okay else 'FAIL'}  {desc}" + ("" if okay else f": {str(detail)[:600]}"))
    hermetic_git.self_check(Path(__file__).resolve(), check)
    return fails


if __name__ == "__main__":
    sys.exit(main())
