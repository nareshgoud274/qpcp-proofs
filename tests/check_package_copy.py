#!/usr/bin/env python3
"""Preflight for the test suite's copy of .lake/packages (tests/run_tests.sh), before anything uses it.

    check_package_copy.py <lake-manifest.json> <copy-packages-dir> [<real-packages-dir>]

Run by the suite twice: in the first process, with the real packages folder (inode checks
included), and again inside the copy after its re-entry. It refuses (prints FAULT, exits 2) unless:

  * accounting: the copy's packages folder is a real directory whose entries are exactly the
    packages lake-manifest.json names, each a real directory (never a symbolic link);
  * independent Git metadata: each package's .git is a real directory (not a symbolic link, not a
    `gitdir:` file), with no `commondir` and no object `alternates`; Git, asked from inside the
    package with the scrubbed environment and the ceiling at the copy's packages folder, names the
    package as its toplevel and the package's own .git as both its Git directory and its common
    directory;
  * links: no symbolic link inside any .git, and every other symbolic link resolves to a path inside
    its own package (one real pinned package has such a link: batteries/docs/README.md ->
    ../README.md). A link that escapes its package, or dangles out of it, is refused;
  * no shared inode (with the real packages folder given): no regular file in the copy is one of
    the real packages' inodes (compared as (device, inode)), or has a second link at all.

The inode check alone is not an isolation proof: a symbolic link or a shared Git directory shares
state without sharing an inode, which is why the link and Git-metadata checks exist.
"""
import json
import os
import subprocess
import sys
from pathlib import Path


def git_env(ceiling):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_CEILING_DIRECTORIES=str(ceiling), GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
    return env


def rev_parse(pkg, env, *what):
    r = subprocess.run(["git", "-C", str(pkg), "rev-parse", *what], capture_output=True, text=True, env=env)
    return r.returncode, r.stdout.splitlines(), r.stderr.strip()[:160]


def inside(path, root):
    try:
        Path(path).relative_to(root)
        return True
    except ValueError:
        return False


def check(manifest, copy, real=None):
    problems = []
    if copy.is_symlink() or not copy.is_dir():
        return [f"the copy's packages folder {copy} is not a real directory"]
    copy = copy.resolve()
    try:
        names = sorted(p["name"] for p in json.loads(Path(manifest).read_text())["packages"])
    except (OSError, ValueError, KeyError, TypeError) as e:
        return [f"cannot read the package names from {manifest}: {e}"]
    entries = sorted(os.listdir(copy))
    if entries != names:
        problems.append(f"the packages folder holds {entries}, not exactly the manifest's {names}")
    env = git_env(copy)
    for name in names:
        pkg = copy / name
        if pkg.is_symlink():
            problems.append(f"{name}: the package is a symbolic link (to {os.readlink(pkg)})")
            continue
        if not pkg.is_dir():
            problems.append(f"{name}: missing")
            continue
        dot = pkg / ".git"
        if dot.is_symlink():
            problems.append(f"{name}: .git is a symbolic link (to {os.readlink(dot)})")
            continue
        if not dot.is_dir():
            problems.append(f"{name}: .git is not a directory (a gitdir file, or missing)")
            continue
        for shared in ("commondir", "objects/info/alternates"):
            if (dot / shared).exists() or (dot / shared).is_symlink():
                problems.append(f"{name}: .git/{shared} exists (shared Git metadata)")
        rc, out, err = rev_parse(pkg, env, "--show-toplevel", "--absolute-git-dir", "--git-common-dir")
        if rc != 0 or len(out) != 3:
            problems.append(f"{name}: Git finds no repository of its own here ({err})")
            continue
        top, gdir, common = out
        common = (pkg / common).resolve() if not os.path.isabs(common) else Path(common).resolve()
        if Path(top).resolve() != pkg or Path(gdir).resolve() != dot.resolve() or common != dot.resolve():
            problems.append(f"{name}: toplevel {top}, Git directory {gdir}, common directory {common}; "
                            f"all must be the package and its own .git")
    real_inodes = set()
    if real is not None:
        for d, _, files in os.walk(real):
            for f in files:
                st = os.lstat(os.path.join(d, f))
                real_inodes.add((st.st_dev, st.st_ino))
    shared = linked = 0
    example = None
    for d, dirs, files in os.walk(copy):     # never follows a directory link; links are checked below
        for n in dirs + files:
            path = Path(d) / n
            if path.is_symlink():
                rel = path.relative_to(copy)
                pkg = copy / rel.parts[0]
                target = Path(os.path.realpath(path))
                if ".git" in rel.parts[1:]:
                    problems.append(f"a symbolic link inside Git metadata: {rel}")
                elif len(rel.parts) == 1:
                    pass  # a package entry that is a link: reported above
                elif not inside(target, pkg.resolve()):
                    problems.append(f"a symbolic link escapes its package: {rel} -> {os.readlink(path)} ({target})")
        for f in files:
            path = os.path.join(d, f)
            st = os.lstat(path)
            if os.path.islink(path) or not os.path.isfile(path):
                continue
            if (st.st_dev, st.st_ino) in real_inodes:
                shared += 1
                example = example or path
            elif st.st_nlink > 1:
                linked += 1
                example = example or path
    if shared:
        problems.append(f"{shared} file(s) in the copy are the real packages' own inodes (hard links), e.g. {example}")
    if linked:
        problems.append(f"{linked} file(s) in the copy have more than one link, e.g. {example}")
    return problems


def main(argv):
    if len(argv) not in (3, 4):
        print(__doc__)
        return 2
    real = Path(argv[3]).resolve() if len(argv) == 4 else None
    problems = check(Path(argv[1]), Path(argv[2]), real)
    if problems:
        for p in problems:
            print(f"FAULT: package copy: {p}")
        return 2
    n = len(json.loads(Path(argv[1]).read_text())["packages"])
    print(f"package copy: the manifest's {n} packages, each a real directory with its own Git directory; "
          f"no link escapes its package" + ("; no file shares an inode with the real packages" if real else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
