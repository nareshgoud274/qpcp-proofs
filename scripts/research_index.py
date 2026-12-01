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

CALLER OBLIGATIONS (not checked here). verify_ledger checks the bytes, shape and hash chain from
the anchored genesis; it does NOT establish which repository supplied the objects (a cloned Git
object cannot), and anchor.repository_id is only type-checked (a positive integer). The caller
must fetch the ledger from the repository whose numeric id equals anchor.repository_id, read
using an authenticated API, and pass that clone. The schema check is the event envelope and a
known type, not the semantics of an event's body, which the ledger's consumers must check.

RECOVERY IS REFUSED. An anchor with any recovery entry (restore or re-genesis) is refused as an
unsupported recovery state, until the recovery semantics (reconciling real source-side effects
before unfreezing, exact ranges and digests) are specified and reviewed.

N5, PUBLICATION. The input vector is (S, L): the source main commit and the verified ledger tip.
A bundle is index/b/<digest>/{index.json, manifest.json}; the digest is SHA-256 over their
canonical bytes, which hold no clock and no commit of their own. The pointer index/current.json
(digest, S, L, generation) moves only by CAS: read the pointer at the observed tip, check
componentwise non-regression (S and L each equal to, or a descendant of, the published one; an
incomparable pair is rejected; identical inputs are an idempotent retry and must have the same
digest, else a determinism fault), commit with the observed tip as parent, push as an exact CAS
(--force-with-lease naming that tip; never an unconditional force),
and on rejection re-read, revalidate and retry within a bounded budget. A bundle path that exists
must hold identical bytes. The observation signal index/observed.json advances by its own CAS,
monotonically in (S, L) and then time: a stale success never overwrites a newer failure.

THE TIP IS THREE-WAY: observed (a fetch that succeeded just now, into a ref deleted first, so a
cached ref is never evidence), confirmed missing (the remote is reachable and has no such branch;
only an explicit bootstrap may create it), or unknown (anything else: an outage, a failed fetch).
Unknown publishes and observes nothing and is never reported as success. A path absent from the
tip is told apart from an object that cannot be read (Unknown).
BEFORE ANY RESULT THE PUBLISHED STATE IS VALIDATED WHOLE: the pointer's shape, and its bundle's
index.json and manifest.json present, readable, well-formed and with the pointer's digest. A
damaged publication is a Fault (an integrity freeze), never an idempotent success; there is no
repair path.
THE PUSH IS AN EXACT CAS: --force-with-lease with the observed tip as the expected value ("absent"
for a bootstrap), and the commit's parent is that tip, so the push is a fast-forward the remote
accepts only if its branch still equals the observed tip, even if it was rewound or deleted after
the read. ASSUMPTION: the remote branch only moves forward (no force-push or deletion by anyone
else; the deployment must protect it). If it is rewound anyway, the next read sees the older
pointer and the non-regression checks apply to that; production recovery must re-read, never
reuse an earlier observation.
ANCESTRY is injected: ancestry(kind, a, b) answers True (b descends from a), False, or None
(unknown). Only True counts as descent; an unknown relation that decides the order makes it
unknown, and nothing is published or observed. (The real adapter, over first-parent lineage of
the source and the ledger with forks, missing objects, shallow history and rewinds, is not
implemented here.)

THE READER OF THE SITE. Every file is parsed strictly (no repeated key, no NaN or Infinity) and
must have its exact shape and schema. pointer -> bundle -> manifest -> digest must all agree, or
the result is unknown. It shows "as of <observation>, inputs match" only for a well-formed signal
younger than the bound whose WHOLE identity equals the bundle's: the bundle digest, S, L and every
derived identifier of the manifest (the same names, the same values); otherwise "as of <bundle>;
currentness unknown". A missing, malformed or contradictory signal is never a match. Never
"current" or "live".

