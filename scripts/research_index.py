#!/usr/bin/env python3
"""The research index: ledger READER, immutable bundle, and CAS publication (lanes protocol note 3,
section E; N1 and N5). NOT WIRED IN, and it has no ledger write path: nothing here appends to the
ledger, merges, or holds a production credential. Publication writes only to the site-data
repository it is given, and only by compare-and-swap.

    verify_ledger(repo, tip, anchor, known_types) -> Ledger         (raises Fault or Unknown)
    build_bundle(index, manifest) -> Bundle                         (pure; deterministic bytes)
    publish(site, branch, bundle, S, L, ancestry, ...) -> result    (CAS on the site-data branch)
    observe(site, branch, observation, ...) -> result               (CAS on the observation signal)
    read_published(tree, now) -> what a reader may show             (pure)

N1, THE READER. From the anchor's pinned genesis (repository id, genesis commit, genesis digest)
to a tip, every first-parent transition must only append. The genesis commit holds exactly
GENESIS.json (with the anchored digest), which stays untouched. A transition is a mode-aware raw
diff touching only segments/NNNNNN.ndjson, regular files (000000 or 100644 -> 100644), no deletion, rename or mode
change, only the last segment modified and its old bytes an exact prefix of the new, new segments
only with the next number, every segment ending in LF and holding at most 1,000 lines. Every line
is canonical JSON (sorted keys, no spaces, UTF-8) with seq 1, 2, 3..., prev the SHA-256 of the
previous line (the genesis digest for seq 1), schema qpcp-ledger/1 and a type the pinned schema
knows. Any violation is a Fault (an integrity freeze). An unreadable object, a shallow history or
a tip whose check cannot complete is Unknown, also a freeze, never a pass.

RECOVERY IS REFUSED. An anchor with any recovery entry (restore or re-genesis) is refused as an
unsupported recovery state, until the recovery semantics (reconciling real source-side effects
before unfreezing, exact ranges and digests) are specified and reviewed.

N5, PUBLICATION. The input vector is (S, L): the source main commit and the verified ledger tip.
A bundle is index/b/<digest>/{index.json, manifest.json}; the digest is SHA-256 over their
canonical bytes, which hold no clock and no commit of their own. The pointer index/current.json
(digest, S, L, generation) moves only by CAS: read the pointer at the observed tip, check
componentwise non-regression (S and L each equal to, or a descendant of, the published one; an
incomparable pair is rejected; identical inputs are an idempotent retry and must have the same
digest, else a determinism fault), commit with the observed tip as parent, push without force,
and on rejection re-read, revalidate and retry within a bounded budget. A bundle path that exists
must hold identical bytes. The observation signal index/observed.json advances by its own CAS,
monotonically in (S, L) and then time: a stale success never overwrites a newer failure.

THE READER OF THE SITE. pointer -> bundle -> manifest -> digest, and the signal's named bundle,
must all agree, or the result is unknown. It shows "as of <observation>, inputs match" only for a
signal younger than the bound whose identity equals the bundle's; otherwise "as of <bundle>;
currentness unknown". Never "current" or "live".
"""

import hashlib
import json
import re
import subprocess
import tempfile
from pathlib import Path

SCHEMA = "qpcp-ledger/1"
SEGMENT = re.compile(r"^segments/([0-9]{6})\.ndjson$")
MAX_LINES = 1000
HEX40 = re.compile(r"^[0-9a-f]{40}$")
HEX64 = re.compile(r"^[0-9a-f]{64}$")
BUNDLE_SCHEMA = "qpcp-index-bundle/1"


class Fault(Exception):
    """An integrity freeze: the ledger or the published index is not what it must be."""


class Unknown(Exception):
    """The check could not complete: also a freeze, never a pass."""


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def sha256(b):
    return hashlib.sha256(b).hexdigest()


def _git(repo, *args, data=None):
    p = subprocess.run(["git", "-C", str(repo), *args], input=data, capture_output=True)
    if p.returncode:
        raise Unknown(f"git {args[0]} failed: {p.stderr.decode('utf-8', 'replace').strip()[:200]}")
    return p.stdout


# ------------------------------------------------------------------ N1: the ledger reader

def _strict(raw):
    def pairs(kv):
        if len({k for k, _ in kv}) != len(kv):
            raise Fault("a ledger line repeats a key")
        return dict(kv)
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=pairs,
                          parse_constant=lambda c: (_ for _ in ()).throw(Fault(f"non-JSON constant {c}")))
    except (UnicodeDecodeError, ValueError):
        raise Fault("a ledger line is not UTF-8 JSON")


