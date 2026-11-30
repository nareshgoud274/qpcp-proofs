#!/usr/bin/env python3
"""Research records: bounded exhaustive small-state tests of the latch rule (REVIEW179-R3, R3-S8).

    python3 -I tests/test_research_latch.py            # the CI bounds (below)
    python3 -I tests/test_research_latch.py --quick    # every alphabet one operation shorter
    python3 -I tests/test_research_latch.py --deep     # the full alphabet to 3 operations as well

The contract is the module docstring of scripts/research_state.py (qpcp-research-state/4),
section "Transitions and the latch rule".

THE UNIVERSE. One subject S, owned by alice (101), confirmed by carol (301, check kc). Three
bases: A, S is the idea note n1 (claim C1, citing map entry m1, which is in the snapshot and is
the core); B, the same n1 published only by an operation, after carol's check (an orphan check
that starts to count when its subject appears); C, S is the map entry m2 (claims C1 and C2),
which the steward can admit to the snapshot and remove. Two more checkers, both on C1 only: bob
(201), whose check kx can be revised, withdrawn by him or by the maintainer, redacted,
conflicted, repaired and lose or regain its bytes; and dave (401), whose ownership starts
unknown (check ky). Quinn (777) is the qualified person.

THE ALPHABET. Every operation adds one timeline point (an event, an availability change or a
roles table), so every prefix of a history is itself a history in the enumeration.

  xU xC xK xU2 bob publishes kx's next revision: C1 unsupported, confirmed, unknown, or
               unsupported under policy P2                                           (T1, T7)
  yU           dave publishes ky's next revision, C1 unsupported                     (T1, T5)
  wdx awx rdx  bob withdraws kx; the maintainer withdraws it; redacts its revision   (T2)
  cfx rpx rpL  kx's revision again with other bytes; the repair; the latest repair's
               bytes go missing (the conflict is unrepaired again)                   (T2, T3, T4)
  avx avx+     kx's current revision's bytes go missing; come back                   (T2, T3)
  avn avn+     carol's check's bytes go missing; come back                           (T2, T3, T7)
  blk unb unbL bob blocked; unblocked; the latest unblock's bytes go missing         (T4)
  cfb rpb      the latest block or unblock record again with other bytes (a conflict
               naming bob's account); its repair                                     (T4)
  Ralice Runk Rbob  a roles table: bob's owner alice (S's owner), unknown, bob       (T5)
  Ract Ract-   a roles table: bob acting for alice; not                              (T5)
  Rmo Rmo-     a roles table: bob a maintainer-operated account; not                 (T5)
  Rp2 Rp1      a roles table: P2 current (P and P2 known); P current, P2 dropped     (T5, T7)
  Ry           a roles table: dave's owner becomes known                             (T5)
  n2 pubN      S's next revision; n1's first publication (base B)                    (T6)
  m1r2         m1's next revision: n1's map input changes (a dependency revision)    (T6)
  snap unsnap  the steward admits m2 to the snapshot; removes it (base C)            (admission)
  zS zU        quinn rules C1 of S.r1 supported; unsupported                         (rulings)
  wdz avz avz+ the latest ruling withdrawn; its bytes go missing; come back          (ruling loss)

THE EXPECTATIONS come from neither implementation: a ground model of this universe, below,
keeps the generator's own bookkeeping (who is blocked, which table is in effect, which revision
is current and has its bytes, what is conflicted or repaired) and derives each counted verdict
set V(S, current revision, claim) by the contract's counting rules, then applies L1 to L3. It
shares no code with the reducer or the oracle; it was written by the reducer's author, from the
contract, so it is an independent statement of the rule for this universe, not an independent
author. For every history, and for both the reducer and the independent oracle, it asserts:

  G1  S's disputed state is exactly "an episode is open" (both directions: no silent
      clearance, and no re-latch by an unrelated event);
  G1a two checks that do not use L3: never disputed if no conflict ever counted at the
      revision; always disputed if one counted and no ruling clears now;
  G2  S's outcome (no unsupported resurrection: a claim-unsupported ruling is permanent);
  G3  every ruling's acceptance;
  G4  disputed never builder-eligible;
  G5  the decisions of a history are a prefix of the decisions of every extension (no current
      fact rewrites an earlier decision);
  G6  the reducer and the oracle agree on the whole summary;
  G7  on every ninth history: the same output whatever the order of the event list, with a
      duplicate delivery, and with an unpublished copy of an event;
  G8  base C: every steward decision's acceptance (admission judged on its prefix: ready means
      complete, confirmed, undisputed, unheld and no older-policy reassessment);
  G9  base C: in_snapshot now.

Unknown ownership never gives independence: dave's check counts only if his owner is known both
at its seq and now, which the ground model states and G1 and G2 test.

NOT IN THIS UNIVERSE (covered by the directed traces of tests/test_research_state.py and the
oracle's traces, or not at all): disputes and objection rulings, co-authors and their owners,
supersession and snapshot replace/restore, a roles table at the same seq as an event, and more
than one subject at a time.

Every failing history found is kept as a permanent fixture in tests/research_fixtures/latch/
(envelope, operations, a minimal failing subsequence, bound, the compared versions, the failed
properties and the expectation); fixture_tests() replays all of them on every run.
"""