SHAPES. index: a JSON OBJECT (string keys) whose values are any strict, finite JSON (null, booleans,
strings, finite numbers, lists, objects; no NaN or Infinity, no repeated key at any depth). The
reducer's output schema is not fixed until it is wired, so arbitrary nested values are deliberately
allowed; the top level must be an object, never a list, number or string (REVIEW196-R2 I4).
Every bundle file is held in its canonical bytes (sorted keys, no spaces), and is checked to be.
manifest {"schema": qpcp-index-bundle/1, "S", "L", "derived": {name: full hex id}};
pointer {"digest", "S", "L", "generation" (an int >= 1)}; observation {"schema":
qpcp-index-observation/1, "S", "L", "derived", "at" (a TICK), "result" ("match" | "failed"),
"bundle"}. S and L are 40-hex commit ids; digests are 64 hex.

TIME (REVIEW196-R4 I8). One timestamp domain everywhere: a tick is a whole number of seconds since
the Unix epoch, a Python int (never a bool, never a float), 0 <= tick <= MAX_TICK
(253402300799, 9999-12-31T23:59:59Z). _tick is the one validator: an observation's "at" (incoming
to observe() and stored, on both reading paths) and the reader's `now` and `bound` all use it.
fresh(at, now, bound) is the one freshness predicate: all three are ticks and
0 <= now - at <= bound, computed exactly in integers (no float rounding, no overflow). A value
outside the domain is malformed: observe() raises Fault and writes nothing; the reader gives
"currentness unknown" (never a match, never an exception). Large integers elsewhere in the index
data are unaffected.
"""

import hashlib
import json
import math
import re
import subprocess
import tempfile
from pathlib import Path

SCHEMA = "qpcp-ledger/1"
SEGMENT = re.compile(r"^segments/([0-9]{6})\.ndjson$")
MAX_LINES = 1000
HEX40 = re.compile(r"[0-9a-f]{40}")
HEX64 = re.compile(r"[0-9a-f]{64}")
DERIVED_NAME = re.compile(r"[a-z][a-z0-9-]{0,39}")
BUNDLE_SCHEMA = "qpcp-index-bundle/1"
OBSERVATION_SCHEMA = "qpcp-index-observation/1"


class Fault(Exception):
    """An integrity freeze: the ledger or the published index is not what it must be."""


class Unknown(Exception):
    """The check could not complete: also a freeze, never a pass."""


def _hex(v, rx):
    """A string that is exactly a match (never a substring, never str() of something else)."""
    return isinstance(v, str) and rx.fullmatch(v) is not None


def canonical(obj):
    """Canonical bytes. allow_nan=False: NaN and Infinity are not JSON, so they are never written."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False).encode("utf-8")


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
    rid = anchor["repository_id"]
    if not (type(rid) is int and rid > 0 and _hex(anchor["genesis_commit"], HEX40)
            and _hex(anchor["genesis_digest"], HEX64) and isinstance(anchor["recovery"], list)):
        raise Fault("the anchor's fields are malformed")
    if anchor["recovery"]:
        raise Fault("unsupported recovery state: the anchor has recovery entries, and recovery is refused "
                    "until its semantics are specified and reviewed")


def verify_ledger(repo, tip, anchor, known_types):
    """Verify the ledger from the anchor's genesis to `tip`. Returns {"tip", "seq", "hash", "events"}."""
    check_anchor(anchor)
    if not _hex(tip, HEX40):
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

def _derived_ok(d):
    return isinstance(d, dict) and all(isinstance(k, str) and DERIVED_NAME.fullmatch(k)
                                       and (_hex(v, HEX40) or _hex(v, HEX64)) for k, v in d.items())