def check_anchor(anchor):
    if not isinstance(anchor, dict) or set(anchor) != {"repository_id", "genesis_commit", "genesis_digest", "recovery"}:
        raise Fault("the anchor does not have the anchor shape")
    if not (isinstance(anchor["repository_id"], int) and HEX40.match(str(anchor["genesis_commit"]))
            and HEX64.match(str(anchor["genesis_digest"])) and isinstance(anchor["recovery"], list)):
        raise Fault("the anchor's fields are malformed")
    if anchor["recovery"]:
        raise Fault("unsupported recovery state: the anchor has recovery entries, and recovery is refused "
                    "until its semantics are specified and reviewed")


def verify_ledger(repo, tip, anchor, known_types):
    """Verify the ledger from the anchor's genesis to `tip`. Returns {"tip", "seq", "hash", "events"}."""
    check_anchor(anchor)
    if not HEX40.match(str(tip)):
        raise Unknown("the tip is not a full commit id")
    if _git(repo, "rev-parse", "--is-shallow-repository").strip() != b"false":
        raise Unknown("the ledger history is shallow")
    g = anchor["genesis_commit"]
    _git(repo, "cat-file", "-e", f"{g}^{{commit}}")
    _git(repo, "cat-file", "-e", f"{tip}^{{commit}}")
    if _git(repo, "rev-list", "--parents", "-n", "1", g).split()[1:]:
        raise Fault("the genesis commit has a parent")
    listing = _git(repo, "ls-tree", "-z", g).split(b"\0")
    entries = [e for e in listing if e]
    if len(entries) != 1 or not entries[0].startswith(b"100644 blob ") or not entries[0].endswith(b"\tGENESIS.json"):
        raise Fault("the genesis commit must hold exactly GENESIS.json, a regular file")
    if sha256(_git(repo, "show", f"{g}:GENESIS.json")) != anchor["genesis_digest"]:
        raise Fault("GENESIS.json does not have the anchored digest")
    chain = _git(repo, "rev-list", "--first-parent", tip).decode().split()
    if g not in chain:
        raise Fault("the genesis is not on the tip's first-parent chain")
    chain = list(reversed(chain[:chain.index(g) + 1]))          # genesis first
    segments = {}                                                # number -> bytes
    for parent, child in zip(chain, chain[1:]):
        parents = _git(repo, "rev-list", "--parents", "-n", "1", child).decode().split()[1:]
        if not parents or parents[0] != parent:
            raise Fault("a transition's first parent is not the previous commit")
        raw = _git(repo, "diff-tree", "-r", "-z", "--raw", "--no-renames", "--no-ext-diff", "--no-textconv",
                   parent, child).split(b"\0")
        if raw and raw[-1] == b"":
            raw.pop()
        last = max(segments) if segments else 0
        changed = []
        for i in range(0, len(raw), 2):
            head = raw[i].decode("ascii", "replace")
            if not head.startswith(":") or i + 1 >= len(raw):
                raise Unknown("unparseable diff-tree output")
            old_mode, new_mode, _, new_blob, status = head[1:].split(" ")
            try:
                path = raw[i + 1].decode("utf-8", errors="strict")
            except UnicodeDecodeError:
                raise Fault("a non-UTF-8 path in the ledger")
            m = SEGMENT.match(path)
            if not m:
                raise Fault(f"a ledger transition touches {path!r}, which is not a segment")
            if status not in ("A", "M") or new_mode != "100644" or old_mode not in ("000000", "100644"):
                raise Fault(f"{path}: {status} with modes {old_mode} -> {new_mode}: only appends are allowed")
            changed.append((int(m.group(1)), status, new_blob))
        for num, status, blob in sorted(changed):
            new = _git(repo, "cat-file", "blob", blob)
            if status == "M":
                if num != last or num not in segments:
                    raise Fault(f"segment {num:06d} is modified but is not the last segment")
                if not new.startswith(segments[num]):
                    raise Fault(f"segment {num:06d}: the old bytes are not a prefix of the new (a rewritten past)")
            else:
                if num != last + 1:
                    raise Fault(f"segment {num:06d} added out of order (expected {last + 1:06d})")
                if last and len(segments[last].splitlines()) != MAX_LINES:
                    raise Fault(f"segment {num:06d} was started before {last:06d} was full")
                last = num
            if not new.endswith(b"\n"):
                raise Fault(f"segment {num:06d} does not end in LF")
            if len(new.splitlines()) > MAX_LINES:
                raise Fault(f"segment {num:06d} has more than {MAX_LINES} lines")
            segments[num] = new
    # Every line, in order, with its hash chain.
    events, prev, seq = [], anchor["genesis_digest"], 0
    for num in sorted(segments):
        for line in segments[num].split(b"\n")[:-1]:
            e = _strict(line)
            if canonical(e) != line:
                raise Fault(f"a ledger line is not canonical JSON (seq after {seq})")
            if not isinstance(e, dict) or set(e) != {"seq", "prev", "schema", "type", "body"}:
                raise Fault(f"a ledger line after seq {seq} does not have the event shape")
            if e["schema"] != SCHEMA:
                raise Fault(f"an unknown ledger schema {e['schema']!r}")
            if type(e["seq"]) is not int or e["seq"] != seq + 1:
                raise Fault(f"a seq gap or repeat after {seq}")
            if e["prev"] != prev:
                raise Fault(f"seq {e['seq']}: prev is not the hash of the previous line")
            if e["type"] not in known_types:
                raise Fault(f"seq {e['seq']}: an unknown event type {e['type']!r}")
            seq, prev = e["seq"], sha256(line)
            events.append(e)
    return {"tip": tip, "seq": seq, "hash": prev, "events": events}