import copy
import gzip
import hashlib
import importlib.util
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
NB = "%040x" % 0xA11CE          # S.r1's blob, fixed so that base B's orphan check can name it
OWNERS0 = {"101": "alice", "102": "alice", "201": "bob", "301": "carol", "302": "carol", "900": "maint",
           "901": "maint", "777": "quinn"}
CORE = {"entries": ["map-entry/m1"], "provenance": "the test core"}

FULL = ["xU", "xC", "xK", "xU2", "yU", "wdx", "awx", "rdx", "cfx", "rpx", "rpL", "avx", "avx+", "avn", "avn+",
        "blk", "unb", "unbL", "cfb", "rpb", "Ralice", "Runk", "Rbob", "Ract", "Ract-", "Rmo", "Rmo-", "Rp2", "Rp1",
        "Ry", "n2", "pubN", "m1r2", "snap", "unsnap", "zS", "zU", "wdz", "avz", "avz+"]
ALPHABETS = {
    "full": FULL,
    "latch core": ["xU", "xC", "blk", "unb", "Ralice", "Rbob", "avx", "avx+", "zS", "wdz", "pubN", "Rp2"],
    "admission": ["xU", "xC", "xK", "snap", "unsnap", "zS", "zU", "cfx", "rpx", "rpL", "avn", "Rp2"],
    "blocking": ["xU", "xC", "blk", "unb", "unbL", "cfb", "rpb", "rpL", "Ract", "Rmo", "zS"],
}
SUBJECT = {"A": ("idea-note", "n1", ["C1"]), "B": ("idea-note", "n1", ["C1"]), "C": ("map-entry", "m2", ["C1", "C2"])}


def table(seq, flags):
    owners = dict(OWNERS0)
    if flags["x"] == "unknown":
        del owners["201"]
    else:
        owners["201"] = flags["x"]
    if flags["y"]:
        owners["401"] = "dave"
    p2 = flags["p2"]
    return {"from_seq": seq, "provenance": f"table at {seq}", "owners": owners,
            "acting_for": {"201": ["101"]} if flags["act"] else {},
            "maintainers": ["900"], "maintainer_owner": "maint",
            "maintainer_operated": ["901", "201"] if flags["mo"] else ["901"], "qualified": ["777"],
            "policy": P2 if p2 else P, "policies": [P, P2] if p2 else [P]}


# ------------------------------------------------------------------ the ground model