def build_bundle(index, manifest):
    """Canonical bytes and digest. `manifest` names S, L and the derived identifiers; no clock."""
    if not isinstance(manifest, dict) or not _hex(manifest.get("S"), HEX40) or not _hex(manifest.get("L"), HEX40):
        raise Fault("a manifest must name S and L as full commit ids")
    if any(k in manifest for k in ("time", "built_at", "generatedAt")):
        raise Fault("a manifest may not carry a clock (bundles are determined by their inputs)")
    if set(manifest) - {"schema"} != {"S", "L", "derived"} or not _derived_ok(manifest["derived"]) \
            or manifest.get("schema", BUNDLE_SCHEMA) != BUNDLE_SCHEMA:
        raise Fault("a manifest is exactly S, L and derived (a map from a name to a full hex id)")
    if not isinstance(index, dict) or not all(isinstance(k, str) for k in index):
        raise Fault("an index is a JSON object with string keys (never a list, number or string)")
    m = dict(manifest, schema=BUNDLE_SCHEMA)
    try:
        ib, mb = canonical(index), canonical(m)
        _index(ib)
    except (ValueError, TypeError, _Bad) as e:
        raise Fault(f"an index must be strict, finite JSON: {e}")
    return {"index": ib, "manifest": mb, "digest": sha256(ib + b"\n" + mb), "S": m["S"], "L": m["L"],
            "derived": dict(m["derived"])}


# ------------------------------------------------------------------ strict reading and shapes

class _Bad(Exception):
    pass


def _parse(raw):
    """Strict JSON: UTF-8, no repeated key, no NaN or Infinity, no number that decodes to a
    non-finite float (1e9999), no string or key that is not valid Unicode (an escaped lone
    surrogate such as "\\ud800"). _Bad on anything else (I6)."""
    def pairs(kv):
        if len({k for k, _ in kv}) != len(kv):
            raise _Bad("a repeated key")
        return dict(kv)

    def const(c):
        raise _Bad(f"the non-JSON constant {c}")

    def flt(s):
        v = float(s)
        if not math.isfinite(v):
            raise _Bad(f"the number {s[:40]} is not finite")
        return v
    if not isinstance(raw, (bytes, bytearray)):
        raise _Bad("not bytes")
    try:
        x = json.loads(raw.decode("utf-8"), object_pairs_hook=pairs, parse_constant=const, parse_float=flt)
    except (UnicodeDecodeError, ValueError, RecursionError):
        raise _Bad("not UTF-8 JSON")
    _unicode_ok(x)
    return x


def _unicode_ok(x):
    """Every key and string encodes as UTF-8 (no lone surrogate). Iterative: no recursion limit."""
    stack = [x]
    while stack:
        v = stack.pop()
        if isinstance(v, str):
            try:
                v.encode("utf-8")
            except UnicodeEncodeError:
                raise _Bad("a string is not valid Unicode (a lone surrogate)")
        elif isinstance(v, dict):
            stack.extend(v.keys())
            stack.extend(v.values())
        elif isinstance(v, list):
            stack.extend(v)


def _canonical_bytes(raw, x, what):
    """raw must be exactly canonical(x). A value canonical() cannot write is _Bad, never a crash."""
    try:
        c = canonical(x)
    except (ValueError, UnicodeEncodeError) as e:
        raise _Bad(f"the {what} has no canonical form ({type(e).__name__})")
    if bytes(raw) != c:
        raise _Bad(f"the {what} is not in its canonical bytes")


def _pointer(raw):
    p = _parse(raw)
    if not isinstance(p, dict) or set(p) != {"digest", "S", "L", "generation"} or not _hex(p["digest"], HEX64) \
            or not _hex(p["S"], HEX40) or not _hex(p["L"], HEX40) or type(p["generation"]) is not int \
            or p["generation"] < 1:
        raise _Bad("the pointer does not have the pointer shape")
    return p


def _index(raw):
    """The index's bytes: strict JSON, a top-level object, and canonical (I4)."""
    x = _parse(raw)
    if not isinstance(x, dict):
        raise _Bad("the index is not a JSON object")
    _canonical_bytes(raw, x, "index")
    return x


def _bundle_files(ib, mb):
    """One rule for every bundle, supplied or stored (I7): the index strict, an object and canonical;
    the manifest strict, of the manifest shape and canonical. Returns the manifest; _Bad otherwise."""
    _index(ib)
    man = _manifest(mb)
    _canonical_bytes(mb, man, "manifest")
    return man