# ------------------------------------------------------------------ N5: the bundle

def build_bundle(index, manifest):
    """Canonical bytes and digest. `manifest` must name S, L and the derived identifiers; no clock."""
    if not isinstance(manifest, dict) or not HEX40.match(str(manifest.get("S"))) or not HEX40.match(str(manifest.get("L"))):
        raise Fault("a manifest must name S and L as full commit ids")
    if any(k in manifest for k in ("time", "built_at", "generatedAt")):
        raise Fault("a manifest may not carry a clock (bundles are determined by their inputs)")
    m = dict(manifest, schema=BUNDLE_SCHEMA)
    ib, mb = canonical(index), canonical(m)
    return {"index": ib, "manifest": mb, "digest": sha256(ib + b"\n" + mb), "S": m["S"], "L": m["L"]}


def _read(site, tip, path):
    p = subprocess.run(["git", "-C", str(site), "show", f"{tip}:{path}"], capture_output=True)
    return p.stdout if p.returncode == 0 else None


def _not_regressing(old, new, ancestry):
    """componentwise: each of S and L equal to or a descendant of the published one."""
    s_ok = old["S"] == new["S"] or ancestry("S", old["S"], new["S"])
    l_ok = old["L"] == new["L"] or ancestry("L", old["L"], new["L"])
    s_back = old["S"] != new["S"] and ancestry("S", new["S"], old["S"])
    l_back = old["L"] != new["L"] and ancestry("L", new["L"], old["L"])
    if s_ok and l_ok:
        return "forward"
    if (s_back or old["S"] == new["S"]) and (l_back or old["L"] == new["L"]):
        return "older"
    return "incomparable"


def _commit_and_push(site, remote, branch, tip, files, message):
    """One commit on top of `tip` holding `files` (path -> bytes) added to tip's tree; push without force."""
    with tempfile.TemporaryDirectory() as d:
        env_index = str(Path(d) / "index")
        env = {"GIT_INDEX_FILE": env_index}
        import os
        full = dict(os.environ, **env)
        run = lambda *a, data=None: subprocess.run(["git", "-C", str(site), *a], input=data, capture_output=True, env=full)
        if tip:
            if run("read-tree", tip).returncode:
                raise Unknown("cannot read the site-data tree")
        for path, data in files.items():
            h = run("hash-object", "-w", "--stdin", data=data)
            if h.returncode:
                raise Unknown("cannot write an object")
            r = run("update-index", "--add", "--cacheinfo", f"100644,{h.stdout.decode().strip()},{path}")
            if r.returncode:
                raise Unknown("cannot stage a file")
        tree = run("write-tree").stdout.decode().strip()
        args = ["commit-tree", tree, "-m", message] + (["-p", tip] if tip else [])
        c = run(*args)
        if c.returncode:
            raise Unknown("cannot make the commit")
        commit = c.stdout.decode().strip()
    # No force: the remote refuses this unless its branch is still `tip` (a fast-forward from it).
    p = subprocess.run(["git", "-C", str(site), "push", "-q", remote, f"{commit}:refs/heads/{branch}"], capture_output=True)
    return commit if p.returncode == 0 else None


