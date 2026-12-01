#!/usr/bin/env python3
"""The research index (scripts/research_index.py): the ledger reader, bundles and CAS publication.

    python3 -I tests/test_research_index.py

On real, hermetic Git fixtures (tests/hermetic_git.py):
  1. The reader accepts an honest ledger from its pinned genesis, across a full segment into the
     next, and refuses (a Fault, an integrity freeze) a fast-forward commit that edits an old
     line, a deleted or renamed segment, a mode change, a file outside segments/, a segment
     added out of order or before the last is full, more than 1,000 lines, no final LF, a seq
     gap, a broken prev chain, non-canonical JSON, an unknown schema or type, and a genesis that
     does not match its anchor. A shallow history or an unknown tip is Unknown. Any recovery
     entry in the anchor is refused as unsupported.
  2. A bundle's bytes are deterministic and hold no clock.
  3. Publication by CAS: the first publish, an idempotent retry, a determinism fault, an older and
     an incomparable vector rejected, an immutable bundle path, and two simultaneous publishers
     (the loser re-reads and retries, and never goes backwards).
  4. The observation signal: failures and successes in either order; a stale success never
     overwrites a newer failure; incomparable vectors are refused.
  5. The site's reader: "as of <observation>, inputs match" only for a fresh, matching signal;
     a stale or missing signal, or one naming another bundle, gives "currentness unknown"; a
     broken reference gives unknown. A fresh rebuild after fast-forward tampering of the ledger
     refuses to publish.
  6. Statically: no ledger write path, the only push an exact CAS (--force-with-lease naming the
     observed tip), no GitHub API, no merge and no workflow wiring. It is NOT network-free: it runs
     git fetch, ls-remote and push against the site-data remote it is given.
  7. REVIEW196 I1: the whole observation identity (bundle, S, L, every derived identifier), each
     component varied on its own against a positive control; malformed signals and pointers of
     every kind give unknown, never an exception.
  8. REVIEW196 I2: the tip is observed, missing or unknown: a cached ref, no cached ref, a missing
     branch (bootstrap only when asked), an outage and the retry after it, for publish and observe;
     an absent path, an unreadable object and a non-file told apart.
  9. REVIEW196 I3: each missing or altered bundle component, a malformed or dangling pointer: an
     integrity fault, never an idempotent success.
 10. Boundary: unknown or non-boolean ancestry is never descent; a remote rewound after the read
     refuses the push (exact CAS); the anchor's identifiers are matched whole.
"""

import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
import hermetic_git  # noqa: E402

hermetic_git.isolate("qpcp-research-index-")
fails = 0


def check(desc, okay, detail=""):
    global fails
    fails += not okay
    print(f"  {'ok  ' if okay else 'FAIL'}  {desc}" + ("" if okay else f": {str(detail)[:500]}"))


spec = importlib.util.spec_from_file_location("research_index", ROOT / "scripts" / "research_index.py")
ix = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ix)
TYPES = {"note", "charge"}


def g(d, *a, data=None):
    p = subprocess.run(["git", "-C", str(d), *a], input=data, capture_output=True)
    if p.returncode:
        raise RuntimeError(p.stderr.decode()[:300])
    return p.stdout.decode().strip()