def check_bundle(bundle):
    """A caller-supplied bundle, validated whole before it is published (I4): exactly the bundle's
    fields; strict, canonical index and manifest bytes; the digest over them; S, L and derived equal
    to the manifest's. A digest-consistent but malformed payload is a Fault, never published."""
    if not isinstance(bundle, dict) or set(bundle) != {"index", "manifest", "digest", "S", "L", "derived"}:
        raise Fault("a bundle is exactly index, manifest, digest, S, L and derived")
    ib, mb = bundle["index"], bundle["manifest"]
    if not isinstance(ib, bytes) or not isinstance(mb, bytes):
        raise Fault("a bundle's index and manifest are bytes")
    try:
        man = _bundle_files(ib, mb)
    except _Bad as e:
        raise Fault(f"a malformed bundle: {e}")
    if not _hex(bundle["digest"], HEX64) or sha256(ib + b"\n" + mb) != bundle["digest"]:
        raise Fault("a bundle's digest is not the digest of its bytes")
    if (bundle["S"], bundle["L"], bundle["derived"]) != (man["S"], man["L"], man["derived"]):
        raise Fault("a bundle's S, L or derived differ from its manifest's")
    return bundle


def _manifest(raw):
    m = _parse(raw)
    if not isinstance(m, dict) or set(m) != {"schema", "S", "L", "derived"} or m["schema"] != BUNDLE_SCHEMA \
            or not _hex(m["S"], HEX40) or not _hex(m["L"], HEX40) or not _derived_ok(m["derived"]):
        raise _Bad("the manifest does not have the manifest shape")
    return m


MAX_TICK = 253402300799  # 9999-12-31T23:59:59Z, in seconds since the Unix epoch


def _tick(v):
    """The one timestamp domain (see TIME): an int, not a bool, 0 <= v <= MAX_TICK."""
    return type(v) is int and 0 <= v <= MAX_TICK


def fresh(at, now, bound):
    """The one freshness predicate: True only if at, now and bound are all ticks and
    0 <= now - at <= bound. Exact integer arithmetic; anything outside the domain is not fresh."""
    return _tick(at) and _tick(now) and _tick(bound) and 0 <= now - at <= bound


def check_observation(o):
    """The observation shape (also what observe() writes). _Bad if it is not exactly that."""
    if not isinstance(o, dict) or set(o) != {"schema", "S", "L", "derived", "at", "result", "bundle"} \
            or o["schema"] != OBSERVATION_SCHEMA or not _hex(o["S"], HEX40) or not _hex(o["L"], HEX40) \
            or not _derived_ok(o["derived"]) or not _tick(o["at"]) or o["result"] not in ("match", "failed") \
            or not _hex(o["bundle"], HEX64):
        raise _Bad("the observation does not have the observation shape")
    return o


def _observation(raw):
    return check_observation(_parse(raw))


# ------------------------------------------------------------------ the site-data branch

def _git_at(site, *a):
    return subprocess.run(["git", "-C", str(site), *a], capture_output=True)


def _tip(site, remote, branch):
    """("observed", sha) | ("missing", None) | ("unknown", why). Never a cached ref."""
    ref = f"refs/remotes/cas/{branch}"
    _git_at(site, "update-ref", "-d", ref)
    if _git_at(site, "rev-parse", "--verify", "-q", ref).returncode == 0:
        return ("unknown", "a cached tracking ref could not be removed")
    f = _git_at(site, "fetch", "-q", "--no-tags", remote, f"+refs/heads/{branch}:{ref}")
    if f.returncode == 0:
        p = _git_at(site, "rev-parse", "--verify", "-q", ref)
        sha = p.stdout.decode().strip()
        if p.returncode == 0 and _hex(sha, HEX40):
            return ("observed", sha)
        return ("unknown", "the fetch succeeded but left no ref")
    # Told apart: a reachable remote that has no such branch, and every other failure.
    ls = _git_at(site, "ls-remote", "--exit-code", remote, f"refs/heads/{branch}")
    if ls.returncode == 2 and not ls.stdout:
        return ("missing", None)
    return ("unknown", "the site-data branch could not be read: "
            + f.stderr.decode("utf-8", "replace").strip()[:120])


