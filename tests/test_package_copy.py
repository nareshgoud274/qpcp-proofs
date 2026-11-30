#!/usr/bin/env python3
"""The test suite's copy of Lean packages is a real copy with a Git ceiling (the 2026-12-01 incident).

  1. No test, script or workflow hard-links files: no `cp -l`/`cp -al`, `ln` without -s, os.link,
     link_to or hardlink_to (a static scan; this file and its own fixtures excepted).
  2. tests/check_package_copy.py accepts a real copy (each package its own Git toplevel, no shared
     inode) and refuses a hard-linked one, naming the shared file.
  3. The Git ceiling: in a copy whose package has a broken .git (its refs removed), a Git command in
     that package, WITHOUT the ceiling, falls through to the enclosing repository (the incident);
     WITH GIT_CEILING_DIRECTORIES at the packages folder it finds no repository, and the checker
     refuses the copy instead of reporting the outer repository as the package's.
  4. tests/run_tests.sh copies .lake/packages without hard links, exports the ceiling before
     building, and runs the checker on the copy.
"""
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

hermetic_git.isolate("qpcp-package-copy-")
CHECKER = ROOT / "tests" / "check_package_copy.py"
fails = 0


def check(desc, okay, detail=""):
    global fails
    fails += not okay
    print(f"  {'ok  ' if okay else 'FAIL'}  {desc}" + ("" if okay else f": {str(detail)[:800]}"))


def git(d, *a, env=None):
    return subprocess.run(["git", "-C", str(d), *a], capture_output=True, text=True,
                          env=dict(os.environ, **(env or {})))


# 1. the static scan
HARDLINK = re.compile(r"\bcp\s+-[A-Za-z]*l[A-Za-z]*\b|\bln\s+(?!-s)(?!-[A-Za-z]*s)|\bos\.link\(|\.link_to\(|\.hardlink_to\(")
SELF = {"tests/test_package_copy.py"}
files = subprocess.run(["git", "-C", str(ROOT), "ls-files", "tests", "scripts", ".github"], capture_output=True,
                       text=True, check=True).stdout.split()
hits = []
for rel in files:
    if rel in SELF or not rel.endswith((".sh", ".py", ".yml", ".yaml")):
        continue
    for n, line in enumerate((ROOT / rel).read_text(errors="replace").splitlines(), 1):
        code = line.split("#", 1)[0] if rel.endswith((".sh", ".py", ".yml", ".yaml")) else line
        if HARDLINK.search(code):
            hits.append(f"{rel}:{n}: {line.strip()[:120]}")
check("1. no test, script or workflow hard-links files", not hits, hits)
check("1. control: the scan finds `cp -al` and os.link when present",
      all(HARDLINK.search(s) for s in ('cp -al "$A" "$B"', "cp -Rl a b", "os.link(a, b)", "ln a b"))
      and not any(HARDLINK.search(s) for s in ("cp -R -p a b", "ln -s a b", "cp -c -R -p a b")))


def make_packages(where):
    """A real packages folder with two small Git repositories (stand-ins for mathlib and aesop)."""
    real = where / "real" / ".lake" / "packages"
    for name in ("mathlib", "aesop"):
        p = real / name
        (p / ".lake" / "build").mkdir(parents=True)
        (p / "Lib.lean").write_text(f"-- {name}\n")
        (p / ".lake" / "build" / "Lib.olean").write_bytes(os.urandom(64))
        for a in (["init", "-q"], ["add", "Lib.lean"], ["commit", "-qm", name]):
            r = git(p, *a)
            assert r.returncode == 0, r.stderr
    return real