class World:
    """The envelope being built AND the generator's own bookkeeping of this universe."""

    def __init__(self, base):
        self.base = base
        self.stype, self.sid, self.claims = SUBJECT[base]
        self.sref = f"{self.stype}/{self.sid}.r1"
        self.maps = ["map-entry/m1.r1"] if self.stype == "idea-note" else []
        self.events, self.availability = [], []
        self.flags = {"x": "bob", "y": False, "p2": False, "act": False, "mo": False}
        self.roles = [table(0, self.flags)]
        self.tables = [(0, dict(self.flags))]
        self.next = 0
        self.blobs = 0
        self.present = {}          # event index -> bytes available now
        self.ever_lost = set()     # event indices whose bytes were ever missing
        self.checks = {}           # check id -> {"author", "revs": {n: {"verdicts", "policy", "idx"}}, "cur", "withdrawn"}
        self.redacted = set()      # (check id, n)
        self.conflict = {}         # ("check", id, n) or ("admin", id) -> {"repairs": [event index]}
        self.blocks = []           # ("block" | "unblock", admin id, event index)
        self.repairs = []          # every accepted repair's event index, in order
        self.s_published = False
        self.s_current = 0
        self.m1_rev = 1
        self.member = False        # base C: m2 a snapshot member
        self.rulings = []          # {"kind", "idx", "seq", "rev", "withdrawn", "covers": set}
        self.episodes = []         # {"rev", "claim", "opened", "cause", "witness": set, "rulings": [ruling]}
        self.ever_conflict = set()  # (rev, claim) at which a conflict ever counted
        self.expect_dec = []       # (seq, type, accepted) for every ruling and steward decision
        self.ops = []
        m1 = self._add("201", map_entry("m1"))
        self._add("301", check_rec("km1", "map-entry/m1.r1", m1, {"C1": "confirmed", "C2": "confirmed"}))
        self._add("900", rec("snapshot", "s1", action="add", entry="map-entry/m1.r1", reason="core"))
        self.expect_dec.append((2, "snapshot", True))
        if base != "B":
            self.pub_subject()
        self._check("kc", "301", {c: "confirmed" for c in self.claims}, P)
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
        return {"version": VERSION, "events": copy.deepcopy(self.events),
                "availability": copy.deepcopy(self.availability),
                "roles": copy.deepcopy(self.roles), "core": copy.deepcopy(CORE)}

    def pub_subject(self):
        if self.stype == "idea-note":
            self._add("101", note("n1", maps=["map-entry/m1.r1"]), blob=NB)
        else:
            self._add("101", map_entry("m2"), blob=NB)
        self.s_published, self.s_current = True, 1

    # ---- conflicts and repairs
    def repaired(self, k):
        return any(self.present[i] for i in self.conflict[k]["repairs"])

    def unrepaired(self, k):
        return k in self.conflict and not self.repaired(k)

    def held(self):
        """A conflict on one of kx's revisions names S (through the check): held until repaired."""
        return any(k[0] == "check" and self.unrepaired(k) for k in self.conflict)

    def conflict_on(self, k):
        if k in self.conflict:
            if self.repaired(k):
                self.conflict[k]["repairs"] = []       # other bytes after a repair: a new conflict
        else:
            self.conflict[k] = {"repairs": []}

    # ---- checks
    def _check(self, cid, author, verdicts, policy, same_rev=False):
        c = self.checks.setdefault(cid, {"author": author, "revs": {}, "cur": 0, "withdrawn": False})
        n = c["cur"] if same_rev else c["cur"] + 1
        r = check_rec(cid, self.sref, NB, verdicts, policy=policy, rev=n, maps=self.maps)
        idx = len(self.events)
        self._add(author, r)
        if same_rev:
            self.conflict_on(("check", cid, n))
            return
        if c["withdrawn"] or (c["cur"] and self.unrepaired(("check", cid, c["cur"]))):
            return                                     # refused: not a revision on record
        c["revs"][n] = {"verdicts": dict(verdicts), "policy": policy, "idx": idx}
        c["cur"] = n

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
            # alice is S's owner; unknown is never independent; acting for alice or being
            # maintainer-operated makes the check uncountable
            return flags["x"] == "bob" and not flags["act"] and not flags["mo"]
        if author == "401":
            return flags["y"]                         # unknown until a table names dave
        return False

    def admin_effective(self, aid, idx):
        return self.present[idx] and ("admin", aid) not in self.conflict

    def blocked_now(self):
        if any(k[0] == "admin" and self.unrepaired(k) for k in self.conflict):
            return True                                # a conflict naming bob's account
        state = False
        for kind, aid, idx in self.blocks:
            if kind == "block":
                state = True                           # restrictive: stays whatever happens to it
            elif self.admin_effective(aid, idx):
                state = False
        return state

    def positive(self, cid, n):
        c = self.checks[cid]
        e = c["revs"][n]
        return (self.present[e["idx"]] and (cid, n) not in self.redacted and not c["withdrawn"]
                and ("check", cid, n) not in self.conflict)

    def counted(self, claim):
        """V(S, current revision, claim) as verdict identities (cid, n, outcome), and whether the
        claim is counted only from an older policy, by the contract's counting rules applied to
        this universe."""
        if not self.s_published or self.s_current != 1:
            return set(), False
        now = self.flags
        groups, persistent = {}, set()
        for cid, c in self.checks.items():
            if not c["cur"]:
                continue
            n = c["cur"]
            e = c["revs"][n]
            if claim not in e["verdicts"]:
                continue
            if not (self.eligible(c["author"], self.table_at(self.seq_of(e["idx"])))
                    and self.eligible(c["author"], now)):
                continue
            if c["author"] == "201" and self.blocked_now():
                continue
            if e["policy"] not in ([P, P2] if now["p2"] else [P]):
                continue
            v = (cid, n, e["verdicts"][claim])
            if self.positive(cid, n):
                groups.setdefault(e["policy"], set()).add(v)
            elif v[2] != "confirmed":
                persistent.add(v)
        cur = P2 if now["p2"] else P
        if cur in groups:
            return set(groups[cur]) | persistent, False
        out = set().union(*groups.values()) if groups else set()
        return out | persistent, bool(groups)

    # ---- rulings and the latch rule (L1 to L3)
    def clears(self, ru):
        return self.present[ru["idx"]] and not ru["withdrawn"] and ru["idx"] not in self.ever_lost

    def open_episodes(self, rev, claim):
        return [ep for ep in self.episodes if ep["rev"] == rev and ep["claim"] == claim
                and not any(self.clears(r) for r in ep["rulings"])]

    def after_point(self, cause):
        rev = self.s_current
        for claim in self.claims:
            V, _ = self.counted(claim)
            if len({v[2] for v in V}) < 2:
                continue
            self.ever_conflict.add((rev, claim))
            opened = self.open_episodes(rev, claim)
            if opened:                                             # L1
                for ep in opened:
                    ep["witness"] |= V
                continue
            mine = [ep for ep in self.episodes if ep["rev"] == rev and ep["claim"] == claim]
            if mine:                                               # L3 (every episode cleared now)
                live = [r for ep in mine for r in ep["rulings"] if self.clears(r)]
                covered = set().union(*(r["covers"] for r in live))
                latest = max(live, key=lambda r: r["seq"])
                want = "confirmed" if latest["kind"] == "claim-supported" else "unsupported"
                if not any(v not in covered and v[2] != want for v in V):
                    continue
            self.episodes.append({"rev": rev, "claim": claim, "opened": self.next - 1, "cause": cause,
                                  "witness": set(V), "rulings": []})   # L2, L3

    def ruling(self, kind):
        idx = len(self.events)
        dis = {"subject": {"ref": self.sref, "blob": NB}, "claim": "C1"}
        self._add("777", rec("resolution", f"z{idx}", decision=kind, basis="b", disagreement=dis))
        seq = self.seq_of(idx)
        opened = self.open_episodes(1, "C1") if self.s_published else []
        self.expect_dec.append((seq, "resolution", bool(opened)))
        if not opened:
            return
        ru = {"kind": kind, "idx": idx, "seq": seq, "rev": 1, "withdrawn": False, "id": f"z{idx}"}
        cov = set(self.counted("C1")[0]) if self.s_current == 1 else set()
        for ep in opened:
            cov |= ep["witness"]
            ep["rulings"].append(ru)
        ru["covers"] = cov
        self.rulings.append(ru)

    # ---- S's assessment
    def claim_outcomes(self):
        """{claim: set of outcomes} after rulings, and the claims needing reassessment."""
        out, old = {}, []
        for claim in self.claims:
            V, older = self.counted(claim)
            live = [r for r in self.rulings if r["rev"] == self.s_current] if claim == "C1" else []
            if any(r["kind"] == "claim-unsupported" for r in live):
                out[claim] = {"unsupported"}           # permanent
            elif any(r["kind"] == "claim-supported" and self.clears(r) for r in live):
                out[claim] = {"confirmed"}
            elif V:
                out[claim] = {v[2] for v in V}
            if older:
                old.append(claim)                      # a ruling does not lift it
        return out, old

    def assess(self):
        out, old = self.claim_outcomes()
        if any(c not in out for c in self.claims):
            outcome = "none"
        else:
            outs = set().union(*out.values())
            outcome = "unsupported" if "unsupported" in outs else ("unknown" if "unknown" in outs else "confirmed")
        disputed = any(self.open_episodes(self.s_current, c) for c in self.claims)
        return outcome, disputed, old

    def ready(self):
        outcome, disputed, old = self.assess()
        return (self.s_current == 1 and not self.held() and outcome == "confirmed" and not disputed and not old)

    # ---- the operations
    def latest_admin(self, kinds):
        xs = [(aid, idx) for kind, aid, idx in self.blocks if kind in kinds]
        return xs[-1] if xs else None

    def apply(self, op):
        """Apply one operation (one timeline point); False if it does not apply in this state."""
        x = self.checks.get("kx")
        cur = x["revs"].get(x["cur"]) if x else None
        if op in ("xU", "xC", "xK", "xU2"):
            o = {"xU": "unsupported", "xC": "confirmed", "xK": "unknown", "xU2": "unsupported"}[op]
            self._check("kx", "201", {"C1": o}, P2 if op == "xU2" else P)
        elif op == "yU":
            self._check("ky", "401", {"C1": "unsupported"}, P)
        elif op in ("wdx", "awx"):
            if not x or not x["cur"] or x["withdrawn"]:
                return False
            if op == "wdx":
                self._add("201", rec("withdrawal", f"w{len(self.events)}", subject=f"check/kx.r{x['cur']}", reason="r"))
            else:
                self._add("900", rec("admin", f"a{len(self.events)}", action="withdraw", subject=f"check/kx.r{x['cur']}",
                                     reason="r"))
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
            self._check("kx", "201", cur["verdicts"], cur["policy"], same_rev=True)
        elif op in ("rpx", "rpb"):
            if op == "rpx":
                if not x or not self.unrepaired(("check", "kx", x["cur"])):
                    return False
                k, subj = ("check", "kx", x["cur"]), f"check/kx.r{x['cur']}"
            else:
                la = self.latest_admin(("block", "unblock"))
                if not la or not self.unrepaired(("admin", la[0])):
                    return False
                k, subj = ("admin", la[0]), f"admin/{la[0]}.r1"
            idx = len(self.events)
            self._add("900", rec("admin", f"a{idx}", action="repair-conflict", subject=subj, reason="r"))
            self.conflict[k]["repairs"].append(idx)
            self.repairs.append(idx)
        elif op == "rpL":
            if not self.repairs or not self.present[self.repairs[-1]]:
                return False
            self.avail(self.repairs[-1], False)
        elif op in ("avx", "avx+"):
            if not cur or self.present[cur["idx"]] == (op == "avx+"):
                return False
            self.avail(cur["idx"], op == "avx+")
        elif op in ("avn", "avn+"):
            i = self.checks["kc"]["revs"][1]["idx"]
            if self.present[i] == (op == "avn+"):
                return False
            self.avail(i, op == "avn+")
        elif op == "blk":
            aid = f"a{len(self.events)}"
            idx = len(self.events)
            self._add("900", rec("admin", aid, action="block-reviewer", account="201", reason="r"))
            self.blocks.append(("block", aid, idx))
        elif op == "unb":
            if not self.blocked_now():
                return False                           # refused (tested elsewhere); not a transition
            aid, idx = f"a{len(self.events)}", len(self.events)
            self._add("900", rec("admin", aid, action="unblock-reviewer", account="201", reason="r"))
            self.blocks.append(("unblock", aid, idx))
        elif op == "unbL":
            la = self.latest_admin(("unblock",))
            if not la or not self.present[la[1]]:
                return False
            self.avail(la[1], False)
        elif op == "cfb":
            la = self.latest_admin(("block", "unblock"))
            if not la:
                return False
            r = copy.deepcopy(self.events[la[1]]["record"])
            self._add("900", r)
            self.conflict_on(("admin", la[0]))
        elif op in ("Ralice", "Runk", "Rbob"):
            want = {"Ralice": "alice", "Runk": "unknown", "Rbob": "bob"}[op]
            if self.flags["x"] == want:
                return False
            self.new_table(x=want)
        elif op in ("Ract", "Ract-", "Rmo", "Rmo-"):
            f, v = ("act" if op.startswith("Ract") else "mo"), not op.endswith("-")
            if self.flags[f] == v:
                return False
            self.new_table(**{f: v})
        elif op in ("Rp2", "Rp1"):
            if self.flags["p2"] == (op == "Rp2"):
                return False
            self.new_table(p2=(op == "Rp2"))
        elif op == "Ry":
            if self.flags["y"]:
                return False
            self.new_table(y=True)
        elif op == "n2":
            if not self.s_published or self.s_current != 1:
                return False
            if self.stype == "idea-note":
                self._add("101", note("n1", rev=2, maps=["map-entry/m1.r1"]))
            else:
                self._add("101", map_entry("m2", rev=2))
            self.s_current = 2
        elif op == "pubN":
            if self.s_published:
                return False
            self.pub_subject()
        elif op == "m1r2":
            if self.m1_rev != 1:
                return False
            self._add("201", map_entry("m1", rev=2))
            self.m1_rev = 2
        elif op in ("snap", "unsnap"):
            if self.base != "C":
                return False
            idx = len(self.events)
            if op == "snap":
                ok = not self.member and self.ready()
                self._add("900", rec("snapshot", f"s{idx}", action="add", entry="map-entry/m2.r1", reason="r"))
                self.member = self.member or ok
            else:
                ok = self.member
                self._add("900", rec("snapshot", f"s{idx}", action="remove", entry="map-entry/m2.r1", reason="r"))
                self.member = False
            self.expect_dec.append((self.seq_of(idx), "snapshot", ok))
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
        if not self.s_published:
            return {"disputed": None, "outcome": None, "decisions": [list(d) for d in self.expect_dec],
                    "in_snapshot": None, "ever_conflict": False, "live_ruling": False}
        outcome, disputed, _ = self.assess()
        rev = self.s_current
        return {"disputed": disputed, "outcome": outcome, "decisions": [list(d) for d in self.expect_dec],
                "in_snapshot": (self.member and self.ready()) if self.base == "C" else None,
                "ever_conflict": any((rev, c) in self.ever_conflict for c in self.claims),
                "live_ruling": any(r["rev"] == rev and self.clears(r) for r in self.rulings)}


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
    """Every property G1 to G6, G8 and G9 that fails for this history; [] if none."""
    bad = []
    exp = w.expect()
    sid = f"{w.stype}/{w.sid}"
    for name, out in outs.items():
        if isinstance(out, Exception):
            bad.append(f"{name}: crashed: {out!r}")
            continue
        s = out["states"].get(sid)
        if exp["disputed"] is not None:
            if s is None:
                bad.append(f"{name}: {sid} missing")
                continue
            if s["disputed"] != exp["disputed"]:
                bad.append(f"{name}: G1 disputed {s['disputed']}, expected {exp['disputed']}")
            if not exp["ever_conflict"] and s["disputed"]:
                bad.append(f"{name}: G1a disputed although no conflict ever counted")
            if exp["ever_conflict"] and not exp["live_ruling"] and not s["disputed"]:
                bad.append(f"{name}: G1a not disputed although a conflict counted and no ruling clears")
            if s["outcome"] != exp["outcome"]:
                bad.append(f"{name}: G2 outcome {s['outcome']}, expected {exp['outcome']}")
            if s["disputed"] and s.get("builder_eligible"):
                bad.append(f"{name}: G4 disputed and builder-eligible")
            if exp["in_snapshot"] is not None and s["in_snapshot"] != exp["in_snapshot"]:
                bad.append(f"{name}: G9 in_snapshot {s['in_snapshot']}, expected {exp['in_snapshot']}")
        got = [[d["seq"], d["type"], d["accepted"]] for d in out["decisions"] if d["type"] in ("resolution", "snapshot")]
        if got != exp["decisions"]:
            bad.append(f"{name}: G3/G8 decisions {got}, expected {exp['decisions']}")
        p = parent_outs.get(name) if parent_outs else None
        if p is not None and not isinstance(p, Exception) and out["decisions"][:len(p["decisions"])] != p["decisions"]:
            bad.append(f"{name}: G5 an extension changed an earlier decision")
    if summary(outs["reducer"]) != summary(outs["oracle"]):
        bad.append("G6 the reducer and the oracle disagree")
    return bad