def _read(site, tip, path):
    """The bytes at `path` in `tip`, or None if the path is absent. Unknown if the tree or the object
    cannot be read; a Fault if the path is there but not a regular file."""
    ls = _git_at(site, "ls-tree", "-z", tip, "--", path)
    if ls.returncode:
        raise Unknown(f"the tree of {tip[:12]} cannot be read")
    entries = [e for e in ls.stdout.split(b"\0") if e]
    if not entries:
        return None
    head, _, name = entries[0].partition(b"\t")
    fields = head.decode("ascii", "replace").split(" ")
    if len(entries) != 1 or len(fields) != 3 or name.decode("utf-8", "replace") != path \
            or fields[1] != "blob" or fields[0] != "100644":
        raise Fault(f"{path} is not a regular file")
    blob = _git_at(site, "cat-file", "blob", fields[2])
    if blob.returncode:
        raise Unknown(f"the object for {path} cannot be read")
    return blob.stdout


def _published(site, tip):
    """The current pointer, validated whole with its bundle; None if nothing is published yet."""
    raw = _read(site, tip, "index/current.json")
    if raw is None:
        return None
    try:
        cur = _pointer(raw)
    except _Bad as e:
        raise Fault(f"integrity: index/current.json: {e}")
    base = f"index/b/{cur['digest']}/"
    ib, mb = _read(site, tip, base + "index.json"), _read(site, tip, base + "manifest.json")
    if ib is None or mb is None:
        missing = " and ".join(n for n, v in (("index.json", ib), ("manifest.json", mb)) if v is None)
        raise Fault(f"integrity: the published bundle {cur['digest'][:12]} is incomplete ({missing} missing)")
    if sha256(ib + b"\n" + mb) != cur["digest"]:
        raise Fault(f"integrity: the published bundle {cur['digest'][:12]} does not have its digest")
    try:
        man = _bundle_files(ib, mb)
    except _Bad as e:
        raise Fault(f"integrity: the published bundle: {e}")
    if (man["S"], man["L"]) != (cur["S"], cur["L"]):
        raise Fault("integrity: the pointer and its manifest name different inputs")
    return cur


def _not_regressing(old, new, ancestry):
    """componentwise: each of S and L equal to or a descendant of the published one. Only the bool
    True counts as descent; any other answer to a question that decides the order is unknown."""
    def rel(kind, a, b):
        if a == b:
            return True
        r = ancestry(kind, a, b)
        return r if type(r) is bool else None
    fs, fl = rel("S", old["S"], new["S"]), rel("L", old["L"], new["L"])
    if fs is True and fl is True:
        return "forward"
    bs, bl = rel("S", new["S"], old["S"]), rel("L", new["L"], old["L"])
    if None in (fs, fl, bs, bl):
        return "unknown"
    if bs and bl:
        return "older"
    return "incomparable"


def _commit_and_push(site, remote, branch, tip, files, message):
    """One commit on top of `tip` holding `files` (path -> bytes) added to tip's tree; pushed as an exact
    CAS (--force-with-lease naming `tip`, or absent for a bootstrap), never an unconditional force."""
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
    # An exact CAS: the commit's parent is `tip`, and the remote must still hold exactly `tip`
    # ("absent" for a bootstrap), whatever happened to it after the read.
    lease = f"--force-with-lease=refs/heads/{branch}:{tip or ''}"
    p = subprocess.run(["git", "-C", str(site), "push", "-q", "--no-verify", lease, remote,
                        f"{commit}:refs/heads/{branch}"], capture_output=True)
    return commit if p.returncode == 0 else None


