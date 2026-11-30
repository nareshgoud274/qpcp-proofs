#!/usr/bin/env python3
"""Research records: bounded exhaustive small-state tests of the latch rule (REVIEW179-R3, R3-S8).

    python3 -I tests/test_research_latch.py            # the CI bound: full alphabet 3, core alphabet 4
    python3 -I tests/test_research_latch.py --quick    # full alphabet 2, core alphabet 3 (a few seconds)

The contract is the module docstring of scripts/research_state.py (qpcp-research-state/4),
section "Transitions and the latch rule".

THE UNIVERSE. One idea note n1 (owner alice, 101) with one claim C1, citing map entry m1, which
is in the snapshot and is the core. Carol (301) has confirmed C1 (check kn1). Two more checkers:
bob (201), whose check kx can be revised, withdrawn, redacted, conflicted, repaired and lose or
regain its bytes; and dave (401), whose ownership starts unknown (check ky). Two bases: n1
published before every check (A), and n1 published only by an operation, after carol's check
(B: an orphan check that starts to count when its subject appears).

THE ALPHABET. Every operation adds one timeline point (an event, an availability change or a
roles table), so every prefix of a history is itself a history in the enumeration. The
operations cross every transition of the contract's inventory (T1 to T7) with conflict,
repair, revision, removal and restoration, rulings and their loss, and later positive actions:

  xU xC xU2    bob publishes kx's next revision: C1 unsupported, confirmed, or unsupported under
               policy P2                                                             (T1, T7)
  yU           dave publishes ky's next revision, C1 unsupported                     (T1, T5)
  wdx rdx      bob withdraws kx; the maintainer redacts kx's current revision        (T2)
  cfx rpx      kx's current revision published again with other bytes; the repair   (T2, T3)
  avx avx+     kx's current revision's bytes go missing; come back                   (T2, T3)
  avn avn+     carol's check's bytes go missing; come back                           (T2, T3, T7)
  blk unb unbL bob blocked; unblocked; the latest unblock's bytes go missing         (T4)
  Ralice Runk Rbob  a roles table: bob's owner becomes alice, unknown, bob again     (T5)
  Rp2 Rp1      a roles table: policy P2 current (P and P2 known); P current, P2 dropped (T5, T7)
  Ry           a roles table: dave's owner becomes known                             (T5)
  n2 pubN      n1's next revision; n1's first publication (base B)                   (T6)
  zS zU        quinn (777, qualified) rules C1 of n1.r1 supported; unsupported      (rulings)
  wdz avz avz+ the latest ruling withdrawn; its bytes go missing; come back          (ruling loss)

THE EXPECTATIONS come from neither implementation. A ground model of this universe, below, keeps
the generator's own bookkeeping (who is blocked, which table is in effect, which revision is
current and has its bytes) and derives the counted verdict set of (n1, current revision, C1) by
the contract's counting rules, then applies L1 to L3 literally. For every history and both the
reducer and the independent oracle (tests/research_oracle.py) it asserts:

  G1  disputed is exactly "an episode is open" (both directions: no silent clearance, and no
      re-latch by an unrelated event);
  G2  the outcome of n1 (no unsupported resurrection: a claim-unsupported ruling is permanent);
  G3  every ruling's acceptance;
  G4  disputed never builder-eligible;
  G5  the decisions of a history are a prefix of the decisions of every extension (no current
      fact rewrites an earlier decision);
  G6  the reducer and the oracle agree on the whole summary;
  G7  on every ninth history: the same output whatever the order of the event list, with a
      duplicate delivery, and with an unpublished copy of an event.

Unknown ownership never gives independence: dave's check counts only if his owner is known both
at its seq and now, which the ground model states and G1/G2 test.

Every failing history found is kept, minimised, as a permanent fixture in
tests/research_fixtures/latch/ (envelope, operations, bound, the compared versions and the
expectation); fixture_tests() replays all of them on every run.
"""

