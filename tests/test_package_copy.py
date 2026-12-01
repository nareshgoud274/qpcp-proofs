#!/usr/bin/env python3
"""The test suite's copy of Lean packages is an independent copy with a Git ceiling (the 2026-12-01
incident; REVIEW221 C1 and C2).

  1. A bounded lint: no matched hard-link patterns (`cp -l`/`cp -al`, `ln` without -s, os.link,
     link_to, hardlink_to) in tracked tests, scripts or workflows. It is a pattern scan, not a proof:
     the runtime preflight and the dynamic tests below carry the isolation argument.
  2. The preflight (tests/check_package_copy.py), on private fixtures:
     a. a real independent copy passes (positive control), including a link inside its package;
     b. REVIEW221 C2 reproduction 1: a package whose .git is a symbolic link to an external Git
        directory is refused; the original's Git config is unchanged;
     c. REVIEW221 C2 reproduction 2: a packages folder with a normal package and a mathlib that is
        a symbolic link to an external package is refused; the external package's files are unchanged;
     d. also refused: a `gitdir:` file, object alternates, a link escaping its package, a missing or
        extra package, and a hard-linked file (named).
  3. The Git ceiling, in a fixture: without it, Git in a package whose .git lost its refs falls
     through to the enclosing repository (the incident); with it, nothing is found and a config
     write fails.
  4. REVIEW221 C1, the real re-entry: tests/run_tests.sh is run for real (its outer copy, its
     preflight, a `lake` stand-in for the build, its re-entry through bash with every GIT_* variable
     scrubbed, the inner preflight, then one package-using command, `lake env`, in --isolation-probe
     mode). Inside that command: the ceiling is the copy's packages folder; Git in an ordinary
     package names that package; after the copy's mathlib is damaged (its refs removed), lookup and
     a config write there both fail, and the copy's own repository config and the original fixture
     package's config are unchanged. The build call in the first process sees the ceiling too.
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

hermetic_git.isolate("qpcp-package-copy-")
CHECKER = ROOT / "tests" / "check_package_copy.py"
fails = 0


def check(desc, okay, detail=""):
    global fails
    fails += not okay
    print(f"  {'ok  ' if okay else 'FAIL'}  {desc}" + ("" if okay else f": {str(detail)[:900]}"))


def git(d, *a, env=None):
    return subprocess.run(["git", "-C", str(d), *a], capture_output=True, text=True,
                          env=dict(os.environ, **(env or {})))


# 1. the bounded lint
HARDLINK = re.compile(r"\bcp\s+-[A-Za-z]*l[A-Za-z]*\b|\bln\s+(?!-s)(?!-[A-Za-z]*s)|\bos\.link\(|\.link_to\(|\.hardlink_to\(")
SELF = {"tests/test_package_copy.py"}
files = subprocess.run(["git", "-C", str(ROOT), "ls-files", "tests", "scripts", ".github"], capture_output=True,
                       text=True, check=True).stdout.split()
hits = []
for rel in files:
    if rel in SELF or not rel.endswith((".sh", ".py", ".yml", ".yaml")):
        continue
    for n, line in enumerate((ROOT / rel).read_text(errors="replace").splitlines(), 1):
        if HARDLINK.search(line.split("#", 1)[0]):
            hits.append(f"{rel}:{n}: {line.strip()[:120]}")
check("1. no matched hard-link patterns in tracked tests, scripts or workflows", not hits, hits)
check("1. control: the patterns match `cp -al`, `cp -Rl`, os.link and `ln a b`, not `cp -R -p`, `ln -s` or `cp -c`",
      all(HARDLINK.search(s) for s in ('cp -al "$A" "$B"', "cp -Rl a b", "os.link(a, b)", "ln a b"))
      and not any(HARDLINK.search(s) for s in ("cp -R -p a b", "ln -s a b", "cp -c -R -p a b")))


def make_repo(p, files):
    p.mkdir(parents=True, exist_ok=True)
    for rel, text in files.items():
        (p / rel).parent.mkdir(parents=True, exist_ok=True)
        (p / rel).write_text(text)
    for a in (["init", "-q"], ["add", "-A"], ["commit", "-qm", p.name]):
        r = git(p, *a)
        assert r.returncode == 0, r.stderr


def make_packages(where, names=("aesop", "mathlib")):
    """A real packages folder of small Git repositories, and a manifest naming them."""
    real = where / ".lake" / "packages"
    for name in names:
        make_repo(real / name, {"Lib.lean": f"-- {name}\n", "README.md": "readme\n"})
        (real / name / ".lake" / "build").mkdir(parents=True)
        (real / name / ".lake" / "build" / "Lib.olean").write_bytes(os.urandom(64))
    manifest = where / "lake-manifest.json"
    manifest.write_text(json.dumps({"version": "1.1.0", "packagesDir": ".lake/packages",
                                    "packages": [{"name": n} for n in names]}))
    return real, manifest


def run_checker(manifest, copy, real=None):
    r = subprocess.run([sys.executable, "-I", str(CHECKER), str(manifest), str(copy), *([str(real)] if real else [])],
                       capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def tree_bytes(d):
    return {str(p.relative_to(d)): p.read_bytes() for p in sorted(Path(d).rglob("*")) if p.is_file() and not p.is_symlink()}


base = Path(tempfile.mkdtemp())
real, manifest = make_packages(base / "src")
# an internal link, as batteries/docs/README.md -> ../README.md in the real pinned packages
(real / "aesop" / "docs").mkdir()
os.symlink("../README.md", real / "aesop" / "docs" / "README.md")


def fresh_copy(name):
    c = base / name / ".lake" / "packages"
    c.parent.mkdir(parents=True)
    shutil.copytree(real, c, symlinks=True)
    return c


# 2a. positive control
c = fresh_copy("ok")
rc, out = run_checker(manifest, c, real)
check("2a. a real independent copy passes (with a link inside its own package)", rc == 0, out)

# 2b. C2 reproduction 1: .git is a symbolic link to an external Git directory
ext_git = base / "external-git"
shutil.copytree(real / "mathlib" / ".git", ext_git)
src_b = base / "src-b" / ".lake" / "packages"
shutil.copytree(real, src_b, symlinks=True)
shutil.rmtree(src_b / "mathlib" / ".git")
os.symlink(ext_git, src_b / "mathlib" / ".git")
cb = base / "b" / ".lake" / "packages"
cb.parent.mkdir(parents=True)
subprocess.run(["cp", "-R", "-p", str(src_b), str(cb)], check=True)
before_cfg = (ext_git / "config").read_bytes()
rc, out = run_checker(manifest, cb, src_b)
check("2b. C2 reproduction 1: a package whose .git is a symbolic link to an external Git directory is refused",
      rc == 2 and "mathlib: .git is a symbolic link" in out, out)
check("2b. ... before anything wrote through it: the external Git directory's config is unchanged",
      (ext_git / "config").read_bytes() == before_cfg)

# 2c. C2 reproduction 2: mathlib is a symbolic link to an external package
ext_pkg = base / "external-mathlib"
shutil.copytree(real / "mathlib", ext_pkg, symlinks=True)
src_c = base / "src-c" / ".lake" / "packages"
src_c.mkdir(parents=True)
shutil.copytree(real / "aesop", src_c / "aesop", symlinks=True)
os.symlink(ext_pkg, src_c / "mathlib")
cc = base / "c" / ".lake" / "packages"
cc.parent.mkdir(parents=True)
subprocess.run(["cp", "-R", "-p", str(src_c), str(cc)], check=True)
before_ext = tree_bytes(ext_pkg)
rc, out = run_checker(manifest, cc, src_c)
check("2c. C2 reproduction 2: a packages folder whose mathlib is a symbolic link to an external package is refused",
      rc == 2 and "mathlib: the package is a symbolic link" in out, out)
check("2c. ... and the external package's files are unchanged", tree_bytes(ext_pkg) == before_ext)

# 2d. the other refusals
c = fresh_copy("gitfile")
shutil.move(str(c / "aesop" / ".git"), str(base / "moved-aesop-git"))
(c / "aesop" / ".git").write_text(f"gitdir: {base / 'moved-aesop-git'}\n")
rc, out = run_checker(manifest, c)
check("2d. a `gitdir:` file instead of a .git directory is refused", rc == 2 and "aesop: .git is not a directory" in out, out)
c = fresh_copy("alternates")
(c / "aesop" / ".git" / "objects" / "info").mkdir(parents=True, exist_ok=True)
(c / "aesop" / ".git" / "objects" / "info" / "alternates").write_text(str(real / "aesop" / ".git" / "objects") + "\n")
rc, out = run_checker(manifest, c)
check("2d. object alternates (shared Git objects) are refused", rc == 2 and "alternates" in out, out)
c = fresh_copy("escape")
os.symlink(real / "aesop" / "Lib.lean", c / "aesop" / "Escape.lean")
rc, out = run_checker(manifest, c)
check("2d. a link escaping its package is refused", rc == 2 and "escapes its package" in out and "Escape.lean" in out, out)
c = fresh_copy("missing")
shutil.rmtree(c / "aesop")
rc, out = run_checker(manifest, c)
check("2d. a missing package is refused", rc == 2 and "not exactly the manifest's" in out, out)
c = fresh_copy("extra")
make_repo(c / "stray", {"x": "x\n"})
rc, out = run_checker(manifest, c)
check("2d. an extra package the manifest does not name is refused", rc == 2 and "not exactly the manifest's" in out, out)
c = fresh_copy("hardlink")
victim = c / "mathlib" / ".lake" / "build" / "Lib.olean"
victim.unlink()
os.link(real / "mathlib" / ".lake" / "build" / "Lib.olean", victim)  # this fixture's own hard link
rc, out = run_checker(manifest, c, real)
check("2d. a hard-linked file is refused, and named", rc == 2 and "own inodes (hard links)" in out and "Lib.olean" in out, out)

# 3. the ceiling, in a fixture
outer = base / "outer"
make_repo(outer, {"top.txt": "the enclosing repository\n"})
shutil.copytree(real, outer / ".lake" / "packages", symlinks=True)
broken = outer / ".lake" / "packages" / "mathlib"
shutil.rmtree(broken / ".git" / "refs")
r = git(broken, "rev-parse", "--show-toplevel")
check("3. without the ceiling, Git in a broken package falls through to the enclosing repository (the incident)",
      r.returncode == 0 and Path(r.stdout.strip()).resolve() == outer.resolve(), (r.returncode, r.stdout, r.stderr))
ceil = {"GIT_CEILING_DIRECTORIES": str((outer / ".lake" / "packages").resolve())}
r = git(broken, "rev-parse", "--show-toplevel", env=ceil)
before = git(outer, "config", "--list", "--local").stdout
w = git(broken, "config", "review.marker", "x", env=ceil)
check("3. with the ceiling, nothing is found, a config write fails, and the enclosing config is unchanged",
      r.returncode != 0 and w.returncode != 0 and git(outer, "config", "--list", "--local").stdout == before,
      (r.returncode, w.returncode))

# 4. C1: the real re-entry of tests/run_tests.sh
fx = base / "suite-fixture"
tracked = subprocess.run(["git", "-C", str(ROOT), "ls-files"], capture_output=True, text=True, check=True).stdout.split("\n")
for rel in filter(None, tracked):
    src = ROOT / rel
    if src.is_file() and not src.is_symlink():
        (fx / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, fx / rel)
for a in (["init", "-q"], ["add", "-A"], ["commit", "-qm", "suite fixture"]):
    assert git(fx, *a).returncode == 0
fx_real, fx_manifest = make_packages(fx)                # replaces lake-manifest.json with two packages
assert git(fx, "add", "lake-manifest.json").returncode == 0 and git(fx, "commit", "-qm", "manifest").returncode == 0
orig_cfg = (fx_real / "mathlib" / ".git" / "config").read_bytes()
bindir, log = base / "bin", base / "lake.log"
bindir.mkdir()
(bindir / "lake").write_text(r'''#!/usr/bin/env bash
# A lake stand-in for tests/test_package_copy.py: it records what a package-using command sees.
log="$QPCP_TEST_LAKE_LOG"
pk="$PWD/.lake/packages"
top() { git -C "$1" rev-parse --show-toplevel 2>/dev/null || echo "none"; }
{
  echo "call: $*"
  echo "ceiling: ${GIT_CEILING_DIRECTORIES:-<unset>}"
  echo "aesop toplevel: $(top "$pk/aesop")"
  if [ "$1" = env ]; then
    cfg_before=$(git -C "$PWD" config --list --local | shasum | cut -c1-16)
    rm -rf "$pk/mathlib/.git/refs"            # the incident: the package's .git loses its refs
    git -C "$pk/mathlib" rev-parse --show-toplevel >/dev/null 2>&1; echo "damaged mathlib lookup rc: $?"
    git -C "$pk/mathlib" config review.marker x >/dev/null 2>&1; echo "damaged mathlib config write rc: $?"
    echo "copy repo config unchanged: $([ "$cfg_before" = "$(git -C "$PWD" config --list --local | shasum | cut -c1-16)" ] && echo yes || echo no)"
    echo "copy repo has review.marker: $(git -C "$PWD" config --local --get review.marker >/dev/null 2>&1 && echo yes || echo no)"
  fi
} >> "$log"
exit 0
''')
(bindir / "lake").chmod(0o755)
env = {k: v for k, v in os.environ.items()}
env.update(PATH=f"{bindir}:{env['PATH']}", QPCP_TEST_LAKE_LOG=str(log), CI="1", RUNNER_TEMP=str(base / "runner-temp"),
           GIT_DIR=str(outer / ".git"))                  # a hostile inherited selector: the suite must scrub it
(base / "runner-temp").mkdir()
r = subprocess.run(["bash", str(fx / "tests" / "run_tests.sh"), "--isolation-probe"], cwd=fx, capture_output=True,
                   text=True, env=env, timeout=600)
L = log.read_text() if log.exists() else ""
calls = L.split("call: ")[1:]
build = next((c for c in calls if c.startswith("build")), "")
probe = next((c for c in calls if c.startswith("env")), "")
check("4. the real re-entry ran: outer copy, preflight, build, re-entry, inner preflight, one `lake env`, exit 0",
      r.returncode == 0 and "isolation probe: done" in r.stdout and build and probe
      and r.stdout.count("package copy: the manifest's 2 packages") == 2, (r.returncode, r.stdout[-1500:], r.stderr[-800:], L))
m_b = re.search(r"ceiling: (.*)", build)
m_p = re.search(r"ceiling: (.*)", probe)
check("4. the first process's build sees the ceiling at the copy's packages folder",
      bool(m_b) and m_b.group(1).endswith("/repo/.lake/packages"), build)
check("4. after the re-entry (every GIT_* scrubbed), the package-using command sees the ceiling again (C1)",
      bool(m_p) and m_p.group(1).endswith("/repo/.lake/packages"), probe)
check("4. an ordinary package: Git names that package as its toplevel",
      re.search(r"aesop toplevel: (.*)", probe) is not None
      and re.search(r"aesop toplevel: (.*)", probe).group(1).endswith("/repo/.lake/packages/aesop"), probe)
check("4. a damaged package: lookup fails and a config write fails; the copy's own config is unchanged",
      "damaged mathlib lookup rc: 128" in probe and re.search(r"damaged mathlib config write rc: [1-9]", probe)
      and "copy repo config unchanged: yes" in probe and "copy repo has review.marker: no" in probe, probe)
check("4. ... and the original fixture package's Git config is unchanged",
      (fx_real / "mathlib" / ".git" / "config").read_bytes() == orig_cfg)
check("4. the hostile inherited GIT_DIR reached nothing: the enclosing fixture repository has no review.marker",
      git(outer, "config", "--local", "--get", "review.marker").returncode != 0)
check("4. the suite logged free space and inodes before and after the copy, after the build and at the end",
      all(f"space: {p}" in r.stdout for p in ("before the package copy", "after the package copy",
                                               "after the trusted build", "at the end")), r.stdout[-1500:])
check("4. the copy was cleaned up", not any((base / "runner-temp").glob("qpcp-suite.*")), list((base / "runner-temp").iterdir()))

# 5. run_tests.sh's own order
code = "\n".join(l.split("#", 1)[0] for l in (ROOT / "tests" / "run_tests.sh").read_text().splitlines())
check("5. run_tests.sh copies .lake/packages without matched hard-link patterns",
      "cp -R -p --reflink=auto" in code and "cp -c -R -p" in code and not HARDLINK.search(code))
inner = code[code.find('ROOT="$(pwd -P)"'):]
check("5. inside the copy, the ceiling is exported from the validated root and the preflight runs before any lake call",
      -1 < inner.find('export GIT_CEILING_DIRECTORIES="$ROOT/.lake/packages"') < inner.find("tests/check_package_copy.py")
      < inner.find("lake "), inner[:600])

hermetic_git.self_check(Path(__file__).resolve(), check)
print(f"{'FAILED' if fails else 'passed'}: {fails} failure(s)")
sys.exit(1 if fails else 0)
