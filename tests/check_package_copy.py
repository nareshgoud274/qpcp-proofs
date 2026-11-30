#!/usr/bin/env python3
"""Check the test suite's copy of .lake/packages (tests/run_tests.sh) before anything uses it.

    check_package_copy.py <real-packages-dir> <copy-packages-dir>

Every package in the copy must be its own Git repository: `git rev-parse --show-toplevel`, run in
the package with GIT_CEILING_DIRECTORIES at the copy's packages folder, names the package itself.
No regular file in the copy may share an inode with the real packages, or have a second link at
all: the copy is never a hard link of the real checkout's packages. Exit 0, or print FAULT and
exit 2.
"""
import os
import subprocess
import sys
from pathlib import Path


def main(argv):
    if len(argv) != 3:
        print(__doc__)
        return 2
    real, copy = Path(argv[1]).resolve(), Path(argv[2]).resolve()
    if not copy.is_dir() or not real.is_dir():
        print(f"FAULT: no packages folder at {copy if not copy.is_dir() else real}")
        return 2
    env = dict(os.environ, GIT_CEILING_DIRECTORIES=str(copy))
    problems = []
    pkgs = sorted(p for p in copy.iterdir() if p.is_dir() and not p.is_symlink())
    if not pkgs:
        problems.append("the copy has no packages")
    for p in pkgs:
        r = subprocess.run(["git", "-C", str(p), "rev-parse", "--show-toplevel"], capture_output=True,
                           text=True, env=env)
        top = r.stdout.strip()
        if r.returncode != 0 or Path(top).resolve() != p:
            problems.append(f"{p.name}: its Git toplevel is {top or 'none'} ({r.stderr.strip()[:120]})")
    real_inodes = set()
    for d, _, files in os.walk(real):
        for f in files:
            st = os.lstat(os.path.join(d, f))
            real_inodes.add((st.st_dev, st.st_ino))
    shared = linked = 0
    example = None
    for d, _, files in os.walk(copy):
        for f in files:
            path = os.path.join(d, f)
            st = os.lstat(path)
            if not os.path.isfile(path) or os.path.islink(path):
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
    if problems:
        for p in problems:
            print(f"FAULT: package copy: {p}")
        return 2
    print(f"package copy: {len(pkgs)} packages, each its own Git toplevel; no file shares an inode with the real packages")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