import copy
import hashlib
import importlib.util
import itertools
import json
import random
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "tests" / "research_fixtures" / "latch"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


T = load("test_research_helpers", ROOT / "tests" / "test_research.py")   # record builders only
rec, map_entry, note, check_rec = T.rec, T.map_entry, T.note, T.check_rec

VERSION = 4                     # the envelope version under test (3 only to replay the pre-fix code)
P, P2 = "qpcp-check/0-calibration", "qpcp-check/1-trial"
NB = "%040x" % 0xA11CE          # n1.r1's blob, fixed so that base B's orphan check can name it
OWNERS0 = {"101": "alice", "102": "alice", "201": "bob", "301": "carol", "302": "carol", "900": "maint",
           "901": "maint", "777": "quinn"}
CORE = {"entries": ["map-entry/m1"], "provenance": "the test core"}
DIS = {"subject": {"ref": "idea-note/n1.r1", "blob": NB}, "claim": "C1"}

FULL = ["xU", "xC", "xU2", "yU", "wdx", "rdx", "cfx", "rpx", "avx", "avx+", "avn", "avn+", "blk", "unb", "unbL",
        "Ralice", "Runk", "Rbob", "Rp2", "Rp1", "Ry", "n2", "pubN", "zS", "zU", "wdz", "avz", "avz+"]
CORE_OPS = ["xU", "xC", "blk", "unb", "Ralice", "Rbob", "avx", "avx+", "zS", "wdz", "pubN", "Rp2"]


def table(seq, flags):
    owners = dict(OWNERS0)
    if flags["x"] == "unknown":
        del owners["201"]
    else:
        owners["201"] = flags["x"]
    if flags["y"]:
        owners["401"] = "dave"
    p2 = flags["p2"]
    return {"from_seq": seq, "provenance": f"table at {seq}", "acting_for": {}, "owners": owners,
            "maintainers": ["900"], "maintainer_owner": "maint", "maintainer_operated": ["901"], "qualified": ["777"],
            "policy": P2 if p2 else P, "policies": [P, P2] if p2 else [P]}


# ------------------------------------------------------------------ the ground model

