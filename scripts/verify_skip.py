#!/usr/bin/env python3
"""The verification-skip contract (lanes protocol note 2, section 7; #176). NOT TURNED ON.

    verify_skip.py decide <commit> [<site-data-ref>]

Prints one JSON decision: may verify-main skip the Lean build for <commit> because every change
since the last verified commit is research data? Exit 0 with {"skip": true|false, ...}, or exit 1
on a usage error. It writes nothing: no record, no pointer, no file, no ref. Nothing calls it yet;
verify-main is unchanged. Turning it on is a separate, reviewed change.

THE CONTRACT
- One authoritative writer of coverage. "Verified" means exactly: the site-data branch holds
  records/<sha>.json, written only by verify-main's `publish` job, only after every shard
  accepted everything (scripts/verification_record.py), and the record's own evidence.commit is
  <sha>. Nothing here, nor any research or index job, writes a record or a pointer. So
  verified_upto is derived, never stored, and it can only be moved by a new successful record.
- V, the baseline, is the NEAREST verified commit on C's FIRST-PARENT chain (C itself
  excluded), searched at most MAX_CHAIN commits back. A verified commit on a merged side branch
  is not on that chain and is never a baseline. A late success for an older commit cannot move V
  backward, because V is always the nearest one to C. No V within the bound: no skip.
- The history predicate (conservative): skip only if the UNION of the paths changed by EVERY
  first-parent transition from V to C lies inside research/. Each transition is a commit diffed
  against its own first parent (so a merge counts everything it brought in), with
  `git diff-tree -r -z --raw --no-renames`: modes from the trees, NUL-separated paths. So a core
  change followed by its revert is caught, though the endpoint diff is empty.
- Research-only means: the path is under research/ (and is not research itself), it is valid
  UTF-8, and both modes are a regular file (100644) or absent. Mode 100755, a symlink, a
  submodule, a non-UTF-8 name, or anything outside research/ (a rename across the boundary shows
  as a delete outside it) makes it not research-only.
- Fail closed: a shallow or incomplete history, an unknown commit, a git error, a malformed
  record, or a record whose evidence names another commit gives NO SKIP, never "start from
  current main". A skip never advances V, never publishes a Lean verification for C, and never
  resets the baseline. A research commit that later gets a full, successful, published
  verification moves V because of that verification.
- The trusted-input invariant: research data is outside the Lean and checker input set.
  tests/test_verify_skip.py checks that no Lean module, Lake file or checker script names
  research/. That is a static check, not a proof about future code: every change to the checker
  or the build must be reviewed with this invariant in mind.
"""

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HEX40 = re.compile(r"^[0-9a-f]{40}$")
RECORD = re.compile(r"^records/([0-9a-f]{40})\.json$")
MAX_CHAIN = 500
REGULAR = ("000000", "100644")


class NoSkip(Exception):
    pass


def git(repo, *args):
    p = subprocess.run(["git", "-C", str(repo), *args], capture_output=True)
    if p.returncode != 0:
        raise NoSkip(f"git {args[0]} failed")
    return p.stdout


def verified_commits(repo, ref="origin/site-data"):
    """The commits with a published verification record on `ref`, each checked against its own evidence."""
    names = git(repo, "ls-tree", "-z", "--name-only", ref, "records/").split(b"\0")
    out = set()
    for raw in names:
        if not raw:
            continue
        m = RECORD.fullmatch(raw.decode("utf-8", "replace"))
        if not m:
            raise NoSkip("an unexpected file in records/")
        sha = m.group(1)
        try:
            doc = json.loads(git(repo, "show", f"{ref}:records/{sha}.json"))
        except ValueError:
            raise NoSkip(f"the record for {sha[:7]} is not JSON")
        if not isinstance(doc, dict) or doc.get("evidence", {}).get("commit") != sha:
            raise NoSkip(f"the record for {sha[:7]} names another commit")
        out.add(sha)
    return out


def first_parent_chain(repo, commit):
    if git(repo, "rev-parse", "--is-shallow-repository").strip() != b"false":
        raise NoSkip("the history is shallow")
    if not HEX40.fullmatch(commit):
        raise NoSkip("not a full commit id")
    git(repo, "cat-file", "-e", f"{commit}^{{commit}}")
    chain = git(repo, "rev-list", "--first-parent", f"--max-count={MAX_CHAIN + 1}", commit).decode().split()
    if not chain or chain[0] != commit:
        raise NoSkip("the commit is not readable")
    return chain


def transition(repo, child):
    """The entries of `child` diffed against its first parent (a root commit: against nothing)."""
    parents = git(repo, "rev-list", "--parents", "-n", "1", child).decode().split()[1:]
    if not parents:
        raise NoSkip("the chain reached a root commit without a verified baseline")
    raw = git(repo, "diff-tree", "-r", "-z", "--raw", "--no-renames", "--no-ext-diff", "--no-textconv",
              parents[0], child)
    parts = raw.split(b"\0")
    if parts and parts[-1] == b"":
        parts.pop()
    entries = []
    for i in range(0, len(parts), 2):
        head = parts[i].decode("ascii", "replace")
        if not head.startswith(":") or i + 1 >= len(parts):
            raise NoSkip("unparseable diff-tree output")
        f = head[1:].split(" ")
        if len(f) != 5:
            raise NoSkip("unparseable diff-tree entry")
        try:
            path = parts[i + 1].decode("utf-8", errors="strict")
        except UnicodeDecodeError:
            path = None
        entries.append((f[0], f[1], f[4], path))
    return entries


def research_only(entry):
    old_mode, new_mode, status, path = entry
    return (path is not None and path.startswith("research/") and len(path) > len("research/")
            and old_mode in REGULAR and new_mode in REGULAR and status in ("A", "M", "D"))


def decide(repo, commit, verified):
    """{"skip": bool, ...}; never raises for a decision, always fails closed."""
    try:
        chain = first_parent_chain(repo, commit)
        if commit in verified:
            return {"skip": False, "commit": commit, "reason": "already verified: nothing to skip"}
        baseline = next((c for c in chain[1:MAX_CHAIN + 1] if c in verified), None)
        if baseline is None:
            return {"skip": False, "commit": commit, "reason": f"no verified commit within {MAX_CHAIN} on the first-parent chain"}
        changed, outside = set(), []
        for child in chain[:chain.index(baseline)]:
            for e in transition(repo, child):
                changed.add(e[3] if e[3] is not None else "<non-UTF-8 name>")
                if not research_only(e):
                    outside.append((child[:7], e[3], e[0], e[1]))
        if outside:
            return {"skip": False, "commit": commit, "verified_upto": baseline,
                    "reason": "a change since the last verified commit is not research data", "outside": outside[:20]}
        return {"skip": True, "commit": commit, "verified_upto": baseline, "paths": sorted(changed),
                "display": f"Lean verification last completed at {baseline[:7]}; changes since are research-only"}
    except NoSkip as e:
        return {"skip": False, "commit": commit, "reason": f"fail closed: {e}"}


def main(argv):
    if len(argv) not in (3, 4) or argv[1] != "decide":
        print("usage: verify_skip.py decide <commit> [<site-data-ref>]")
        return 1
    try:
        verified = verified_commits(ROOT, argv[3] if len(argv) == 4 else "origin/site-data")
    except NoSkip as e:
        print(json.dumps({"skip": False, "commit": argv[2], "reason": f"fail closed: {e}"}))
        return 0
    print(json.dumps(decide(ROOT, argv[2], verified), sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