def variants_agree(env, out):
    """G7: event order, a duplicate delivery, an unpublished copy."""
    rng = random.Random(hashlib.sha256(json.dumps(env, sort_keys=True).encode()).hexdigest())
    e1 = copy.deepcopy(env)
    rng.shuffle(e1["events"])
    e2 = copy.deepcopy(env)
    e2["events"].append(copy.deepcopy(rng.choice(e2["events"])))
    e3 = copy.deepcopy(env)
    u = copy.deepcopy(rng.choice(e3["events"]))
    u.update(seq=env_next(env), event_id="unpub", published=False, present=False)
    e3["events"].append(u)
    bad = []
    for name, impl in IMPLS.items():
        base = summary(run(impl, env))
        for what, e in (("permuted", e1), ("duplicated", e2), ("unpublished copy", e3)):
            if summary(run(impl, e)) != base:
                bad.append(f"G7 {name}: {what} changes the output")
    return bad


def env_next(env):
    return 1 + max([e["seq"] for e in env["events"]] + [a["seq"] for a in env["availability"]]
                   + [t["from_seq"] for t in env["roles"]])


def histories(alphabet, bound, bases=("A", "B", "C")):
    """Every valid history of up to `bound` operations, in each base, parents before children."""
    for base in bases:
        frontier = [()]
        yield base, ()
        for _ in range(bound):
            nxt = []
            for ops in frontier:
                for op in alphabet:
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