class World:
    """The envelope being built AND the generator's own bookkeeping of this universe."""

    def __init__(self, base):
        self.base = base
        self.events, self.availability = [], []
        self.flags = {"x": "bob", "y": False, "p2": False}
        self.roles = [table(0, self.flags)]
        self.tables = [(0, dict(self.flags))]
        self.next = 0
        self.blobs = 0
        # bookkeeping
        self.present = {}          # event index -> bytes available now
        self.ever_lost = set()     # event indices whose bytes were ever missing
        self.checks = {}           # check id -> {"author", "revs": {n: {...}}, "cur", "withdrawn"}
        self.redacted = set()      # (check id, n)
        self.conflict = {}         # (check id, n) -> {"repaired_by": event index | None}
        self.blocks = []           # ("block", None) | ("unblock", event index)
        self.n_published = False
        self.n_current = 0
        self.rulings = []          # {"kind", "idx", "seq", "withdrawn", "covers": set, "cleared": [episode]}
        self.episodes = []         # {"rev", "opened", "cause", "witness": set, "rulings": [ruling]}
        self.expect_res = []       # (seq, accepted) for every ruling event
        self.ops = []
        m1 = self._add("201", map_entry("m1"))
        self._add("301", check_rec("km1", "map-entry/m1.r1", m1, {"C1": "confirmed", "C2": "confirmed"}))
        self._add("900", rec("snapshot", "s1", action="add", entry="map-entry/m1.r1", reason="core"))
        if base == "A":
            self.pub_n1()
        self._check("kn1", "301", "confirmed", P)
        self.after_point("base")

    # ---- envelope building
    def _add(self, author, r, blob=None):
        T.valid(r)
        if blob is None:
            self.blobs += 1
            blob = "%040x" % self.blobs
        idx = len(self.events)
        self.events.append({"seq": self.next, "event_id": f"e{idx}", "author": author, "blob": blob,
                            "published": True, "present": True, "record": r})
        self.present[idx] = True
        self.next += 1
        return blob

    def seq_of(self, idx):
        return self.events[idx]["seq"]

    def avail(self, idx, present):
        self.availability.append({"seq": self.next, "event_id": self.events[idx]["event_id"], "present": present})
        self.next += 1
        self.present[idx] = present
        if not present:
            self.ever_lost.add(idx)

    def new_table(self, **change):
        self.flags.update(change)
        self.roles.append(table(self.next, self.flags))
        self.tables.append((self.next, dict(self.flags)))
        self.next += 1

    def envelope(self):
        return {"version": VERSION, "events": copy.deepcopy(self.events), "availability": copy.deepcopy(self.availability),
                "roles": copy.deepcopy(self.roles), "core": copy.deepcopy(CORE)}

    def pub_n1(self):
        self._add("101", note("n1", maps=["map-entry/m1.r1"]), blob=NB)
        self.n_published, self.n_current = True, 1

    # ---- checks
    def _check(self, cid, author, outcome, policy, same_rev=False):
        c = self.checks.setdefault(cid, {"author": author, "revs": {}, "cur": 0, "withdrawn": False})
        n = c["cur"] if same_rev else c["cur"] + 1
        r = check_rec(cid, "idea-note/n1.r1", NB, {"C1": outcome}, policy=policy, rev=n, maps=["map-entry/m1.r1"])
        idx = len(self.events)
        self._add(author, r)
        if same_rev:
            # the same revision with other bytes: a conflict; both void; a new one after a repair
            k = (cid, n)
            if k in self.conflict:
                self.conflict[k]["repaired_by"] = None
            else:
                self.conflict[k] = {"repaired_by": None}
            return
        unrepaired = (cid, c["cur"]) in self.conflict and not self._repaired((cid, c["cur"]))
        if c["withdrawn"] or unrepaired:
            return                                 # refused: not a revision on record
        c["revs"][n] = {"outcome": outcome, "policy": policy, "idx": idx}
        c["cur"] = n

    def _repaired(self, k):
        i = self.conflict[k]["repaired_by"]
        return i is not None and self.present[i]

    def table_at(self, seq):
        f = self.tables[0][1]
        for s, fl in self.tables:
            if s <= seq:
                f = fl
        return f

    def eligible(self, author, flags):
        if author == "301":
            return True
        if author == "201":
            return flags["x"] == "bob"                # alice is n1's owner; unknown is never independent
        if author == "401":
            return flags["y"]                         # unknown until a table names dave
        return False

    def blocked_now(self):
        state = False
        for kind, idx in self.blocks:
            if kind == "block":
                state = True
            elif self.present[idx]:
                state = False
        return state

    def positive(self, cid, n):
        c = self.checks[cid]
        e = c["revs"][n]
        return (self.present[e["idx"]] and (cid, n) not in self.redacted and not c["withdrawn"]
                and (cid, n) not in self.conflict)

    def counted(self):
        """V(n1, current revision, C1): the set of verdict identities (cid, n, outcome) that count now,
        by the contract's counting rules applied to this universe."""
        if not self.n_published or self.n_current != 1:
            return set()
        now = self.flags
        groups, persistent = {}, set()
        for cid, c in self.checks.items():
            if not c["cur"]:
                continue
            n = c["cur"]
            e = c["revs"][n]
            seq = self.seq_of(e["idx"])
            if not (self.eligible(c["author"], self.table_at(seq)) and self.eligible(c["author"], now)):
                continue
            if c["author"] == "201" and self.blocked_now():
                continue
            policies = [P, P2] if now["p2"] else [P]
            if e["policy"] not in policies:
                continue
            v = (cid, n, e["outcome"])
            if self.positive(cid, n):
                groups.setdefault(e["policy"], set()).add(v)
            elif e["outcome"] != "confirmed":
                persistent.add(v)
        cur = P2 if now["p2"] else P
        if cur in groups:
            out = set(groups[cur])
        else:
            out = set().union(*groups.values()) if groups else set()
        return out | persistent

    # ---- rulings and the latch rule (L1 to L3, literally)
    def clears(self, ru):
        return self.present[ru["idx"]] and not ru["withdrawn"] and ru["idx"] not in self.ever_lost

    def open_episodes(self, rev):
        return [ep for ep in self.episodes if ep["rev"] == rev and not any(self.clears(r) for r in ep["rulings"])]

    def after_point(self, cause):
        V = self.counted()
        if len({v[2] for v in V}) < 2:
            return
        rev = self.n_current
        opened = self.open_episodes(rev)
        if opened:                                             # L1
            for ep in opened:
                ep["witness"] |= V
            return
        cleared = [ep for ep in self.episodes if ep["rev"] == rev]
        live = [r for r in self.rulings if self.clears(r) and r["rev"] == rev]
        if cleared and live:                                   # L3
            covered = set().union(*(r["covers"] for r in live))
            latest = max(live, key=lambda r: r["seq"])
            want = "confirmed" if latest["kind"] == "claim-supported" else "unsupported"
            if not any(v not in covered and v[2] != want for v in V):
                return
        elif cleared and not live:
            # every episode on record was cleared once, but no ruling clears now: they are open
            # again, so L1 applied above. (Unreachable: kept to state the case.)
            return
        self.episodes.append({"rev": rev, "opened": self.next - 1, "cause": cause, "witness": set(V), "rulings": []})

    def ruling(self, kind):
        idx = len(self.events)
        self._add("777", rec("resolution", f"z{idx}", decision=kind, basis="b", disagreement=copy.deepcopy(DIS)))
        seq = self.seq_of(idx)
        opened = self.open_episodes(1)
        ok = bool(opened)
        self.expect_res.append((seq, ok))
        if not ok:
            return
        ru = {"kind": kind, "idx": idx, "seq": seq, "rev": 1, "withdrawn": False, "id": f"z{idx}"}
        cov = set(self.counted()) if self.n_current == 1 else set()
        for ep in opened:
            cov |= ep["witness"]
            ep["rulings"].append(ru)
        ru["covers"] = cov
        self.rulings.append(ru)

    # ---- the operations
    def apply(self, op):
        """Apply one operation (one timeline point); False if it does not apply in this state."""
        x = self.checks.get("kx")
        cur = x["revs"].get(x["cur"]) if x else None
        if op in ("xU", "xC", "xU2"):
            self._check("kx", "201", "confirmed" if op == "xC" else "unsupported", P2 if op == "xU2" else P)
        elif op == "yU":
            self._check("ky", "401", "unsupported", P)
        elif op == "wdx":
            if not x or not x["cur"]:
                return False
            self._add("201", rec("withdrawal", f"w{len(self.events)}", subject=f"check/kx.r{x['cur']}", reason="r"))
            x["withdrawn"] = True
        elif op == "rdx":
            if not x or not x["cur"] or ("kx", x["cur"]) in self.redacted:
                return False
            self._add("900", rec("admin", f"a{len(self.events)}", action="redact", subject=f"check/kx.r{x['cur']}",
                                 reason="r"))
            self.redacted.add(("kx", x["cur"]))
        elif op == "cfx":
            if not x or not x["cur"]:
                return False
            self._check("kx", "201", cur["outcome"], cur["policy"], same_rev=True)
        elif op == "rpx":
            if not x or ("kx", x["cur"]) not in self.conflict or self._repaired(("kx", x["cur"])):
                return False
            idx = len(self.events)
            self._add("900", rec("admin", f"a{idx}", action="repair-conflict", subject=f"check/kx.r{x['cur']}",
                                 reason="r"))
            self.conflict[("kx", x["cur"])]["repaired_by"] = idx
        elif op in ("avx", "avx+"):
            if not cur or self.present[cur["idx"]] == (op == "avx+"):
                return False
            self.avail(cur["idx"], op == "avx+")
        elif op in ("avn", "avn+"):
            i = self.checks["kn1"]["revs"][1]["idx"]
            if self.present[i] == (op == "avn+"):
                return False
            self.avail(i, op == "avn+")
        elif op == "blk":
            self._add("900", rec("admin", f"a{len(self.events)}", action="block-reviewer", account="201", reason="r"))
            self.blocks.append(("block", None))
        elif op == "unb":
            if not self.blocked_now():
                return False                           # refused (tested elsewhere); not a transition
            idx = len(self.events)
            self._add("900", rec("admin", f"a{idx}", action="unblock-reviewer", account="201", reason="r"))
            self.blocks.append(("unblock", idx))
        elif op == "unbL":
            u = [i for k, i in self.blocks if k == "unblock"]
            if not u or not self.present[u[-1]]:
                return False
            self.avail(u[-1], False)
        elif op in ("Ralice", "Runk", "Rbob"):
            want = {"Ralice": "alice", "Runk": "unknown", "Rbob": "bob"}[op]
            if self.flags["x"] == want:
                return False
            self.new_table(x=want)
        elif op in ("Rp2", "Rp1"):
            if self.flags["p2"] == (op == "Rp2"):
                return False
            self.new_table(p2=(op == "Rp2"))
        elif op == "Ry":
            if self.flags["y"]:
                return False
            self.new_table(y=True)
        elif op == "n2":
            if not self.n_published or self.n_current != 1:
                return False
            self._add("101", note("n1", rev=2, maps=["map-entry/m1.r1"]))
            self.n_current = 2
        elif op == "pubN":
            if self.n_published:
                return False
            self.pub_n1()
        elif op in ("zS", "zU"):
            self.ruling("claim-supported" if op == "zS" else "claim-unsupported")
        elif op in ("wdz", "avz", "avz+"):
            if not self.rulings:
                return False
            ru = self.rulings[-1]
            if op == "wdz":
                if ru["withdrawn"]:
                    return False
                self._add("777", rec("withdrawal", f"w{len(self.events)}", subject=f"resolution/{ru['id']}.r1",
                                     reason="r"))
                ru["withdrawn"] = True
            else:
                if self.present[ru["idx"]] == (op == "avz+"):
                    return False
                self.avail(ru["idx"], op == "avz+")
        else:
            raise ValueError(op)
        self.ops.append(op)
        self.after_point(op)
        return True

    # ---- the expectation
    def expect(self):
        disputed = bool(self.open_episodes(self.n_current)) if self.n_published else None
        V = self.counted()
        outs = {v[2] for v in V}
        live = [r for r in self.rulings if r["rev"] == self.n_current]
        if self.n_current == 1 and any(r["kind"] == "claim-unsupported" for r in live):
            outcome = "unsupported"                   # permanent
        elif self.n_current == 1 and any(r["kind"] == "claim-supported" and self.clears(r) for r in live):
            outcome = "confirmed"
        elif not outs:
            outcome = "none"
        else:
            outcome = "unsupported" if "unsupported" in outs else ("unknown" if "unknown" in outs else "confirmed")
        return {"disputed": disputed, "outcome": outcome if self.n_published else None,
                "rulings": list(self.expect_res)}