class Ledger:
    def __init__(self):
        self.d = Path(tempfile.mkdtemp())
        g(self.d, "init", "-q", "-b", "ledger")
        genesis = b'{"ledger":"test"}\n'
        (self.d / "GENESIS.json").write_bytes(genesis)
        g(self.d, "add", "-A")
        g(self.d, "commit", "-q", "-m", "genesis")
        self.genesis = g(self.d, "rev-parse", "HEAD")
        self.anchor = {"repository_id": 1, "genesis_commit": self.genesis, "genesis_digest": ix.sha256(genesis), "recovery": []}
        self.prev, self.seq, self.lines = self.anchor["genesis_digest"], 0, {}
        # GENESIS.json stays, untouched: any later transition that touches it is refused.

    def line(self, typ="note", **body):
        self.seq += 1
        b = ix.canonical({"seq": self.seq, "prev": self.prev, "schema": ix.SCHEMA, "type": typ, "body": body})
        self.prev = ix.sha256(b)
        return b

    def append(self, n=1, typ="note"):
        for _ in range(n):
            num = (self.seq // ix.MAX_LINES) + 1
            self.lines.setdefault(num, b"")
            self.lines[num] += self.line(typ, k=self.seq) + b"\n"
        for num, data in self.lines.items():
            p = self.d / "segments" / f"{num:06d}.ndjson"
            p.parent.mkdir(exist_ok=True)
            p.write_bytes(data)
        return self.commit("append")

    def commit(self, msg):
        g(self.d, "add", "-A")
        g(self.d, "commit", "-q", "--allow-empty", "-m", msg)
        return g(self.d, "rev-parse", "HEAD")

    def verify(self, tip=None, anchor=None):
        return ix.verify_ledger(self.d, tip or g(self.d, "rev-parse", "HEAD"), anchor or self.anchor, TYPES)


def expect(desc, f, exc):
    try:
        f()
        check(desc, False, "accepted")
    except exc:
        check(desc, True)
    except Exception as e:
        check(desc, False, repr(e))


def test_reader():
    L = Ledger()
    L.append(3)
    r = L.verify()
    check("1. an honest ledger from its pinned genesis verifies", r["seq"] == 3 and len(r["events"]) == 3, r["seq"])
    L.append(ix.MAX_LINES - 3 + 2)
    r = L.verify()
    check("1. ... across a full segment into the next", r["seq"] == ix.MAX_LINES + 2
          and (L.d / "segments" / "000002.ndjson").exists(), r["seq"])

    def tamper(f, what, exc=ix.Fault):
        L = Ledger()
        L.append(3)
        f(L)
        expect(f"1. refused: {what}", lambda: L.verify(), exc)

    def edit_old(L):
        p = L.d / "segments" / "000001.ndjson"
        p.write_bytes(p.read_bytes().replace(b'"k":0', b'"k":9', 1))
        L.commit("a fast-forward commit that edits an old line")
    tamper(edit_old, "a linear fast-forward commit editing an old line")

    def delete(L):
        (L.d / "segments" / "000001.ndjson").unlink()
        L.commit("delete")
    tamper(delete, "a deleted segment")

    def rename(L):
        os.rename(L.d / "segments" / "000001.ndjson", L.d / "segments" / "000009.ndjson")
        L.commit("rename")
    tamper(rename, "a renamed segment")

    def mode(L):
        os.chmod(L.d / "segments" / "000001.ndjson", 0o755)
        L.commit("mode")
    tamper(mode, "a mode change")

    def genesis_edit(L):
        (L.d / "GENESIS.json").write_bytes(b'{"ledger":"other"}\n')
        L.commit("genesis edited")
    tamper(genesis_edit, "a later commit that edits GENESIS.json")

    def outside(L):
        (L.d / "README").write_text("x\n")
        L.commit("outside")
    tamper(outside, "a file outside segments/")

    def out_of_order(L):
        (L.d / "segments" / "000003.ndjson").write_bytes(L.line() + b"\n")
        L.commit("out of order")
    tamper(out_of_order, "a segment added out of order")

    def early(L):
        (L.d / "segments" / "000002.ndjson").write_bytes(L.line() + b"\n")
        L.commit("early")
    tamper(early, "a new segment before the last is full")

    def no_lf(L):
        p = L.d / "segments" / "000001.ndjson"
        p.write_bytes(p.read_bytes() + L.line())
        L.commit("no LF")
    tamper(no_lf, "no final LF")

    def gap(L):
        L.seq += 1
        p = L.d / "segments" / "000001.ndjson"
        p.write_bytes(p.read_bytes() + L.line() + b"\n")
        L.commit("gap")
    tamper(gap, "a seq gap")

    def badprev(L):
        L.prev = "0" * 64
        p = L.d / "segments" / "000001.ndjson"
        p.write_bytes(p.read_bytes() + L.line() + b"\n")
        L.commit("bad prev")
    tamper(badprev, "a broken prev chain")

    def noncanon(L):
        L.seq += 1
        b = json.dumps({"seq": L.seq, "prev": L.prev, "schema": ix.SCHEMA, "type": "note", "body": {}}, indent=1).replace("\n", "").encode()
        p = L.d / "segments" / "000001.ndjson"
        p.write_bytes(p.read_bytes() + b + b"\n")
        L.commit("noncanonical")
    tamper(noncanon, "non-canonical JSON")

    def schema(L):
        L.seq += 1
        b = ix.canonical({"seq": L.seq, "prev": L.prev, "schema": "qpcp-ledger/2", "type": "note", "body": {}})
        p = L.d / "segments" / "000001.ndjson"
        p.write_bytes(p.read_bytes() + b + b"\n")
        L.commit("schema")
    tamper(schema, "an unknown schema")

    def unknown_type(L):
        p = L.d / "segments" / "000001.ndjson"
        p.write_bytes(p.read_bytes() + L.line("grant-everything") + b"\n")
        L.commit("type")
    tamper(unknown_type, "an unknown event type")

    def too_many(L):
        p = L.d / "segments" / "000001.ndjson"
        p.write_bytes(p.read_bytes() + b"".join(L.line() + b"\n" for _ in range(ix.MAX_LINES)))
        L.commit("too many")
    tamper(too_many, "more than 1,000 lines in a segment")

    L = Ledger()
    L.append(2)
    expect("1. refused: a genesis that does not match its anchor's digest",
           lambda: L.verify(anchor=dict(L.anchor, genesis_digest="1" * 64)), ix.Fault)
    expect("1. refused as unsupported: an anchor with a recovery entry (restore)",
           lambda: L.verify(anchor=dict(L.anchor, recovery=[{"restore": "x"}])), ix.Fault)
    try:
        L.verify(anchor=dict(L.anchor, recovery=[{"regenesis": "y"}]))
    except ix.Fault as e:
        check("1. ... the refusal says recovery is unsupported", "unsupported recovery state" in str(e), str(e))
    expect("1. unknown: a tip that is not in the repository", lambda: L.verify(tip="1" * 40), ix.Unknown)
    shallow = Path(tempfile.mkdtemp()) / "s"
    subprocess.run(["git", "clone", "-q", "--depth", "1", "--branch", "ledger", f"file://{L.d}", str(shallow)], capture_output=True)
    expect("1. unknown: a shallow history", lambda: ix.verify_ledger(shallow, g(shallow, "rev-parse", "HEAD"), L.anchor, TYPES),
           ix.Unknown)


def test_bundle():
    S, Lc = "a" * 40, "b" * 40
    b1 = ix.build_bundle({"states": {"x": 1}}, {"S": S, "L": Lc, "derived": {"policy": "c" * 40}})
    b2 = ix.build_bundle({"states": {"x": 1}}, {"derived": {"policy": "c" * 40}, "L": Lc, "S": S})
    check("2. the same inputs give the same bytes and digest, whatever the key order", b1 == b2)
    expect("2. a manifest with a clock is refused", lambda: ix.build_bundle({}, {"S": S, "L": Lc, "built_at": 1}), ix.Fault)


class Site:
    """A bare site-data remote and publisher clones."""

    def __init__(self):
        self.base = Path(tempfile.mkdtemp())
        self.remote = self.base / "remote.git"
        subprocess.run(["git", "init", "-q", "--bare", str(self.remote)], check=True)

    def clone(self, name):
        d = self.base / name
        subprocess.run(["git", "init", "-q", str(d)], check=True)
        return d

    def files(self, branch="site-data"):
        tip = g(self.remote, "rev-parse", branch)
        names = g(self.remote, "ls-tree", "-r", "--name-only", tip).splitlines()
        return {n: subprocess.run(["git", "-C", str(self.remote), "show", f"{tip}:{n}"], capture_output=True).stdout for n in names}


# A total order for S and L in these tests: commit "ancestry" is the integer order of their hex.
def anc(kind, a, b):
    return int(a, 16) < int(b, 16)


def H(n):
    return "%040x" % n


DER = {"policy": "c" * 40, "form": "d" * 64}


def bundle(v, s, l, derived=None):
    return ix.build_bundle({"v": v}, {"S": H(s), "L": H(l), "derived": dict(DER if derived is None else derived)})


def obs(b, at, result="match", s=1, l=1, derived=None, **over):
    o = {"schema": ix.OBSERVATION_SCHEMA, "S": H(s), "L": H(l), "derived": dict(DER if derived is None else derived),
         "at": at, "result": result, "bundle": b["digest"]}
    o.update(over)
    return o


def test_publish():
    site = Site()
    p1, p2 = site.clone("p1"), site.clone("p2")
    b = bundle(1, 1, 1)
    r = ix.publish(p1, str(site.remote), "site-data", b, anc)
    check("3. the first publish without an explicit bootstrap: refused (the branch is missing)", r["result"] == "no-branch", r)
    r = ix.publish(p1, str(site.remote), "site-data", b, anc, bootstrap=True)
    check("3. the first publish: generation 1", r["result"] == "published" and r["generation"] == 1, r)
    r = ix.publish(p2, str(site.remote), "site-data", b, anc)
    check("3. the same (S, L) and bytes again: an idempotent retry", r["result"] == "idempotent", r)
    other = bundle(2, 1, 1)
    expect("3. the same (S, L) with other bytes: a determinism fault",
           lambda: ix.publish(p2, str(site.remote), "site-data", other, anc), ix.Fault)
    b3 = bundle(3, 3, 3)
    r = ix.publish(p1, str(site.remote), "site-data", b3, anc)
    check("3. a newer vector: generation 2", r["result"] == "published" and r["generation"] == 2, r)
    r = ix.publish(p2, str(site.remote), "site-data", bundle(2, 2, 2), anc)
    check("3. a delayed job with an older vector never replaces the newer pointer", r["result"] == "rejected-older", r)
    r = ix.publish(p2, str(site.remote), "site-data", bundle(4, 4, 2), anc)
    check("3. an incomparable vector (S newer, L older) is rejected", r["result"] == "rejected-incomparable", r)
    cur = json.loads(site.files()["index/current.json"])
    check("3. the pointer is still generation 2 at (3, 3)", cur["generation"] == 2 and cur["S"] == H(3), cur)

    # Simultaneous publishers: p2 prepares on the old tip, p1 pushes first; p2's push is refused, it re-reads.
    real_tip = ix._tip
    calls = {"n": 0}
    stale = real_tip(p2, str(site.remote), "site-data")
    assert stale[0] == "observed"

    def racing(site_, remote, branch):
        calls["n"] += 1
        if calls["n"] == 1:
            ix.publish(p1, str(site.remote), "site-data", bundle(5, 5, 5), anc)
            real_tip(site_, remote, branch)
            return stale                                   # p2 still believes the old tip
        return real_tip(site_, remote, branch)
    ix._tip = racing
    try:
        r = ix.publish(p2, str(site.remote), "site-data", bundle(6, 6, 6), anc)
    finally:
        ix._tip = real_tip
    cur = json.loads(site.files()["index/current.json"])
    check("3. two simultaneous publishers: the loser's push is refused (no force), it re-reads, revalidates and "
          "publishes on top", r["result"] == "published" and r["attempts"] == 2 and cur["generation"] == 4 and cur["S"] == H(6), (r, cur))
    tip = g(site.remote, "rev-parse", "site-data")
    path = f"index/b/{b3['digest']}/index.json"
    check("3. bundles stay at their digest paths", path in site.files())
    # An immutable bundle path holding other bytes (written behind the publisher's back) is a fault.
    q = site.clone("q")
    subprocess.run(["git", "-C", str(q), "fetch", "-q", str(site.remote), "site-data"], check=True)
    subprocess.run(["git", "-C", str(q), "checkout", "-q", "FETCH_HEAD"], check=True)
    b7 = bundle(7, 7, 7)
    f = q / f"index/b/{b7['digest']}/index.json"
    f.parent.mkdir(parents=True)
    f.write_bytes(b"tampered")
    g(q, "add", "-A")
    g(q, "commit", "-q", "-m", "tamper")
    g(q, "push", "-q", str(site.remote), "HEAD:refs/heads/site-data")
    expect("3. a bundle path that already holds other bytes is a fault (bundles are immutable)",
           lambda: ix.publish(p1, str(site.remote), "site-data", b7, anc), ix.Fault)
    _ = tip


def test_observe():
    site = Site()
    p = site.clone("p")
    b = bundle(1, 1, 1)
    ix.publish(p, str(site.remote), "site-data", b, anc, bootstrap=True)
    o = lambda at, result, s=1, l=1: obs(b, at, result, s, l)
    check("4. a first observation", ix.observe(p, str(site.remote), "site-data", o(100, "match"), anc)["result"] == "observed")
    check("4. a newer failure replaces it", ix.observe(p, str(site.remote), "site-data", o(200, "failed"), anc)["result"] == "observed")
    r = ix.observe(p, str(site.remote), "site-data", o(150, "match"), anc)
    check("4. a stale success (older time) never overwrites the newer failure",
          r["result"] == "not-newer" and json.loads(site.files()["index/observed.json"])["result"] == "failed", r)
    check("4. failures and successes in the other order: a later success replaces a failure",
          ix.observe(p, str(site.remote), "site-data", o(300, "match"), anc)["result"] == "observed")
    r = ix.observe(p, str(site.remote), "site-data", o(400, "match", s=2, l=0), anc)
    check("4. an incomparable vector is refused", r["result"] == "not-newer", r)


def test_site_reader():
    site = Site()
    p = site.clone("p")
    b = bundle(1, 1, 1)
    ix.publish(p, str(site.remote), "site-data", b, anc, bootstrap=True)
    files = site.files()
    check("5. no signal: currentness unknown", ix.read_published(files, now=1000)["state"] == "as-of-bundle")
    ix.observe(p, str(site.remote), "site-data", obs(b, 1000), anc)
    files = site.files()
    check("5. a fresh matching signal: 'as of <observation>, inputs match'",
          ix.read_published(files, now=1500)["line"] == "as of 1000, inputs match")
    check("5. a stale signal (older than the bound): currentness unknown",
          ix.read_published(files, now=1000 + 7201)["state"] == "as-of-bundle")
    bad = dict(files, **{"index/observed.json": files["index/observed.json"].replace(b["digest"].encode(), b"0" * 64)})
    check("5. a signal naming another bundle: currentness unknown", ix.read_published(bad, now=1500)["state"] == "as-of-bundle")
    broken = dict(files)
    broken[f"index/b/{b['digest']}/index.json"] = b"{}"
    check("5. a bundle whose bytes do not have its digest: unknown", ix.read_published(broken, now=1500)["state"] == "unknown")
    gone = {k: v for k, v in files.items() if not k.endswith("manifest.json")}
    check("5. a missing reference: unknown", ix.read_published(gone, now=1500)["state"] == "unknown")
    check("5. the reader never says current or live",
          all(w not in json.dumps(ix.read_published(files, now=1500)) for w in ("current\"", "live")))
    # A fresh rebuild after fast-forward tampering of the ledger refuses to publish.
    L = Ledger()
    L.append(3)
    pth = L.d / "segments" / "000001.ndjson"
    pth.write_bytes(pth.read_bytes().replace(b'"k":1', b'"k":7', 1))
    tip = L.commit("tamper")
    try:
        ix.verify_ledger(L.d, tip, L.anchor, TYPES)
        check("5. a fresh rebuild after fast-forward tampering: the reader freezes, nothing is published", False, "verified")
    except ix.Fault:
        check("5. a fresh rebuild after fast-forward tampering: the reader freezes, nothing is published", True)


def published_site():
    """A site with bundle b published (generation 1) and a fresh matching observation at 1000."""
    site = Site()
    p = site.clone("p")
    b = bundle(1, 1, 1)
    ix.publish(p, str(site.remote), "site-data", b, anc, bootstrap=True)
    ix.observe(p, str(site.remote), "site-data", obs(b, 1000), anc)
    return site, p, b


def test_identity():
    """REVIEW196 I1: the whole observation identity, each component on its own, with a positive control."""
    site, p, b = published_site()
    files = site.files()
    r = ix.read_published(files, 1500)
    check("7. I1 positive control: a fresh signal with the whole identity matches", r["state"] == "as-of", r)
    reordered = dict(files, **{"index/observed.json": json.dumps(dict(reversed(list(obs(b, 1000).items())))).encode()})
    check("7. I1 positive control: the same identity in another key order still matches",
          ix.read_published(reordered, 1500)["state"] == "as-of")
    variants = {
        "a derived identifier with another value (policy)": obs(b, 1000, derived=dict(DER, policy="e" * 40)),
        "a derived identifier with another value (form)": obs(b, 1000, derived=dict(DER, form="f" * 64)),
        "a derived identifier missing": obs(b, 1000, derived={"policy": DER["policy"]}),
        "an extra derived identifier": obs(b, 1000, derived=dict(DER, extra="a" * 40)),
        "no derived identifiers": obs(b, 1000, derived={}),
        "another S": obs(b, 1000, s=2),
        "another L": obs(b, 1000, l=2),
        "another bundle digest": obs(b, 1000, bundle="0" * 64),
        "a failed result": obs(b, 1000, result="failed"),
    }
    for what, o in variants.items():
        r = ix.read_published(dict(files, **{"index/observed.json": ix.canonical(o)}), 1500)
        check(f"7. I1 {what}: currentness unknown", r["state"] == "as-of-bundle", r)
    bad = obs(b, 1000)
    del bad["derived"]
    shapes = {"no derived field": ix.canonical(bad)}
    for k in ("schema", "S", "L", "at", "result", "bundle"):
        o = obs(b, 1000)
        del o[k]
        shapes[f"no {k} field"] = ix.canonical(o)
    shapes.update({
        "another schema": ix.canonical(obs(b, 1000, schema="qpcp-index-observation/2")),
        "an extra field": ix.canonical(dict(obs(b, 1000), extra=1)),
        "a boolean time": ix.canonical(dict(obs(b, 1000), at=True)),
        "a string time": ix.canonical(dict(obs(b, 1000), at="1000")),
        "a negative time": ix.canonical(dict(obs(b, 1000), at=-1)),
        "an S that only contains a commit id": ix.canonical(obs(b, 1000, S=H(1) + "\n")),
        "a derived value that is not a full id": ix.canonical(obs(b, 1000, derived=dict(DER, policy="c" * 39))),
        "the JSON [1]": b"[1]", "the JSON 1": b"1", 'the JSON "bad"': b'"bad"', "the JSON null": b"null",
        "not UTF-8": b"\xff\xfe", "a repeated key": ix.canonical(obs(b, 1000))[:-1] + b',"at":1000}',
        "a NaN time": ix.canonical(obs(b, 1000)).replace(b'"at":1000', b'"at":NaN'),
        "an Infinity time": ix.canonical(obs(b, 1000)).replace(b'"at":1000', b'"at":Infinity'),
    })
    for what, raw in shapes.items():
        try:
            r = ix.read_published(dict(files, **{"index/observed.json": raw}), 1500)
            check(f"7. I1 a malformed signal ({what}): currentness unknown, no exception", r["state"] == "as-of-bundle", r)
        except Exception as e:
            check(f"7. I1 a malformed signal ({what}): currentness unknown, no exception", False, repr(e))
    ptr = files["index/current.json"]
    for what, raw in {"the JSON [1]": b"[1]", "a boolean generation": ptr.replace(b'"generation":1', b'"generation":true'),
                      "a repeated key": ptr.rstrip(b"\n")[:-1] + b',"generation":1}', "an extra field":
                      ptr.rstrip(b"\n")[:-1] + b',"x":1}'}.items():
        try:
            r = ix.read_published(dict(files, **{"index/current.json": raw}), 1500)
            check(f"7. I1 a malformed pointer ({what}): unknown", r["state"] == "unknown", r)
        except Exception as e:
            check(f"7. I1 a malformed pointer ({what}): unknown", False, repr(e))
    bad = obs(b, 2000)
    del bad["derived"]
    expect("7. I1 observe() refuses to write a signal without the whole identity",
           lambda: ix.observe(p, str(site.remote), "site-data", bad, anc), ix.Fault)
    expect("7. I1 a manifest without derived identifiers is refused",
           lambda: ix.build_bundle({}, {"S": H(1), "L": H(1)}), ix.Fault)


def test_tip():
    """REVIEW196 I2: a failed refresh is never a cached success; the tip is observed, missing or unknown."""
    site = Site()
    p = site.clone("p")
    b = bundle(1, 1, 1)
    r = ix.publish(p, str(site.remote), "site-data", b, anc)
    check("8. I2 a missing branch without bootstrap: publish refused as no-branch", r["result"] == "no-branch", r)
    r = ix.observe(p, str(site.remote), "site-data", obs(b, 100), anc)
    check("8. I2 a missing branch: observe refused as no-branch", r["result"] == "no-branch", r)
    r = ix.publish(p, str(site.remote), "site-data", b, anc, bootstrap=True)
    check("8. I2 an explicit bootstrap creates it: generation 1", r["result"] == "published" and r["generation"] == 1, r)
    ix.publish(p, str(site.remote), "site-data", b, anc)                    # p now has a cached ref at generation 1
    p2 = site.clone("p2")
    ix.publish(p2, str(site.remote), "site-data", bundle(2, 2, 2), anc)
    r = ix.publish(p, str(site.remote), "site-data", b, anc)
    check("8. I2 a cached ref behind the remote is never used: the old vector is rejected-older, not idempotent",
          r["result"] == "rejected-older", r)
    offline = site.base / "offline.git"
    site.remote.rename(offline)
    r = ix.publish(p, str(site.remote), "site-data", b, anc)
    check("8. I2 an outage with a cached ref (the review's case): publish is unknown, not idempotent",
          r["result"] == "unknown", r)
    r = ix.observe(p, str(site.remote), "site-data", obs(b, 300), anc)
    check("8. I2 an outage with a cached ref: observe is unknown", r["result"] == "unknown", r)
    p3 = site.clone("p3")
    r = ix.publish(p3, str(site.remote), "site-data", b, anc, bootstrap=True)
    check("8. I2 an outage with no cached ref: unknown, never a bootstrap of a branch that cannot be read",
          r["result"] == "unknown", r)
    check("8. I2 an outage: the remote's state is not reported as missing",
          ix._tip(p3, str(site.remote), "site-data")[0] == "unknown")
    offline.rename(site.remote)
    r = ix.publish(p, str(site.remote), "site-data", bundle(3, 3, 3), anc)
    check("8. I2 recovery after the outage: a retry reads the real tip and publishes on top (generation 3)",
          r["result"] == "published" and r["generation"] == 3, r)
    r = ix.observe(p, str(site.remote), "site-data", obs(bundle(3, 3, 3), 400, s=3, l=3), anc)
    check("8. I2 recovery after the outage: observe works again", r["result"] == "observed", r)
    nowhere = site.base / "never.git"
    check("8. I2 a remote that does not exist is unknown, not a missing branch",
          ix._tip(p, str(nowhere), "site-data")[0] == "unknown")
    # _read: an absent path, an unreadable object and a path that is not a regular file are told apart.
    q = site.clone("q")
    blob = g(q, "hash-object", "-w", "--stdin", data=b"x")
    sub = g(q, "mktree", data=f"100644 blob {blob}\tf\n".encode())
    tree = g(q, "mktree", "--missing", data=(f"100644 blob {'1' * 40}\tgone.json\n040000 tree {sub}\tdir\n"
                                            f"100644 blob {blob}\tok.json\n").encode())
    c = g(q, "commit-tree", tree, "-m", "t")
    check("8. I2 _read: a present regular file is read", ix._read(q, c, "ok.json") == b"x")
    check("8. I2 _read: an absent path is None", ix._read(q, c, "absent.json") is None)
    expect("8. I2 _read: an object that cannot be read is Unknown, not absent", lambda: ix._read(q, c, "gone.json"), ix.Unknown)
    expect("8. I2 _read: a directory is not a regular file", lambda: ix._read(q, c, "dir"), ix.Fault)


def damaged(edit):
    """A valid publication, then a later site-data commit that damages it (the review's I3 procedure)."""
    site, p, b = published_site()
    w = site.clone("w")
    g(w, "fetch", "-q", str(site.remote), "site-data")
    g(w, "checkout", "-q", "FETCH_HEAD")
    edit(w, b)
    g(w, "add", "-A")
    g(w, "commit", "-q", "--allow-empty", "-m", "damage")
    g(w, "push", "-q", str(site.remote), "HEAD:refs/heads/site-data")
    return site, p, b


def test_integrity():
    """REVIEW196 I3: the whole referenced bundle is validated before any result."""
    base = lambda b: Path(f"index/b/{b['digest']}")

    def rm(*names):
        return lambda w, b: [(w / base(b) / n).unlink() for n in names]

    def put(path, data):
        return lambda w, b: (w / (path(b) if callable(path) else path)).write_bytes(data)
    cases = {
        "index.json removed": rm("index.json"),
        "manifest.json removed": rm("manifest.json"),
        "both removed": rm("index.json", "manifest.json"),
        "index.json with other bytes": put(lambda b: base(b) / "index.json", b'{"v":9}'),
        "manifest.json with other bytes": put(lambda b: base(b) / "manifest.json", b"{}"),
        "a malformed pointer": put("index/current.json", b"[1]\n"),
        "a pointer naming a digest with no bundle": put("index/current.json", ix.canonical(
            {"digest": "0" * 64, "S": H(1), "L": H(1), "generation": 1}) + b"\n"),
        "a malformed observation signal": put("index/observed.json", b'"bad"\n'),
    }
    for what, edit in cases.items():
        site, p, b = damaged(edit)
        if what != "a malformed observation signal":
            expect(f"9. I3 {what}: republishing the same bundle is an integrity fault, not idempotent",
                   lambda: ix.publish(p, str(site.remote), "site-data", b, anc), ix.Fault)
            expect(f"9. I3 {what}: publishing a newer bundle is an integrity fault too",
                   lambda: ix.publish(p, str(site.remote), "site-data", bundle(2, 2, 2), anc), ix.Fault)
            r = ix.read_published(site.files(), 1500)
            check(f"9. I3 {what}: the site's reader gives unknown", r["state"] == "unknown", r)
        expect(f"9. I3 {what}: observe is an integrity fault",
               lambda: ix.observe(p, str(site.remote), "site-data", obs(b, 2000), anc), ix.Fault)
    site, p, b = published_site()
    r = ix.publish(p, str(site.remote), "site-data", b, anc)
    check("9. I3 control: the undamaged publication is an idempotent retry", r["result"] == "idempotent", r)


def _raw_bundle(ib, s=1, l=1, derived=None, **over):
    """A caller-made bundle around index bytes `ib`, with a CONSISTENT digest (the review's I4 shape)."""
    mb = ix.canonical({"schema": ix.BUNDLE_SCHEMA, "S": H(s), "L": H(l), "derived": dict(DER if derived is None else derived)})
    b = {"index": ib, "manifest": mb, "digest": ix.sha256(ib + b"\n" + mb), "S": H(s), "L": H(l),
         "derived": dict(DER if derived is None else derived)}
    b.update(over)
    return b


def _branch(site):
    return subprocess.run(["git", "-C", str(site.remote), "rev-parse", "-q", "--verify", "refs/heads/site-data"],
                          capture_output=True, text=True).stdout.strip()


def test_r2():
    """REVIEW196-R2: I4 (the index contents are strict, finite JSON with a defined top-level shape, at
    construction, for caller-supplied bundles and at both reading paths) and I5 (bootstrap is True or
    False, never chosen by truthiness)."""
    nan, inf = float("nan"), float("inf")
    for what, index in [("NaN", {"x": nan}), ("Infinity", {"x": inf}), ("nested -Infinity", {"a": [{"b": -inf}]}),
                        ("a top-level list", [1]), ("a top-level number", 1), ("a top-level string", "bad"),
                        ("a non-string key", {1: 2})]:
        expect(f"10. I4 build_bundle refuses {what}",
               lambda: ix.build_bundle(index, {"S": H(1), "L": H(1), "derived": dict(DER)}), ix.Fault)
    rich = {"states": {"a": [1, 2.5, None, True, "é", {"x": []}]}, "n": 0}
    b = ix.build_bundle(rich, {"S": H(1), "L": H(1), "derived": dict(DER)})
    site = Site()
    p = site.clone("p")
    r = ix.publish(p, str(site.remote), "site-data", b, anc, bootstrap=True)
    ix.observe(p, str(site.remote), "site-data", obs(b, 1000), anc)
    rd = ix.read_published(site.files(), 1500)
    check("10. I4 control: an object with arbitrary nested finite values publishes and reads as a match",
          r["result"] == "published" and rd["state"] == "as-of", (r, rd))

    # caller-supplied bundles: the digest is consistent with the bytes, the payload is not valid
    for what, bb in [("NaN index bytes", _raw_bundle(b'{"x":NaN}')),
                     ("Infinity index bytes", _raw_bundle(b'{"x":Infinity}')),
                     ("a top-level list", _raw_bundle(b"[1]")),
                     ("a repeated key", _raw_bundle(b'{"a":1,"a":2}')),
                     ("non-canonical index bytes", _raw_bundle(b'{"b":1, "a":2}')),
                     ("not UTF-8", _raw_bundle(b'{"a":"\xff"}')),
                     ("a digest not of the bytes", dict(_raw_bundle(b'{"a":1}'), digest="0" * 64)),
                     ("S differing from its manifest", dict(_raw_bundle(b'{"a":1}'), S=H(2))),
                     ("derived differing from its manifest", dict(_raw_bundle(b'{"a":1}'), derived={"policy": "e" * 40})),
                     ("an extra field", dict(_raw_bundle(b'{"a":1}'), extra=1)),
                     ("index as text, not bytes", dict(_raw_bundle(b'{"a":1}'), index='{"a":1}'))]:
        s2 = Site()
        q = s2.clone("q")
        expect(f"10. I4 a caller-supplied bundle with {what}: a Fault before anything is pushed",
               lambda: ix.publish(q, str(s2.remote), "site-data", bb, anc, bootstrap=True), ix.Fault)
        check(f"10. I4 ... and the branch was not created ({what})", _branch(s2) == "", _branch(s2))
    good = _raw_bundle(ix.canonical({"a": 1}))
    s3 = Site()
    r = ix.publish(s3.clone("q"), str(s3.remote), "site-data", good, anc, bootstrap=True)
    check("10. I4 control: a well-formed caller-supplied bundle publishes", r["result"] == "published", r)

    # a malformed but digest-consistent bundle planted on the site: both reading paths refuse it
    for what, ib in [("NaN", b'{"x":NaN}'), ("a top-level list", b"[1]"), ("non-canonical", b'{"b":1, "a":2}')]:
        bad = _raw_bundle(ib, 2, 2)

        def plant(w, b, bad=bad):
            d = w / f"index/b/{bad['digest']}"
            d.mkdir(parents=True)
            (d / "index.json").write_bytes(bad["index"])
            (d / "manifest.json").write_bytes(bad["manifest"])
            (w / "index/current.json").write_bytes(ix.canonical(
                {"digest": bad["digest"], "S": H(2), "L": H(2), "generation": 2}) + b"\n")
            (w / "index/observed.json").write_bytes(ix.canonical(obs(bad, 1000, s=2, l=2)) + b"\n")
        site, p, b = damaged(plant)
        rd = ix.read_published(site.files(), 1500)
        check(f"10. I4 a planted digest-consistent {what} index: the site's reader gives unknown, never a match",
              rd["state"] == "unknown", rd)
        expect(f"10. I4 ... republishing over it is an integrity fault, not idempotent",
               lambda: ix.publish(p, str(site.remote), "site-data", bad, anc), ix.Fault)
        expect(f"10. I4 ... publishing a newer bundle over it is an integrity fault",
               lambda: ix.publish(p, str(site.remote), "site-data", bundle(3, 3, 3), anc), ix.Fault)
        expect(f"10. I4 ... observing over it is an integrity fault",
               lambda: ix.observe(p, str(site.remote), "site-data", obs(bad, 2000, s=2, l=2), anc), ix.Fault)

    # I5
    for v in ("false", "true", "", 1, 0, None, [], 1.0):
        s4 = Site()
        expect(f"10. I5 bootstrap={v!r} on a missing branch: refused as malformed",
               lambda: ix.publish(s4.clone("q"), str(s4.remote), "site-data", bundle(1, 1, 1), anc, bootstrap=v),
               ix.Fault)
        check(f"10. I5 ... and no branch was created (bootstrap={v!r})", _branch(s4) == "", _branch(s4))
    s5 = Site()
    r = ix.publish(s5.clone("q"), str(s5.remote), "site-data", bundle(1, 1, 1), anc, bootstrap=False)
    check("10. I5 control: bootstrap=False on a missing branch is no-branch", r["result"] == "no-branch"
          and _branch(s5) == "", r)
    r = ix.publish(s5.clone("q2"), str(s5.remote), "site-data", bundle(1, 1, 1), anc, bootstrap=True)
    check("10. I5 control: bootstrap=True creates it", r["result"] == "published" and _branch(s5) != "", r)
    check("10. the header no longer says 'push without force': the push is an exact CAS",
          "push without force" not in (ROOT / "scripts" / "research_index.py").read_text())


def _raw_bundle_mb(ib, mb):
    """A caller-made bundle with given index AND manifest bytes, digest consistent; S/L from H(1)."""
    return {"index": ib, "manifest": mb, "digest": ix.sha256(ib + b"\n" + mb), "S": H(1), "L": H(1),
            "derived": dict(DER)}


def test_r3():
    """REVIEW196-R3: I6 (non-finite numbers and invalid Unicode are malformed input, never a crash, at
    every boundary) and I7 (stored bundles meet the same canonical-byte rule as supplied ones, the
    manifest included). Every case runs on the supplied-bundle path AND the stored-tree path (both
    the writers' integrity check and the site's reader)."""
    good_mb = ix.canonical({"schema": ix.BUNDLE_SCHEMA, "S": H(1), "L": H(1), "derived": dict(DER)})
    man_obj = {"schema": ix.BUNDLE_SCHEMA, "S": H(1), "L": H(1), "derived": dict(DER)}
    reordered_mb = json.dumps(man_obj, separators=(",", ":"), ensure_ascii=False).encode()  # not sorted
    if reordered_mb == good_mb:
        reordered_mb = json.dumps(dict(reversed(list(man_obj.items()))), separators=(",", ":")).encode()
    cases = [
        ("I6 an index number that decodes to infinity (1e9999)", b'{"x":1e9999}', good_mb),
        ("I6 an index number that decodes to -infinity (-1e9999)", b'{"x":-1e9999}', good_mb),
        ("I6 a nested non-finite number", b'{"a":[{"b":1E400}]}', good_mb),
        ("I6 an escaped lone surrogate in an index value", b'{"x":"\\ud800"}', good_mb),
        ("I6 an escaped lone surrogate in an index key", b'{"\\udfff":1}', good_mb),
        ("I6 a manifest with an escaped lone surrogate", ix.canonical({"a": 1}),
         good_mb.replace(b'"derived":{', b'"derived":{"\\ud800":"' + b"a" * 40 + b'",', 1)),
        ("I7 a manifest with one leading space", ix.canonical({"a": 1}), b" " + good_mb),
        ("I7 a manifest with a trailing newline", ix.canonical({"a": 1}), good_mb + b"\n"),
        ("I7 a manifest with reordered keys", ix.canonical({"a": 1}), reordered_mb),
        ("I7 a manifest with spaces after separators", ix.canonical({"a": 1}),
         json.dumps(man_obj, sort_keys=True, separators=(", ", ": ")).encode()),
    ]
    check("11. the reordered-manifest fixture really is non-canonical", reordered_mb != good_mb)
    for what, ib, mb in cases:
        bb = _raw_bundle_mb(ib, mb)
        # supplied path
        s2 = Site()
        expect(f"11. {what}: a supplied bundle is a Fault before anything is pushed",
               lambda: ix.publish(s2.clone("q"), str(s2.remote), "site-data", bb, anc, bootstrap=True), ix.Fault)
        check(f"11. ... and the branch was not created ({what})", _branch(s2) == "", _branch(s2))
        expect(f"11. {what}: check_bundle is a Fault", lambda: ix.check_bundle(bb), ix.Fault)

        # stored path: plant it, digest-consistent, with a pointer and a matching observation
        def plant(w, b, bad=bb):
            d = w / f"index/b/{bad['digest']}"
            d.mkdir(parents=True)
            (d / "index.json").write_bytes(bad["index"])
            (d / "manifest.json").write_bytes(bad["manifest"])
            (w / "index/current.json").write_bytes(ix.canonical(
                {"digest": bad["digest"], "S": H(1), "L": H(1), "generation": 2}) + b"\n")
            (w / "index/observed.json").write_bytes(ix.canonical(obs(bad, 1000)) + b"\n")
        site, p, b = damaged(plant)
        try:
            rd = ix.read_published(site.files(), 1500)
            check(f"11. {what}: stored, the site's reader gives unknown (never a match, never a crash)",
                  rd["state"] == "unknown", rd)
        except Exception as e:  # a crash is a failure, reported as such
            check(f"11. {what}: stored, the site's reader gives unknown (never a match, never a crash)", False, repr(e))
        expect(f"11. {what}: stored, republishing over it is an integrity Fault",
               lambda: ix.publish(p, str(site.remote), "site-data", bundle(3, 3, 3), anc), ix.Fault)
        expect(f"11. {what}: stored, observing over it is an integrity Fault",
               lambda: ix.observe(p, str(site.remote), "site-data", obs(b, 2000), anc), ix.Fault)
    # controls: legal JSON that is finite and valid Unicode still publishes and reads as a match
    for what, index in [("a large finite number", {"x": 1e308}), ("a valid escaped astral character", {"x": "\U0001F600"}),
                        ("a negative zero and an exponent", {"x": -0.0, "y": 1.5e-300})]:
        b2 = ix.build_bundle(index, {"S": H(1), "L": H(1), "derived": dict(DER)})
        site = Site()
        p = site.clone("p")
        r = ix.publish(p, str(site.remote), "site-data", b2, anc, bootstrap=True)
        ix.observe(p, str(site.remote), "site-data", obs(b2, 1000), anc)
        rd = ix.read_published(site.files(), 1500)
        check(f"11. control: {what} publishes and reads as a match", r["result"] == "published" and rd["state"] == "as-of",
              (r, rd))
    expect("11. build_bundle refuses a lone surrogate key", lambda: ix.build_bundle(
        {"\ud800": 1}, {"S": H(1), "L": H(1), "derived": dict(DER)}), ix.Fault)
    check("11. the error handling is narrow: no bare `except Exception` in the module",
          "except Exception" not in (ROOT / "scripts" / "research_index.py").read_text())


def test_r4():
    """REVIEW196-R4 I8: one timestamp domain (ticks: int seconds, 0..MAX_TICK, not bool, not float),
    one shared validator, one freshness predicate, on every path: incoming observations (observe),
    stored observation bytes (observe's integrity check and the site's reader), observe's comparison
    with the previous signal, and the reader's `now` and `bound`."""
    M = ix.MAX_TICK
    # the predicate itself
    check("12. fresh: an ordinary control (at 1000, now 1500, bound 7200)", ix.fresh(1000, 1500, 7200) is True)
    check("12. fresh: exactly at the bound is fresh; one second beyond is not",
          ix.fresh(1000, 8200, 7200) is True and ix.fresh(1000, 8201, 7200) is False)
    check("12. fresh: a future observation (at > now) is not fresh", ix.fresh(1501, 1500, 7200) is False)
    check("12. fresh: the domain's ends are ticks; one beyond is not",
          ix.fresh(M, M, 0) is True and ix.fresh(0, 0, 0) is True and ix.fresh(M + 1, M + 1, 0) is False)
    bad_values = [("negative", -1), ("a bool", True), ("a float", 1000.0), ("NaN", float("nan")),
                  ("Infinity", float("inf")), ("10**309", 10 ** 309), ("10**400", 10 ** 400),
                  ("MAX_TICK + 1", M + 1), ("None", None), ("a string", "1000")]
    for what, v in bad_values:
        check(f"12. fresh refuses {what} as at, as now and as bound",
              not ix.fresh(v, 1500, 7200) and not ix.fresh(1000, v, 7200) and not ix.fresh(1000, 1500, v))
    check("12. the reviewer's precision case is outside the domain: at 10**308 with now 1e308 is not fresh",
          ix.fresh(10 ** 308, 1e308, 7200) is False)

    # observe(): an incoming observation outside the domain is a Fault and writes nothing
    for what, v in bad_values:
        site, p, b = published_site()
        tip = g(site.remote, "rev-parse", "site-data")
        expect(f"12. observe: an incoming observation with at = {what} is a Fault",
               lambda: ix.observe(p, str(site.remote), "site-data", obs(b, v), anc), ix.Fault)
        check(f"12. ... and nothing was written (at = {what})", g(site.remote, "rev-parse", "site-data") == tip)

    # observe(): the comparison with the previous signal is exact, in ticks
    site, p, b = published_site()     # previous signal at 1000
    r1 = ix.observe(p, str(site.remote), "site-data", obs(b, 999), anc)
    r2 = ix.observe(p, str(site.remote), "site-data", obs(b, 1000), anc)
    r3 = ix.observe(p, str(site.remote), "site-data", obs(b, 1001), anc)
    check("12. observe: earlier and equal times are not newer; one second later is observed",
          (r1["result"], r2["result"], r3["result"]) == ("not-newer", "not-newer", "observed"), (r1, r2, r3))
    r4 = ix.observe(p, str(site.remote), "site-data", obs(b, M), anc)
    check("12. observe: MAX_TICK is a valid later time", r4["result"] == "observed", r4)

    # stored observation bytes outside the domain: the reader gives currentness unknown, observe a Fault
    stored = [("10**309", b"1" + b"0" * 309), ("10**400", b"1" + b"0" * 400), ("a float", b"1000.0"),
              ("an exponent float", b"1e3"), ("negative", b"-1"), ("true", b"true"), ("MAX_TICK + 1", str(M + 1).encode()),
              ("an overflowing float token", b"1e9999")]
    for what, tok in stored:
        site, p, b = published_site()
        o = obs(b, 1000)
        raw = ix.canonical(o).replace(b'"at":1000', b'"at":' + tok) + b"\n"
        assert raw != ix.canonical(o) + b"\n"

        def plant(w, b_, raw=raw):
            (w / "index/observed.json").write_bytes(raw)
        site, p, b = damaged(plant)
        for now in (1500, 1500.0):
            try:
                r = ix.read_published(site.files(), now)
                check(f"12. stored at = {what}, now = {now!r}: the reader gives currentness unknown, never a match",
                      r["state"] == "as-of-bundle", r)
            except Exception as e:  # an escaped exception is a failure of this test, reported as such
                check(f"12. stored at = {what}, now = {now!r}: the reader gives currentness unknown, never a match",
                      False, repr(e))
        expect(f"12. stored at = {what}: observe over it is an integrity Fault",
               lambda: ix.observe(p, str(site.remote), "site-data", obs(b, 2000), anc), ix.Fault)

    # the reader's own now and bound
    site, p, b = published_site()
    files = site.files()
    check("12. reader control: at 1000, now 1500 (int) -> as of 1000, inputs match",
          ix.read_published(files, 1500)["state"] == "as-of")
    check("12. reader: exactly at the bound -> match; one second beyond -> currentness unknown",
          ix.read_published(files, 8200)["state"] == "as-of" and ix.read_published(files, 8201)["state"] == "as-of-bundle")
    check("12. reader: an observation in the future (now 999) -> currentness unknown",
          ix.read_published(files, 999)["state"] == "as-of-bundle")
    for what, v in bad_values:
        try:
            rn, rb = ix.read_published(files, v), ix.read_published(files, 1500, bound=v)
            check(f"12. reader: now = {what}, or bound = {what} -> currentness unknown, never a match",
                  rn["state"] == "as-of-bundle" and rb["state"] == "as-of-bundle", (rn, rb))
        except Exception as e:
            check(f"12. reader: now = {what}, or bound = {what} -> currentness unknown, never a match", False, repr(e))
    check("12. large integers inside the index data are unaffected (not timestamps)",
          ix.build_bundle({"n": 10 ** 400}, {"S": H(1), "L": H(1), "derived": dict(DER)})["index"] == b'{"n":1' + b"0" * 400 + b"}")
    src = (ROOT / "scripts" / "research_index.py").read_text()
    check("12. one validator and one predicate: _number is gone; fresh() decides the reader's match",
          "_number" not in src and 'fresh(obs["at"], now, bound)' in src and "except Exception" not in src)


def test_boundary():
    """REVIEW196 boundary items: unknown ancestry, a rewound remote, the anchor's identifiers."""
    site, p, b = published_site()
    unknown = lambda kind, a, x: None
    r = ix.publish(p, str(site.remote), "site-data", bundle(2, 2, 2), unknown)
    check("10. an unknown ancestry relation is never descent: publish is unknown", r["result"] == "unknown", r)
    r = ix.observe(p, str(site.remote), "site-data", obs(b, 2000, s=2, l=2), unknown)
    check("10. an unknown ancestry relation: observe is unknown", r["result"] == "unknown", r)
    truthy = lambda kind, a, x: 1
    r = ix.publish(p, str(site.remote), "site-data", bundle(2, 2, 2), truthy)
    check("10. a truthy non-boolean answer is not descent", r["result"] == "unknown", r)
    # A remote rewound after the read: the lease refuses the push built on the observed tip.
    ix.publish(p, str(site.remote), "site-data", bundle(2, 2, 2), anc)
    t2 = g(site.remote, "rev-parse", "site-data")
    t1 = g(site.remote, "rev-parse", "site-data^")
    real_tip = ix._tip
    calls = {"n": 0}

    def rewinding(site_, remote, branch):
        calls["n"] += 1
        seen = real_tip(site_, remote, branch)
        if calls["n"] == 1:
            g(site.remote, "update-ref", f"refs/heads/{branch}", t1, t2)    # someone rewinds it after the read
        return seen
    ix._tip = rewinding
    try:
        r = ix.publish(p, str(site.remote), "site-data", bundle(3, 3, 3), anc)
    finally:
        ix._tip = real_tip
    parent = g(site.remote, "rev-parse", "site-data^")
    check("10. a remote rewound after the read: the push built on the observed tip is refused (exact CAS); the "
          "retry re-reads and builds on what is there", r["result"] == "published" and r["attempts"] == 2
          and parent == t1, (r, parent, t1, t2))
    L = Ledger()
    L.append(1)
    for what, change in {"a boolean repository id": {"repository_id": True}, "a zero repository id": {"repository_id": 0},
                         "a negative repository id": {"repository_id": -5},
                         "a genesis commit with a trailing newline": {"genesis_commit": L.genesis + "\n"},
                         "a genesis digest with a prefix": {"genesis_digest": "x" + L.anchor["genesis_digest"]}}.items():
        expect(f"10. the anchor: {what} is refused", lambda: L.verify(anchor=dict(L.anchor, **change)), ix.Fault)
    expect("10. a tip id with a trailing newline is not a full commit id",
           lambda: L.verify(tip=g(L.d, "rev-parse", "HEAD") + "\n"), ix.Unknown)


def test_static():
    src = (ROOT / "scripts" / "research_index.py").read_text()
    push = src.split('"push"')[1][:240] if src.count('"push"') == 1 else ""
    check("6. no ledger write path: the only push is to the site-data branch it is given, as an exact CAS "
          "(--force-with-lease naming the observed tip; no plain force, no + refspec)",
          src.count('"push"') == 1 and 'f"--force-with-lease=refs/heads/{branch}:{tip or \'\'}"' in src
          and not re.search(r"--force(?!-with-lease)|\"-f\"|\+refs/heads/\{branch\}", src.replace(
              "+refs/heads/{branch}:{ref}", "")) and "lease" in push)
    check("6. no GitHub API, no merge and no ledger-writer wiring (it is NOT network-free: it runs git fetch, "
          "ls-remote and push against the site-data remote it is given)",
          not re.search(r"urllib|requests|http\.client|api\.github|/merge|gh ", src))
    wf = "\n".join(p.read_text() for p in (ROOT / ".github" / "workflows").glob("*.yml"))
    check("6. not wired into any workflow except its test", "research_index.py" not in wf.replace("test_research_index.py", ""))


def main():
    print("The research index: ledger reader, bundles and CAS publication (not wired in)")
    try:
        test_reader()
        test_bundle()
        test_publish()
        test_observe()
        test_site_reader()
        test_identity()
        test_tip()
        test_integrity()
        test_boundary()
        test_r2()
        test_r3()
        test_r4()
        test_static()
    except Exception as e:
        import traceback
        traceback.print_exc()
        check("the test ran to completion", False, repr(e))
    hermetic_git.self_check(Path(__file__).resolve(), check)
    print(f"{'FAILED' if fails else 'passed'}: {fails} failure(s)")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