def _tip(site, remote, branch):
    subprocess.run(["git", "-C", str(site), "fetch", "-q", remote, f"+refs/heads/{branch}:refs/remotes/cas/{branch}"],
                   capture_output=True)
    p = subprocess.run(["git", "-C", str(site), "rev-parse", "--verify", "-q", f"refs/remotes/cas/{branch}"], capture_output=True)
    return p.stdout.decode().strip() if p.returncode == 0 else None


def publish(site, remote, branch, bundle, ancestry, retries=5):
    """CAS-publish `bundle` and move the pointer. Returns {"result": "published"|"idempotent"|..., ...}."""
    for attempt in range(1, retries + 1):
        tip = _tip(site, remote, branch)
        cur_raw = _read(site, tip, "index/current.json") if tip else None
        cur = json.loads(cur_raw) if cur_raw else None
        base = f"index/b/{bundle['digest']}/"
        files = {base + "index.json": bundle["index"], base + "manifest.json": bundle["manifest"]}
        for path, data in files.items():
            have = _read(site, tip, path) if tip else None
            if have is not None and have != data:
                raise Fault(f"{path} exists with other bytes: bundles are immutable")
        if cur is not None:
            order = _not_regressing(cur, bundle, ancestry)
            if cur["S"] == bundle["S"] and cur["L"] == bundle["L"]:
                if cur["digest"] != bundle["digest"]:
                    raise Fault("determinism fault: the same (S, L) built a different bundle")
                return {"result": "idempotent", "generation": cur["generation"], "attempts": attempt}
            if order == "older":
                return {"result": "rejected-older", "published": cur, "attempts": attempt}
            if order == "incomparable":
                return {"result": "rejected-incomparable", "published": cur, "attempts": attempt}
        gen = (cur["generation"] + 1) if cur else 1
        pointer = canonical({"digest": bundle["digest"], "S": bundle["S"], "L": bundle["L"], "generation": gen})
        files["index/current.json"] = pointer + b"\n"
        if _commit_and_push(site, remote, branch, tip, files, f"index: generation {gen}"):
            return {"result": "published", "generation": gen, "attempts": attempt}
    return {"result": "retry-budget-exhausted", "attempts": retries}


def observe(site, remote, branch, obs, ancestry, retries=5):
    """CAS the observation signal. `obs` = {"S", "L", "derived", "at" (epoch seconds), "result", "bundle"}.
    It advances only if (S, L) does not go back and the time is later: a stale success never
    overwrites a newer failure."""
    for attempt in range(1, retries + 1):
        tip = _tip(site, remote, branch)
        raw = _read(site, tip, "index/observed.json") if tip else None
        cur = json.loads(raw) if raw else None
        if cur is not None:
            order = _not_regressing(cur, obs, ancestry)
            if order != "forward" or obs["at"] <= cur["at"]:
                return {"result": "not-newer", "observed": cur, "attempts": attempt}
        if _commit_and_push(site, remote, branch, tip, {"index/observed.json": canonical(obs) + b"\n"},
                            f"observation at {obs['at']}"):
            return {"result": "observed", "attempts": attempt}
    return {"result": "retry-budget-exhausted", "attempts": retries}


# ------------------------------------------------------------------ the site's reader

def read_published(files, now, bound=7200):
    """`files` maps paths to bytes (one site-data tree). Pure. Returns what the site may show."""
    try:
        cur = json.loads(files["index/current.json"])
        base = f"index/b/{cur['digest']}/"
        ib, mb = files[base + "index.json"], files[base + "manifest.json"]
        if sha256(ib + b"\n" + mb) != cur["digest"]:
            return {"state": "unknown", "why": "the bundle's bytes do not have its digest"}
        man = json.loads(mb)
        if (man.get("S"), man.get("L")) != (cur["S"], cur["L"]):
            return {"state": "unknown", "why": "the pointer and the manifest name different inputs"}
    except (KeyError, ValueError, TypeError):
        return {"state": "unknown", "why": "a reference is missing or malformed"}
    try:
        obs = json.loads(files["index/observed.json"])
    except (KeyError, ValueError):
        obs = None
    if obs and obs.get("bundle") == cur["digest"] and (obs.get("S"), obs.get("L")) == (cur["S"], cur["L"]) \
            and obs.get("result") == "match" and isinstance(obs.get("at"), (int, float)) and 0 <= now - obs["at"] <= bound:
        return {"state": "as-of", "line": f"as of {obs['at']}, inputs match", "digest": cur["digest"]}
    return {"state": "as-of-bundle", "line": "as of the bundle; currentness unknown", "digest": cur["digest"]}