def run_checker(real, copy):
    r = subprocess.run([sys.executable, "-I", str(CHECKER), str(real), str(copy)], capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


base = Path(tempfile.mkdtemp())
real = make_packages(base)

# 2. a real copy passes; a hard-linked one is refused
outer = base / "copy1"
outer.mkdir()
shutil.copytree(real, outer / ".lake" / "packages", symlinks=True)
rc, out = run_checker(real, outer / ".lake" / "packages")
check("2. a real copy passes: each package its own Git toplevel, no shared inode", rc == 0, out)
outer2 = base / "copy2"
(outer2 / ".lake").mkdir(parents=True)
r = subprocess.run(["cp", "-R", str(real), str(outer2 / ".lake" / "packages")], capture_output=True, text=True)
victim = outer2 / ".lake" / "packages" / "mathlib" / ".lake" / "build" / "Lib.olean"
victim.unlink()
os.link(real / "mathlib" / ".lake" / "build" / "Lib.olean", victim)  # the fixture's own hard link
rc, out = run_checker(real, outer2 / ".lake" / "packages")
check("2. a copy with one hard-linked file is refused, and the file is named",
      rc == 2 and "own inodes (hard links)" in out and "Lib.olean" in out, out)

# 3. a broken package .git, inside an enclosing repository
outer3 = base / "copy3"
outer3.mkdir()
shutil.copytree(real, outer3 / ".lake" / "packages", symlinks=True)
(outer3 / "top.txt").write_text("the enclosing repository\n")
for a in (["init", "-q"], ["add", "top.txt"], ["commit", "-qm", "outer"]):
    git(outer3, *a)
broken = outer3 / ".lake" / "packages" / "mathlib"
shutil.rmtree(broken / ".git" / "refs")          # the incident: the package's .git lost its refs
no_ceiling = git(broken, "rev-parse", "--show-toplevel")
check("3. without the ceiling, Git in the broken package falls through to the enclosing repository (the incident)",
      no_ceiling.returncode == 0 and Path(no_ceiling.stdout.strip()).resolve() == outer3.resolve(),
      (no_ceiling.returncode, no_ceiling.stdout, no_ceiling.stderr))
with_ceiling = git(broken, "rev-parse", "--show-toplevel",
                   env={"GIT_CEILING_DIRECTORIES": str((outer3 / ".lake" / "packages").resolve())})
check("3. with GIT_CEILING_DIRECTORIES at the packages folder, it finds no repository",
      with_ceiling.returncode != 0 and "not a git repository" in with_ceiling.stderr.lower(),
      (with_ceiling.returncode, with_ceiling.stdout, with_ceiling.stderr))
before = git(outer3, "config", "--list", "--local").stdout
w = git(broken, "remote", "add", "origin", "https://example.invalid/mathlib4",
        env={"GIT_CEILING_DIRECTORIES": str((outer3 / ".lake" / "packages").resolve())})
check("3. ... so a write there (a remote added) fails and the enclosing repository's config is unchanged",
      w.returncode != 0 and git(outer3, "config", "--list", "--local").stdout == before, (w.returncode, w.stderr))
rc, out = run_checker(real, outer3 / ".lake" / "packages")
check("3. the checker refuses the copy with the broken package, naming it", rc == 2 and "mathlib" in out, out)

# 4. run_tests.sh uses it
src = (ROOT / "tests" / "run_tests.sh").read_text()
code = "\n".join(l.split("#", 1)[0] for l in src.splitlines())
check("4. run_tests.sh copies .lake/packages without hard links",
      "cp -R -p --reflink=auto" in code and "cp -c -R -p" in code and not HARDLINK.search(code))
i_ceil, i_check, i_build = (code.find('export GIT_CEILING_DIRECTORIES="$COPY/.lake/packages"'),
                            code.find("tests/check_package_copy.py"), code.find("lake build QPCP.Statements"))
check("4. it exports the Git ceiling and runs the checker before the copy's first build",
      -1 < i_ceil < i_check < i_build, (i_ceil, i_check, i_build))

hermetic_git.self_check(Path(__file__).resolve(), check)
print(f"{'FAILED' if fails else 'passed'}: {fails} failure(s)")
sys.exit(1 if fails else 0)