def exhaustive(alphabet, bound, sample_variants=9, bases=("A", "B", "C")):
    """Run every history; return (count, failures as {key: (base, ops, violations)})."""
    cache = {}
    failures = {}
    count = 0
    for base, ops in histories(alphabet, bound, bases):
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
        text = gzip.decompress(f.read_bytes()).decode() if f.suffix == ".gz" else f.read_text()
        rows = [json.loads(l) for l in text.splitlines() if l.strip()] if ".jsonl" in f.name else [json.loads(text)]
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
                    elif "expect_resolutions" in fx and [[d["seq"], d["accepted"]] for d in out["decisions"]
                                                         if d["type"] == "resolution"] != fx["expect_resolutions"]:
                        bad.append(f"{tag}: {name} does not give the resolutions {fx['expect_resolutions']}")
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


CI_RUNS = [("full", 2), ("latch core", 4), ("admission", 4), ("blocking", 4)]
BASES = {"admission": ("C",)}          # admission needs the map-entry subject


def main(argv):
    quick, deep = "--quick" in argv, "--deep" in argv
    fails = 0

    def check(desc, ok, detail=""):
        nonlocal fails
        fails += not ok
        print(f"  {'ok  ' if ok else 'FAIL'}  {desc}" + ("" if ok else f": {str(detail)[:1500]}"))

    print("Research records: the latch rule, bounded exhaustive (tests/test_research_latch.py)")
    n, bad = fixture_tests()
    check(f"every one of the {n} permanent failing fixtures now gives the ground model's answer", n > 0 and not bad, bad)
    # The known limitation the contract names (REVIEW179-R4): a lone checker's own revision from
    # unsupported to confirmed opens no episode. Recorded, not endorsed: if this ever changes, the
    # contract's builder_eligible guard and this check change together, by review.
    w = build("A", ["avn", "xU", "xC"])
    outs = {name: run(impl, w.envelope()) for name, impl in IMPLS.items()}
    got = {name: (o["states"]["idea-note/n1"]["outcome"], o["states"]["idea-note/n1"]["disputed"],
                  o["states"]["idea-note/n1"]["builder_eligible"]) for name, o in outs.items()}
    check("known limitation, recorded: a lone checker's self-revision unsupported -> confirmed opens no episode "
          "(both implementations: confirmed, undisputed, builder_eligible)",
          all(v == ("confirmed", False, True) for v in got.values()), got)
    doc = (ROOT / "scripts" / "research_state.py").read_text()
    check("the contract forbids any authority from builder_eligible until the predecessor-verdict latch exists",
          "NO CONSUMER MAY USE builder_eligible FOR ANY AUTHORITY" in doc and "predecessor-verdict latch" in doc)
    runs = [(a, b - 1) for a, b in CI_RUNS] if quick else CI_RUNS + ([("full", 3)] if deep else [])
    for label, bound in runs:
        alphabet = ALPHABETS[label]
        t0 = time.time()
        bases = BASES.get(label, ("A", "B", "C"))
        count, failures = exhaustive(alphabet, bound, bases=bases)
        took = time.time() - t0
        detail = []
        for kinds, lst in sorted(failures.items()):
            base, ops, v = min(lst, key=lambda x: len(x[1]))
            detail.append(f"{len(lst)}x base {base} {list(ops)}: {v}")
        check(f"{label} alphabet ({len(alphabet)} operations), every history up to {bound} operations after "
              f"base{'s' if len(bases) > 1 else ''} {', '.join(bases)}: {count} histories, both implementations, G1 to G9 ({took:.0f} s)", not failures,
              "; ".join(detail))
    print(f"{'FAILED' if fails else 'passed'}: {fails} failure(s)")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