def build(base, ops):
    w = World(base)
    for op in ops:
        if not w.apply(op):
            return None
    return w


# ------------------------------------------------------------------ comparing

state = load("research_state", ROOT / "scripts" / "research_state.py")
ORACLE_PATH = ROOT / "tests" / "research_oracle.py"
oracle = load("research_oracle", ORACLE_PATH)
FIELDS = ("revision", "lifecycle", "coverage", "outcome", "disputed", "closed_administratively", "needs_reassessment",
          "hold", "in_snapshot", "snapshot_member", "builder_eligible")


def run(impl, env):
    try:
        return impl(copy.deepcopy(env))
    except Exception as e:  # a crash is a failure
        return e


def summary(out):
    if isinstance(out, Exception):
        return ("error", repr(out))
    return ({sid: tuple(s[f] for f in FIELDS) for sid, s in out["states"].items()},
            tuple((d["seq"], d["accepted"]) for d in out["decisions"]), tuple(out["holds"]))


IMPLS = {"reducer": state.reduce, "oracle": oracle.oracle}


def violations(w, outs, parent_outs):
    """Every property G1 to G6 that fails for this history; [] if none."""
    bad = []
    exp = w.expect()
    for name, out in outs.items():
        if isinstance(out, Exception):
            bad.append(f"{name}: crashed: {out!r}")
            continue
        n1 = out["states"].get("idea-note/n1")
        if exp["disputed"] is not None:
            if n1 is None:
                bad.append(f"{name}: n1 missing")
                continue
            if n1["disputed"] != exp["disputed"]:
                bad.append(f"{name}: G1 disputed {n1['disputed']}, expected {exp['disputed']}")
            if n1["outcome"] != exp["outcome"]:
                bad.append(f"{name}: G2 outcome {n1['outcome']}, expected {exp['outcome']}")
            if n1["disputed"] and n1["builder_eligible"]:
                bad.append(f"{name}: G4 disputed and builder-eligible")
        got = [(d["seq"], d["accepted"]) for d in out["decisions"] if d["type"] == "resolution"]
        if got != exp["rulings"]:
            bad.append(f"{name}: G3 rulings {got}, expected {exp['rulings']}")
        p = parent_outs.get(name) if parent_outs else None
        if p is not None and not isinstance(p, Exception) and out["decisions"][:len(p["decisions"])] != p["decisions"]:
            bad.append(f"{name}: G5 an extension changed an earlier decision")
    if summary(outs["reducer"]) != summary(outs["oracle"]):
        bad.append("G6 the reducer and the oracle disagree")
    return bad


