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
sys.path.insert(0, str(ROOT / "scripts"))
import verification_record as vr  # noqa: E402  (the record builder's own names and tree reader)
HEX40 = re.compile(r"^[0-9a-f]{40}$")
RECORD = re.compile(r"^records/([0-9a-f]{40})\.json$")
MAX_CHAIN = 500
REGULAR = ("000000", "100644")
MAX_RECORD = 4 * 1024 * 1024
RECORD_KEYS = {"format", "evidence", "run", "verifiedAt"}       # plus "display", which is optional
EVIDENCE_KEYS = {"commit", "toolchain", "mathlib", "items"}
ITEM_KEYS = {"kind", "id", "declaration", "path", "blob", "verdict", "statementDigest", "dependsOn",
             "statementPath", "statementLine"}
RUN_URL = re.compile(r"^https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/actions/runs/[0-9]+/attempts/[0-9]+$")
STAMP = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$")


class NoSkip(Exception):
    pass


def git(repo, *args):
    p = subprocess.run(["git", "-C", str(repo), *args], capture_output=True)
    if p.returncode != 0:
        raise NoSkip(f"git {args[0]} failed")
    return p.stdout


def _strict_json(raw):
    """JSON with no duplicate keys and no NaN or Infinity; anything else is NoSkip."""
    def pairs(kv):
        keys = [k for k, _ in kv]
        if len(set(keys)) != len(keys):
            raise NoSkip("a record repeats a key")
        return dict(kv)

    def constant(name):
        raise NoSkip(f"a record uses the non-JSON constant {name}")
    try:
        return json.loads(raw.decode("utf-8", errors="strict"), object_pairs_hook=pairs, parse_constant=constant)
    except (UnicodeDecodeError, ValueError, RecursionError):
        raise NoSkip("a record is not valid UTF-8 JSON")


def validate_record(repo, sha, raw):
    """The published record for <sha> (scripts/verification_record.py's build_record), checked as
    evidence: the supported format, the exact shape, ACCEPTED items only, and the identity
    bindings to the tree at <sha>: its toolchain, its Mathlib revision, and every contribution
    file with its blob, no more and no fewer. Raises NoSkip; never any other exception.
    `display` is optional display metadata and is not evidence: only its type is checked."""
    doc = _strict_json(raw)
    if not isinstance(doc, dict) or not (set(doc) == RECORD_KEYS or set(doc) == RECORD_KEYS | {"display"}):
        raise NoSkip(f"the record for {sha[:7]} does not have the published shape")
    if type(doc["format"]) is not int or doc["format"] != vr.FORMAT:
        raise NoSkip(f"the record for {sha[:7]} has an unsupported format")
    if "display" in doc and not isinstance(doc["display"], dict):
        raise NoSkip(f"the record for {sha[:7]} has a malformed display")
    run = doc["run"]
    if not (isinstance(run, dict) and set(run) == {"url", "attempt"} and isinstance(run["url"], str)
            and RUN_URL.match(run["url"]) and type(run["attempt"]) is int and run["attempt"] >= 1
            and isinstance(doc["verifiedAt"], str) and STAMP.match(doc["verifiedAt"])):
        raise NoSkip(f"the record for {sha[:7]} has malformed run provenance")
    ev = doc["evidence"]
    if not isinstance(ev, dict) or set(ev) != EVIDENCE_KEYS:
        raise NoSkip(f"the record for {sha[:7]} has malformed evidence")
    if ev["commit"] != sha:
        raise NoSkip(f"the record for {sha[:7]} names another commit")
    items = ev["items"]
    if not isinstance(items, list) or not all(isinstance(i, dict) and set(i) == ITEM_KEYS for i in items):
        raise NoSkip(f"the record for {sha[:7]} has malformed items")
    seen = {}
    for it in items:
        if it["verdict"] != "ACCEPTED":
            raise NoSkip(f"the record for {sha[:7]} has an item that is not ACCEPTED")
        try:
            vr.validate_item({k: it[k] for k in ITEM_KEYS - {"statementPath", "statementLine"}})
        except (vr.Fault, TypeError, KeyError, AttributeError):
            raise NoSkip(f"the record for {sha[:7]} has a malformed item")
        if not (isinstance(it["statementPath"], str) and type(it["statementLine"]) is int and it["statementLine"] >= 1):
            raise NoSkip(f"the record for {sha[:7]} has a malformed statement location")
        if it["path"] in seen:
            raise NoSkip(f"the record for {sha[:7]} lists a file twice")
        seen[it["path"]] = it["blob"]
    try:
        tree = vr.tree_contributions(repo, sha)
        toolchain = vr.git(repo, "show", f"{sha}:lean-toolchain").strip()
        manifest = json.loads(vr.git(repo, "show", f"{sha}:lake-manifest.json"))
        mathlib = next(p.get("rev") for p in manifest.get("packages", []) if p.get("name") == "mathlib")
    except (vr.Fault, ValueError, StopIteration, AttributeError, TypeError):
        raise NoSkip(f"the tree at {sha[:7]} cannot be read to check its record")
    if seen != tree:
        raise NoSkip(f"the record for {sha[:7]} does not cover exactly the contribution files at that commit")
    if ev["toolchain"] != toolchain or ev["mathlib"] != mathlib:
        raise NoSkip(f"the record for {sha[:7]} names another toolchain or Mathlib revision")