def publish(site, remote, branch, bundle, ancestry, retries=5, bootstrap=False):
    """CAS-publish `bundle` and move the pointer. Returns {"result": "published" | "idempotent" |
    "rejected-older" | "rejected-incomparable" | "unknown" | "no-branch" | "retry-budget-exhausted",
    ...}; raises Fault on a damaged publication. A missing branch is created only with bootstrap=True."""
    if bootstrap is not True and bootstrap is not False:
        raise Fault(f"bootstrap must be True or False, not {bootstrap!r} (I5: never chosen by truthiness)")
    check_bundle(bundle)
    for attempt in range(1, retries + 1):
        state, tip = _tip(site, remote, branch)
        if state == "unknown":
            return {"result": "unknown", "why": tip, "attempts": attempt}
        if state == "missing" and not bootstrap:
            return {"result": "no-branch", "attempts": attempt}
        cur = _published(site, tip) if tip else None
        base = f"index/b/{bundle['digest']}/"
        files = {base + "index.json": bundle["index"], base + "manifest.json": bundle["manifest"]}
        for path, data in files.items():
            have = _read(site, tip, path) if tip else None
            if have is not None and have != data:
                raise Fault(f"{path} exists with other bytes: bundles are immutable")
        if cur is not None:
            if cur["S"] == bundle["S"] and cur["L"] == bundle["L"]:
                if cur["digest"] != bundle["digest"]:
                    raise Fault("determinism fault: the same (S, L) built a different bundle")
                return {"result": "idempotent", "generation": cur["generation"], "attempts": attempt}
            order = _not_regressing(cur, bundle, ancestry)
            if order == "unknown":
                return {"result": "unknown", "why": "the order of the vectors is unknown", "attempts": attempt}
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
    """CAS the observation signal. `obs` has the observation shape (see SHAPES); a malformed one is a
    Fault. It advances only if (S, L) does not go back and the time is later: a stale success never
    overwrites a newer failure. An unknown tip observes nothing; a missing branch is "no-branch"."""
    try:
        check_observation(obs)
    except _Bad as e:
        raise Fault(f"the observation to write is malformed: {e}")
    for attempt in range(1, retries + 1):
        state, tip = _tip(site, remote, branch)
        if state == "unknown":
            return {"result": "unknown", "why": tip, "attempts": attempt}
        if state == "missing":
            return {"result": "no-branch", "attempts": attempt}
        _published(site, tip)
        raw = _read(site, tip, "index/observed.json")
        cur = None
        if raw is not None:
            try:
                cur = _observation(raw)
            except _Bad as e:
                raise Fault(f"integrity: index/observed.json: {e}")
        if cur is not None:
            order = _not_regressing(cur, obs, ancestry)
            if order == "unknown":
                return {"result": "unknown", "why": "the order of the vectors is unknown", "attempts": attempt}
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
        cur = _pointer(files["index/current.json"])
        base = f"index/b/{cur['digest']}/"
        ib, mb = files[base + "index.json"], files[base + "manifest.json"]
        if not isinstance(ib, bytes) or sha256(ib + b"\n" + mb) != cur["digest"]:
            return {"state": "unknown", "why": "the bundle's bytes do not have its digest"}
        man = _bundle_files(ib, mb)
        if (man["S"], man["L"]) != (cur["S"], cur["L"]):
            return {"state": "unknown", "why": "the pointer and the manifest name different inputs"}
    except KeyError:
        return {"state": "unknown", "why": "a reference is missing"}
    except (_Bad, TypeError) as e:
        return {"state": "unknown", "why": f"a reference is malformed: {e}"}
    unknown = {"state": "as-of-bundle", "line": "as of the bundle; currentness unknown", "digest": cur["digest"]}
    if "index/observed.json" not in files:
        return unknown
    try:
        obs = _observation(files["index/observed.json"])
    except _Bad:
        return dict(unknown, why="the observation signal is malformed")
    if (obs["bundle"], obs["S"], obs["L"], obs["derived"]) != (cur["digest"], man["S"], man["L"], man["derived"]):
        return dict(unknown, why="the observation names other inputs")
    if obs["result"] == "match" and fresh(obs["at"], now, bound):
        return {"state": "as-of", "line": f"as of {obs['at']}, inputs match", "digest": cur["digest"]}
    return unknown