def variants_agree(env, out):
    """G7: event order, a duplicate delivery, an unpublished copy."""
    rng = random.Random(hashlib.sha256(json.dumps(env, sort_keys=True).encode()).hexdigest())
    base = summary(out)
    e1 = copy.deepcopy(env)
    rng.shuffle(e1["events"])
    e2 = copy.deepcopy(env)
    e2["events"].append(copy.deepcopy(rng.choice(e2["events"])))
    e3 = copy.deepcopy(env)
    u = copy.deepcopy(rng.choice(e3["events"]))
    u.update(seq=env_next(env), event_id="unpub", published=False, present=False)
    e3["events"].append(u)
    bad = []
    for what, e in (("permuted", e1), ("duplicated", e2), ("unpublished copy", e3)):
        for name, impl in IMPLS.items():
            if summary(run(impl, e)) != base:
                bad.append(f"G7 {name}: {what} changes the output")
    return bad


def env_next(env):
    return 1 + max([e["seq"] for e in env["events"]] + [a["seq"] for a in env["availability"]]
                   + [t["from_seq"] for t in env["roles"]])


def histories(alphabet, bound):
    """Every valid history of up to `bound` operations, in both bases, parents before children."""
    for base in ("A", "B"):
        frontier = [()]
        yield base, ()
        for _ in range(bound):
            nxt = []
            for ops in frontier:
                for op in alphabet:
                    if op == "pubN" and base == "A":
                        continue
                    if build(base, ops + (op,)) is not None:
                        nxt.append(ops + (op,))
                        yield base, ops + (op,)
            frontier = nxt


