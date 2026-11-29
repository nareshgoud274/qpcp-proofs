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
  6. Statically: no ledger write path, no merge, no network, no workflow wiring.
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


def test_publish():
    site = Site()
    p1, p2 = site.clone("p1"), site.clone("p2")
    b = ix.build_bundle({"v": 1}, {"S": H(1), "L": H(1)})
    r = ix.publish(p1, str(site.remote), "site-data", b, anc)
    check("3. the first publish: generation 1", r["result"] == "published" and r["generation"] == 1, r)
    r = ix.publish(p2, str(site.remote), "site-data", b, anc)
    check("3. the same (S, L) and bytes again: an idempotent retry", r["result"] == "idempotent", r)
    other = ix.build_bundle({"v": 2}, {"S": H(1), "L": H(1)})
    expect("3. the same (S, L) with other bytes: a determinism fault",
           lambda: ix.publish(p2, str(site.remote), "site-data", other, anc), ix.Fault)
    b3 = ix.build_bundle({"v": 3}, {"S": H(3), "L": H(3)})
    r = ix.publish(p1, str(site.remote), "site-data", b3, anc)
    check("3. a newer vector: generation 2", r["result"] == "published" and r["generation"] == 2, r)
    r = ix.publish(p2, str(site.remote), "site-data", ix.build_bundle({"v": 2}, {"S": H(2), "L": H(2)}), anc)
    check("3. a delayed job with an older vector never replaces the newer pointer", r["result"] == "rejected-older", r)
    r = ix.publish(p2, str(site.remote), "site-data", ix.build_bundle({"v": 4}, {"S": H(4), "L": H(2)}), anc)
    check("3. an incomparable vector (S newer, L older) is rejected", r["result"] == "rejected-incomparable", r)
    cur = json.loads(site.files()["index/current.json"])
    check("3. the pointer is still generation 2 at (3, 3)", cur["generation"] == 2 and cur["S"] == H(3), cur)

    # Simultaneous publishers: p2 prepares on the old tip, p1 pushes first; p2's push is refused, it re-reads.
    real_tip = ix._tip
    calls = {"n": 0}
    stale = real_tip(p2, str(site.remote), "site-data")

    def racing(site_, remote, branch):
        calls["n"] += 1
        if calls["n"] == 1:
            ix.publish(p1, str(site.remote), "site-data", ix.build_bundle({"v": 5}, {"S": H(5), "L": H(5)}), anc)
            real_tip(site_, remote, branch)
            return stale                                   # p2 still believes the old tip
        return real_tip(site_, remote, branch)
    ix._tip = racing
    try:
        r = ix.publish(p2, str(site.remote), "site-data", ix.build_bundle({"v": 6}, {"S": H(6), "L": H(6)}), anc)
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
    b7 = ix.build_bundle({"v": 7}, {"S": H(7), "L": H(7)})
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
    b = ix.build_bundle({"v": 1}, {"S": H(1), "L": H(1)})
    ix.publish(p, str(site.remote), "site-data", b, anc)
    o = lambda at, result, s=1, l=1: {"S": H(s), "L": H(l), "derived": {}, "at": at, "result": result, "bundle": b["digest"]}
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
    b = ix.build_bundle({"v": 1}, {"S": H(1), "L": H(1)})
    ix.publish(p, str(site.remote), "site-data", b, anc)
    files = site.files()
    check("5. no signal: currentness unknown", ix.read_published(files, now=1000)["state"] == "as-of-bundle")
    ix.observe(p, str(site.remote), "site-data", {"S": H(1), "L": H(1), "derived": {}, "at": 1000, "result": "match",
                                                   "bundle": b["digest"]}, anc)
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


def test_static():
    src = (ROOT / "scripts" / "research_index.py").read_text()
    check("6. no ledger write path: the only push is to the site-data branch it is given, never forced",
          src.count('"push"') == 1 and "--force" not in src and "+refs/heads/{branch}" not in src.split('"push"')[1][:120])
    check("6. no merge, no network, no GitHub API", not re.search(r"urllib|requests|api\.github|/merge|gh ", src))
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