def pin_ref(repo, ref):
    """The site-data ref, resolved ONCE to an immutable commit; every read below uses that commit."""
    if not isinstance(ref, str) or not ref or ref.startswith("-"):
        raise NoSkip("no site-data ref")
    out = git(repo, "rev-parse", "--verify", "--end-of-options", f"{ref}^{{commit}}").decode().strip()
    if not HEX40.fullmatch(out):
        raise NoSkip("the site-data ref does not name one commit")
    return out


def verified_commits(repo, ref="origin/site-data"):
    """The commits with a valid published verification record at ONE pinned site-data commit.

    Every entry of records/ must be a regular file (mode 100644, a blob) named <sha>.json: a
    symbolic link, an executable, a submodule, a folder or any other name gives NO SKIP for
    the whole decision. Each record is read by its blob id and checked by validate_record.
    Returns (pinned site-data commit, set of verified commits)."""
    pinned = pin_ref(repo, ref)
    listing = git(repo, "ls-tree", "-z", pinned, "--", "records").split(b"\0")
    entries = [e for e in listing if e]
    if len(entries) != 1 or not entries[0].endswith(b"\trecords") or not entries[0].startswith(b"040000 tree "):
        raise NoSkip("records/ is not one folder at the pinned site-data commit")
    out = set()
    for raw in git(repo, "ls-tree", "-z", f"{pinned}:records").split(b"\0"):
        if not raw:
            continue
        meta, _, name = raw.partition(b"\t")
        parts = meta.split(b" ")
        if len(parts) != 3 or parts[0] != b"100644" or parts[1] != b"blob":
            raise NoSkip("an entry in records/ is not a regular file")
        m = RECORD.fullmatch("records/" + name.decode("utf-8", "replace"))
        if not m:
            raise NoSkip("an unexpected file in records/")
        sha, blob = m.group(1), parts[2].decode("ascii", "replace")
        size = git(repo, "cat-file", "-s", blob).strip()
        if not size.isdigit() or int(size) > MAX_RECORD:
            raise NoSkip(f"the record for {sha[:7]} is too large")
        validate_record(repo, sha, git(repo, "cat-file", "blob", blob))
        out.add(sha)
    return pinned, out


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
    """Exit 0 with one JSON decision, or 1 on a usage error. A caller must treat a nonzero exit,
    absent output or output it cannot parse as NO SKIP, never infer a skip from completion."""
    if len(argv) not in (3, 4) or argv[1] != "decide":
        print("usage: verify_skip.py decide <commit> [<site-data-ref>]")
        return 1
    try:
        pinned, verified = verified_commits(ROOT, argv[3] if len(argv) == 4 else "origin/site-data")
        out = dict(decide(ROOT, argv[2], verified), siteData=pinned)
    except NoSkip as e:
        out = {"skip": False, "commit": argv[2], "reason": f"fail closed: {e}"}
    except Exception as e:  # any other failure is still a structured no-skip, with a bounded reason
        out = {"skip": False, "commit": argv[2], "reason": f"fail closed: {type(e).__name__}"}
    print(json.dumps(out, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