def minimise(base, ops, still_fails):
    ops = list(ops)
    changed = True
    while changed:
        changed = False
        for i in range(len(ops)):
            cand = ops[:i] + ops[i + 1:]
            w = build(base, cand)
            if w is not None and still_fails(base, tuple(cand)):
                ops, changed = cand, True
                break
    return tuple(ops)


def exhaustive(alphabet, bound, sample_variants=9, limit_report=40):
    """Run every history; return (count, failures as {key: (base, ops, violations)})."""
    cache = {}
    failures = {}
    count = 0
    for base, ops in histories(alphabet, bound):
        w = build(base, ops)
        env = w.envelope()
        outs = {name: run(impl, env) for name, impl in IMPLS.items()}
        cache[(base, ops)] = outs
        parent = cache.get((base, ops[:-1])) if ops else None
        bad = violations(w, outs, parent)
        if sample_variants and count % sample_variants == 0 and not isinstance(outs["reducer"], Exception):
            bad += variants_agree(env, outs["reducer"])
        count += 1
        if bad:
            kinds = tuple(sorted({b.split(":")[0] + ":" + b.split(":")[1][:3] if ":" in b else b for b in bad}))
            failures.setdefault(kinds, []).append((base, ops, bad))
        if len(cache) > 200000:
            cache.clear()
    return count, failures


def fail_check(base, ops):
    w = build(base, ops)
    outs = {name: run(impl, w.envelope()) for name, impl in IMPLS.items()}
    return bool(violations(w, outs, None))


# ------------------------------------------------------------------ the permanent fixtures

def fixture_tests():
    """Replay every kept failing history. A ground-model fixture (with "ops"): the operations must
    still build the kept envelope, the ground model must still give the kept expectation, and both
    implementations must meet it. A directed fixture (with "expect_states"): both implementations
    must give those fields."""
    bad, n = [], 0
    for f in sorted(FIXTURES.glob("*.json*")):
        rows = [json.loads(l) for l in f.read_text().splitlines() if l.strip()] if f.suffix == ".jsonl" \
            else [json.loads(f.read_text())]
        for fx in rows:
            n += 1
            tag = f"{f.name}:{fx['name']}"
            outs = {name: run(impl, fx["envelope"]) for name, impl in IMPLS.items()}
            if "expect_states" in fx:
                for name, out in outs.items():
                    got = None if isinstance(out, Exception) else out["states"]
                    if got is None or any(got.get(sid, {}).get(k) != v for sid, want in fx["expect_states"].items()
                                          for k, v in want.items()):
                        bad.append(f"{tag}: {name} does not give {fx['expect_states']}")
                continue
            w = build(fx["base"], tuple(fx["ops"]))
            if w is None or w.envelope() != fx["envelope"]:
                bad.append(f"{tag}: the operations no longer build the kept envelope")
                continue
            if json.loads(json.dumps(w.expect())) != fx["expect"]:
                bad.append(f"{tag}: the ground model's expectation changed: {w.expect()} != {fx['expect']}")
                continue
            v = violations(w, outs, None)
            if v:
                bad.append(f"{tag}: {v}")
    return n, bad


def main(argv):
    quick = "--quick" in argv
    fails = 0

    def check(desc, ok, detail=""):
        nonlocal fails
        fails += not ok
        print(f"  {'ok  ' if ok else 'FAIL'}  {desc}" + ("" if ok else f": {str(detail)[:1500]}"))

    print("Research records: the latch rule, bounded exhaustive (tests/test_research_latch.py)")
    n, bad = fixture_tests()
    check(f"every one of the {n} permanent failing fixtures now gives the ground model's answer", n > 0 and not bad, bad)
    runs = [("full alphabet", FULL, 3), ("core alphabet", CORE_OPS, 4)]
    if quick:
        runs = [("full alphabet", FULL, 2), ("core alphabet", CORE_OPS, 3)]
    for label, alphabet, bound in runs:
        t0 = time.time()
        count, failures = exhaustive(alphabet, bound)
        took = time.time() - t0
        detail = []
        for kinds, lst in sorted(failures.items()):
            base, ops, v = min(lst, key=lambda x: len(x[1]))
            detail.append(f"{len(lst)}x base {base} {list(ops)}: {v}")
        check(f"{label} ({len(alphabet)} operations), every history up to {bound} operations after each base: "
              f"{count} histories, both implementations, G1 to G7 ({took:.0f} s)", not failures, "; ".join(detail))
    print(f"{'FAILED' if fails else 'passed'}: {fails} failure(s)")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
