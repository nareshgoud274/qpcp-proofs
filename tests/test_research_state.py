#!/usr/bin/env python3
"""Research records (lanes addendum, #176): the state reducer, scripts/research_state.py.

    python3 -I tests/test_research_state.py

Its contract is the module docstring of scripts/research_state.py (qpcp-research-state/4).

  1. Fixed traces: every R1 trace of the addendum (R1-1 to R1-15), the internal review of
     #179 (S1, both S2 cases, S3: the histories that gave wrong answers at f24ca30), and more.
  2. The independent oracle: tests/research_oracle.py was written from the contract alone by
     a separate agent that never saw scripts/research_state.py or these tests. Its fixed traces
     (tests/research_make_traces.py, 154 of them) are checked against the reducer. On random histories, the
     reducer and the oracle must agree on EVERY PREFIX.
  3. Properties across prefixes and variants (REVIEW179 section D), not relations between
     fields of one output:
       - upholding an objection never grants authority;
       - a decision computed on a prefix is the same in every extension (a refused steward
         decision is never authorised later, an accepted one never silently undone);
       - a replaced entry stays superseded until an accepted restore;
       - a conflicting record never clears a hold or grants authority;
       - duplicate delivery is idempotent; inconsistent seq, event ids or provenance are refused;
       - the result does not depend on delivery order, survives a JSON round trip, and is the
         same in fresh processes with different hash seeds;
       - an unpublished event is the same as no event; missing bytes remove only positive effects;
       - withdrawing or removing a positive check never increases eligibility.
  4. Mutations: each important guard is disabled in turn, and the suite must fail.
Minimised counterexamples are printed for any failure.
"""

import copy
import importlib.util
import json
import os
import random
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
fails = 0


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def check(desc, okay, detail=""):
    global fails
    fails += not okay
    print(f"  {'ok  ' if okay else 'FAIL'}  {desc}" + ("" if okay else f": {str(detail)[:600]}"))
    return okay


form = load("research_form", ROOT / "scripts" / "research_form.py")
STATE_PATH = ROOT / "scripts" / "research_state.py"
state = load("research_state", STATE_PATH)
T = load("test_research_helpers", ROOT / "tests" / "test_research.py")   # record builders only
rec, map_entry, note, check_rec, PROV, SRC = T.rec, T.map_entry, T.note, T.check_rec, T.PROV, T.SRC

POLICY = "qpcp-check/0-calibration"
TABLE0 = {"from_seq": 0, "provenance": "the initial table", "acting_for": {},
          "owners": {"101": "alice", "102": "alice", "201": "bob", "301": "carol", "302": "carol", "900": "maint",
                     "901": "maint", "777": "quinn"},
          "maintainers": ["900"], "maintainer_owner": "maint", "maintainer_operated": ["901"], "qualified": ["777"],
          "policy": POLICY, "policies": [POLICY]}
CORE = {"entries": ["map-entry/m1"], "provenance": "the test core"}


class Env:
    def __init__(self):
        self.events = []
        self.availability = []
        self.next = 0             # one seq space for events and availability changes
        self.roles = [copy.deepcopy(TABLE0)]
        self.core = None

    def add(self, author, r, blob=None, published=True, present=True):
        T.valid(r)
        blob = blob or ("%040x" % (len(self.events) + 1))
        self.events.append({"seq": self.next, "event_id": f"e{len(self.events)}", "author": author,
                            "blob": blob, "published": published, "present": present and published, "record": r})
        self.next += 1
        return blob

    def avail(self, index, present):
        """From now on (the next seq), event number `index`'s bytes are (un)available: an ordered fact."""
        self.availability.append({"seq": self.next, "event_id": self.events[index]["event_id"], "present": present})
        self.next += 1

    def envelope(self):
        return {"version": 4, "events": copy.deepcopy(self.events), "availability": copy.deepcopy(self.availability),
                "roles": copy.deepcopy(self.roles), "core": copy.deepcopy(self.core)}

    def out(self, mod=None):
        return (mod or state).reduce(self.envelope())

    def st(self, sid, mod=None):
        return self.out(mod)["states"][sid]


def confirmed(mod=None):
    """A map entry in the snapshot (the core), and a note citing it, each confirmed by carol (301)."""
    L = Env()
    mb = L.add("201", map_entry("m1"))
    L.add("301", check_rec("km1", "map-entry/m1.r1", mb, {"C1": "confirmed", "C2": "confirmed"}))
    L.add("900", rec("snapshot", "s1", action="add", entry="map-entry/m1.r1", reason="core"))
    nb = L.add("101", note("n1", maps=["map-entry/m1.r1"]))
    L.add("301", check_rec("kn1", "idea-note/n1.r1", nb, {"C1": "confirmed"}, maps=["map-entry/m1.r1"]))
    L.core = copy.deepcopy(CORE)
    return L, mb, nb


def dispute(rid, ref, blob, claims=("C1",)):
    return rec("dispute", rid, subject={"ref": ref, "blob": blob}, claims=list(claims), reason="r", provenance=PROV)


def resolution(rid, decision, dispute_ref=None, disagreement=None):
    extra = {"dispute": dispute_ref} if dispute_ref else {"disagreement": disagreement}
    return rec("resolution", rid, decision=decision, basis="b", **extra)


# ------------------------------------------------------------------ 1. fixed traces

def test_traces(mod=None):
    S = lambda L, sid="idea-note/n1": L.st(sid, mod)
    L, mb, nb = confirmed()
    s = S(L)
    check("1. baseline: a confirmed note, its map input in the snapshot, the core accepted: builder-eligible",
          s["builder_eligible"], s)

    L, mb, nb = confirmed()
    L.add("101", rec("withdrawal", "w1", subject="idea-note/n1.r1", reason="no longer pursued"))
    s = S(L)
    check("1. R1-1 confirmed, then withdrawn: withdrawn, not eligible", s["lifecycle"] == "withdrawn" and not s["builder_eligible"], s)
    L.add("101", note("n1", rev=2, maps=["map-entry/m1.r1"]))
    check("1. R1-1 ... and a later revision does not bypass the withdrawal", S(L)["revision"] == 1, S(L))

    L, mb, nb = confirmed()
    L.add("101", note("n1", rev=2, maps=["map-entry/m1.r1"]))
    s = S(L)
    check("1. R1-2 confirmed, then revised: revision 2 has no coverage", s["revision"] == 2 and s["coverage"] == "none"
          and not s["builder_eligible"], s)

    L, mb, nb = confirmed()
    L.add("201", dispute("d1", "idea-note/n1.r1", nb))
    L.add("201", map_entry("m1", rev=2))
    s = S(L)
    check("1. R1-3 dispute open, then the map input changes: disputed AND needs reassessment",
          s["disputed"] and s["needs_reassessment"] and not s["builder_eligible"], s)

    L, mb, nb = confirmed()
    L.add("201", dispute("d1", "idea-note/n1.r1", nb))
    L.add("302", check_rec("kn2", "idea-note/n1.r1", nb, {"C1": "confirmed"}, maps=["map-entry/m1.r1"]))
    check("1. R1-4 dispute open, a recheck confirms: still disputed", S(L)["disputed"], S(L))
    L.add("777", resolution("z1", "objection-rejected", "dispute/d1.r1"))
    s = S(L)
    check("1. R1-4 ... a qualified person rejects the objection: cleared, eligible", not s["disputed"] and s["builder_eligible"], s)

    L, mb, nb = confirmed()
    L.add("201", dispute("d1", "idea-note/n1.r1", nb))
    L.add("900", rec("admin", "m1", action="close-dispute", subject="dispute/d1.r1", reason="no expertise"))
    s = S(L)
    check("1. R1-5 administrative closure: not disputed, closed administratively, not eligible",
          not s["disputed"] and s["closed_administratively"] and not s["builder_eligible"], s)
    L.add("900", rec("admin", "m2", action="reopen-dispute", subject="dispute/d1.r1", reason="reopened"))
    s = S(L)
    check("1. R1-5 ... an authorised reopening: disputed again", s["disputed"] and not s["closed_administratively"], s)

    L = Env()
    nb = L.add("101", note("n1"))
    L.add("102", check_rec("k1", "idea-note/n1.r1", nb, {"C1": "confirmed"}))
    check("1. R1-6 the same owner checks through a second account: no coverage", S(L)["coverage"] == "none", S(L))

    L = Env()
    nb = L.add("900", note("n1"))
    L.add("901", check_rec("k1", "idea-note/n1.r1", nb, {"C1": "confirmed"}))
    check("1. R1-7 a maintainer-operated account checks the maintainer's note: no coverage", S(L)["coverage"] == "none", S(L))

    for first, second in (("confirmed", "unsupported"), ("unsupported", "confirmed")):
        L = Env()
        nb = L.add("101", note("n1"))
        L.add("201", check_rec("k1", "idea-note/n1.r1", nb, {"C1": first}))
        L.add("301", check_rec("k2", "idea-note/n1.r1", nb, {"C1": second}))
        check(f"1. R1-8 two eligible checks disagree ({first} first): disputed", S(L)["disputed"], S(L))
        L.add("201", rec("withdrawal", "w1", subject="check/k1.r1", reason="r"))
        check(f"1. R1-8 / S02 ... and withdrawing one check does not clear the disagreement ({first} first)",
              S(L)["disputed"], S(L))

    L, mb, nb = confirmed()
    L.add("201", note("x1", supersedes="idea-note/n1.r1"))
    check("1. R1-9 another account's `supersedes` is ignored", S(L)["lifecycle"] == "active", S(L))
    L.add("101", note("n2", supersedes="idea-note/n1.r1"))
    check("1. R1-9 ... the owner's supersedes it", S(L)["lifecycle"] == "superseded" and not S(L)["builder_eligible"], S(L))

    L, mb, nb = confirmed()
    L.add("101", note("n1", maps=["map-entry/m1.r1"]), blob="f" * 40)
    s = S(L)
    check("1. R1-10 the same revision with another blob: conflict, held, not eligible",
          s["lifecycle"] == "conflict" and s["hold"] and not s["builder_eligible"], s)

    L = Env()
    ab = L.add("201", map_entry("a"))
    L.add("301", check_rec("ka", "map-entry/a.r1", ab, {"C1": "confirmed", "C2": "confirmed"}))
    L.add("900", rec("snapshot", "s1", action="add", entry="map-entry/a.r1", reason="core"))
    L.add("201", map_entry("b"))
    L.add("900", rec("snapshot", "s2", action="replace", entry="map-entry/b.r1", replaces="map-entry/a.r1", reason="x"))
    o = L.out(mod)
    check("1. R1-11 a replacement by an unconfirmed entry is refused; the old one stays",
          o["states"]["map-entry/a"]["in_snapshot"] and not o["states"]["map-entry/b"]["in_snapshot"]
          and o["decisions"][-1]["accepted"] is False, o["decisions"])

    L = Env()
    ab = L.add("201", map_entry("a"))
    L.add("301", check_rec("ka", "map-entry/a.r1", ab, {"C1": "confirmed", "C2": "confirmed"}))
    L.add("900", rec("snapshot", "s1", action="add", entry="map-entry/a.r1", reason="core"))
    L.add("101", dispute("d1", "map-entry/a.r1", ab, ["C2"]))
    check("1. R1-12 a snapshot entry later disputed is not usable now", not L.st("map-entry/a", mod)["in_snapshot"])

    L, mb, nb = confirmed()
    L.roles.append(dict(copy.deepcopy(TABLE0), from_seq=len(L.events), provenance="policy 1 published",
                        policy="qpcp-check/1", policies=[POLICY, "qpcp-check/1"]))
    s = S(L)
    check("1. R1-13 a new policy: needs reassessment, not eligible", s["needs_reassessment"] and not s["builder_eligible"], s)
    L.add("302", check_rec("kn9", "idea-note/n1.r1", nb, {"C1": "confirmed"}, policy="qpcp-check/1",
                           maps=["map-entry/m1.r1"]))
    s = S(L)
    check("1. R1-13 / S06 ... a new-policy check on the note alone still leaves its map input (checked under the "
          "old policy) needing reassessment", s["needs_reassessment"], s)

    L, mb, nb = confirmed()
    L.add("900", rec("admin", "m1", action="redact", subject="idea-note/n1.r1", reason="a secret"))
    s = S(L)
    check("1. R1-14 redaction: a tombstone, not eligible", s["lifecycle"] == "redacted" and s["publication"] == "tombstone"
          and not s["builder_eligible"], s)

    L, mb, nb = confirmed()
    L.core = None
    s = S(L)
    check("1. R1-15 no core: not eligible, for that reason alone",
          s["blocking_reasons"] == ["the stage 0 core is not accepted"], s)

    # ---- the review of #179 (REVIEW179): the histories that were wrong at f24ca30
    L, mb, nb = confirmed()
    L.add("201", dispute("d1", "idea-note/n1.r1", nb))
    L.add("777", resolution("z1", "objection-upheld", "dispute/d1.r1"))
    s = S(L)
    check("1. REVIEW179 S1 upholding the objection does not restore eligibility: the claim is unsupported",
          not s["builder_eligible"] and s["outcome"] == "unsupported", s)

    L = Env()
    ab = L.add("201", map_entry("a"))
    L.add("900", rec("snapshot", "s1", action="add", entry="map-entry/a.r1", reason="early"))
    L.add("301", check_rec("ka", "map-entry/a.r1", ab, {"C1": "confirmed", "C2": "confirmed"}))
    o = L.out(mod)
    check("1. REVIEW179 S2a a refused add stays refused after a later confirming check",
          not o["states"]["map-entry/a"]["in_snapshot"] and o["decisions"][0]["accepted"] is False, o["decisions"])

    L = Env()
    ab = L.add("201", map_entry("a"))
    L.add("301", check_rec("ka", "map-entry/a.r1", ab, {"C1": "confirmed", "C2": "confirmed"}))
    bb = L.add("201", map_entry("b"))
    L.add("301", check_rec("kb", "map-entry/b.r1", bb, {"C1": "confirmed", "C2": "confirmed"}))
    L.add("900", rec("snapshot", "s1", action="add", entry="map-entry/a.r1", reason="a"))
    L.add("900", rec("snapshot", "s2", action="replace", entry="map-entry/b.r1", replaces="map-entry/a.r1", reason="b"))
    L.add("101", dispute("d1", "map-entry/b.r1", bb))
    o = L.out(mod)
    a = o["states"]["map-entry/a"]
    check("1. REVIEW179 S2b disputing the replacement does not resurrect the replaced entry",
          a["lifecycle"] == "superseded" and not a["in_snapshot"] and not o["states"]["map-entry/b"]["in_snapshot"], a)
    L.add("900", rec("snapshot", "s3", action="restore", entry="map-entry/a.r1", reason="restored"))
    a = L.st("map-entry/a", mod)
    check("1. REVIEW179 S2b ... an accepted restore re-admits it", a["lifecycle"] == "active" and a["in_snapshot"], a)

    L, mb, nb = confirmed()
    L.add("201", dispute("d1", "idea-note/n1.r1", nb))
    L.add("201", dispute("d1", "map-entry/m1.r1", mb), blob="e" * 40)
    o = L.out(mod)
    s = o["states"]["idea-note/n1"]
    check("1. REVIEW179 S3 a conflicting dispute revision does not move the dispute away: still disputed and held",
          s["disputed"] and s["hold"] and not s["builder_eligible"], s)
    L.add("900", rec("admin", "m9", action="repair-conflict", subject="dispute/d1.r1", reason="checked"))
    s = S(L)
    check("1. REVIEW179 S3 ... a repair lifts the hold, but the dispute stays open", s["disputed"] and not s["hold"], s)

    # ---- more of the contract
    L, mb, nb = confirmed()
    L.add("201", dispute("d1", "idea-note/n1.r1", nb))
    L.add("101", note("n1", rev=2, maps=["map-entry/m1.r1"]))
    check("1. a new revision does not clear a dispute", S(L)["disputed"], S(L))

    L, mb, nb = confirmed()
    L.add("201", note("n1", rev=2, maps=["map-entry/m1.r1"]))
    check("1. a revision by an account that is not the owner is ignored", S(L)["revision"] == 1, S(L))

    L, mb, nb = confirmed()
    L.add("201", dispute("d1", "idea-note/n1.r1", nb), published=False)
    check("1. an unpublished dispute has no effect", not S(L)["disputed"], S(L))
    L, mb, nb = confirmed()
    L.add("201", dispute("d1", "idea-note/n1.r1", nb), present=False)
    check("1. a published dispute whose bytes went missing stays open (restrictive)", S(L)["disputed"], S(L))
    L, mb, nb = confirmed()
    L.events[4]["present"] = False
    check("1. the note's confirming check, published then missing, no longer counts", S(L)["coverage"] == "none", S(L))

    L = Env()
    nb = L.add("101", note("n1"))
    L.add("401", check_rec("k1", "idea-note/n1.r1", nb, {"C1": "confirmed"}))
    check("1. a checker with unknown ownership is not eligible", S(L)["coverage"] == "none", S(L))
    L = Env()
    L.roles[0]["acting_for"] = {"201": ["101"]}
    nb = L.add("101", note("n1"))
    L.add("201", check_rec("k1", "idea-note/n1.r1", nb, {"C1": "confirmed"}))
    check("1. a checker acting for the author is not eligible", S(L)["coverage"] == "none", S(L))
    L = Env()
    nb = L.add("101", note("n1"))
    k = check_rec("k1", "idea-note/n1.r1", nb, {"C1": "confirmed"})
    k["sources"] = []
    L.add("201", k)
    check("1. a check that does not bind the subject's sources does not count", S(L)["coverage"] == "none", S(L))
    L = Env()
    L.roles.append(dict(copy.deepcopy(TABLE0), from_seq=2, provenance="carol is bob's", owners=dict(TABLE0["owners"], **{"301": "alice"})))
    nb = L.add("101", note("n1"))
    L.add("301", check_rec("k1", "idea-note/n1.r1", nb, {"C1": "confirmed"}))
    L.add("201", rec("withdrawal", "w0", subject="idea-note/n1.r1", reason="unrelated: refused"))
    check("1. a later roles table that makes the checker the author's owner removes the check's authority",
          S(L)["coverage"] == "none", S(L))

    L = Env()
    nb = L.add("101", note("n1"))
    L.add("201", check_rec("k1", "idea-note/n1.r1", nb, {"C1": "confirmed"}))
    L.add("301", check_rec("k2", "idea-note/n1.r1", nb, {"C1": "unsupported"}))
    dis = {"subject": {"ref": "idea-note/n1.r1", "blob": nb}, "claim": "C1"}
    L.add("201", resolution("z0", "claim-supported", disagreement=dis))
    check("1. a resolution from an account that is not qualified is refused", S(L)["disputed"], S(L))
    L.add("777", resolution("z1", "claim-supported", disagreement=dis))
    s = S(L)
    check("1. a qualified ruling for the claim clears the disagreement and confirms it",
          not s["disputed"] and s["outcome"] == "confirmed", s)
    L.add("777", rec("withdrawal", "w1", subject="resolution/z1.r1", reason="withdrawn"))
    check("1. ... and if that ruling is withdrawn, the disagreement is open again", S(L)["disputed"], S(L))

    L, mb, nb = confirmed()
    L.add("900", rec("admin", "b1", action="block-reviewer", account="301", reason="r"))
    check("1. blocking the checker removes its checks' authority now", S(L)["coverage"] == "none", S(L))
    L.add("900", rec("admin", "b2", action="unblock-reviewer", account="301", reason="r"))
    check("1. ... an accepted unblock restores it", S(L)["coverage"] == "complete", S(L))
    L.add("900", rec("admin", "b3", action="redact", subject="admin/b2.r1", reason="r"))
    check("1. ... and redacting the unblock undoes the unblock (its positive part)", S(L)["coverage"] == "none", S(L))

    L, mb, nb = confirmed()
    L.add("201", map_entry("m1", rev=2))
    s = S(L)
    check("1. S03 the map input changes revision: the note pends reassessment, and the core is no longer accepted",
          s["needs_reassessment"] and "the stage 0 core is not accepted" in s["blocking_reasons"], s)

    for bad, why in (({"seq": True}, "a boolean seq"), ({"seq": 0}, "a repeated seq"),
                     ({"event_id": "e0"}, "an event_id reused with different content"),
                     ({"author": "x"}, "a non-numeric author"), ({"published": False, "present": True}, "present without published")):
        L, mb, nb = confirmed()
        L.events[-1].update(bad)
        try:
            state.reduce(L.envelope()) if mod is None else mod.reduce(L.envelope())
            check(f"1. the envelope is refused: {why}", False, "accepted")
        except Exception as e:
            check(f"1. the envelope is refused: {why}", e.__class__.__name__ == "EnvelopeError", repr(e))
    L, mb, nb = confirmed()
    dup = copy.deepcopy(L.events[0])
    dup.update(seq=len(L.events), event_id="other", author="301")
    L.events.append(dup)
    try:
        (mod or state).reduce(L.envelope())
        check("1. the envelope is refused: the same record and blob from two authors", False, "accepted")
    except Exception as e:
        check("1. the envelope is refused: the same record and blob from two authors", e.__class__.__name__ == "EnvelopeError", e)


def test_review_r2(mod=None):
    """The internal review of revision 2 (REVIEW179-R2): R2-S4 to R2-S7, each as found, and around it."""
    S = lambda L, sid: L.st(sid, mod)
    refuse = lambda L: (lambda: (mod or state).reduce(L.envelope()))

    def two_entries():
        L = Env()
        b1 = L.add("201", map_entry("m1"))
        L.add("301", check_rec("km1", "map-entry/m1.r1", b1, {"C1": "confirmed", "C2": "confirmed"}))
        b2 = L.add("201", map_entry("m2"))
        L.add("301", check_rec("km2", "map-entry/m2.r1", b2, {"C1": "confirmed", "C2": "confirmed"}))   # event 3
        L.add("900", rec("snapshot", "s1", action="add", entry="map-entry/m1.r1", reason="r"))           # event 4
        L.add("900", rec("snapshot", "s2", action="replace", entry="map-entry/m2.r1",
                         replaces="map-entry/m1.r1", reason="r"))                                        # event 5
        return L

    # R2-S4: bytes missing NOW never rewrite a decision taken while they were present.
    L = two_entries()
    o = L.out(mod)
    check("R2-S4 baseline: m2 replaces m1; m1 superseded, m2 in the snapshot",
          [d["accepted"] for d in o["decisions"]] == [True, True] and o["states"]["map-entry/m1"]["lifecycle"] == "superseded"
          and o["states"]["map-entry/m2"]["in_snapshot"], o["decisions"])
    L.avail(3, False)                       # m2's confirming check goes missing, after the replacement
    o = L.out(mod)
    m1, m2 = o["states"]["map-entry/m1"], o["states"]["map-entry/m2"]
    check("R2-S4 m2's confirming check goes missing later: the replacement stays accepted and m1 stays superseded "
          "(no restore); m2 is no longer in the snapshot",
          [d["accepted"] for d in o["decisions"]] == [True, True] and m1["lifecycle"] == "superseded"
          and not m1["in_snapshot"] and not m2["in_snapshot"] and m2["coverage"] == "none", (o["decisions"], m1, m2))
    L.avail(3, True)
    check("R2-S4 ... and when those bytes are back, m2 is in the snapshot again, with nothing re-decided",
          S(L, "map-entry/m2")["in_snapshot"] and len(L.out(mod)["decisions"]) == 2, S(L, "map-entry/m2"))
    L = two_entries()
    L.avail(5, False)                       # the admitting (replacing) snapshot record goes missing
    o = L.out(mod)
    check("R2-S4 the replacing snapshot record's bytes go missing: m2 is not a member now, and m1's supersession stays",
          not o["states"]["map-entry/m2"]["snapshot_member"] and o["states"]["map-entry/m1"]["lifecycle"] == "superseded"
          and [d["accepted"] for d in o["decisions"]] == [True, True], o["states"])
    L = two_entries()
    L.events[3]["present"] = False          # missing FROM publication: then the replacement was never ready
    o = L.out(mod)
    check("R2-S4 contrast: a check whose bytes were missing when published never made m2 ready: the replacement "
          "is refused at its own prefix, and m1 stays", [d["accepted"] for d in o["decisions"]] == [True, False]
          and o["states"]["map-entry/m1"]["in_snapshot"], o["decisions"])

    L, mb, nb = confirmed()
    L.add("201", dispute("d1", "idea-note/n1.r1", nb))
    L.add("777", resolution("z1", "objection-upheld", "dispute/d1.r1"))
    s = S(L, "idea-note/n1")
    check("R2-S4 an upheld objection: closed, and C1 unsupported", not s["disputed"] and s["outcome"] == "unsupported", s)
    L.avail(len(L.events) - 1, False)       # the resolution's bytes go missing
    s = S(L, "idea-note/n1")
    check("R2-S4 ... its bytes go missing later: the closure is undone (disputed again), and the permanent "
          "'unsupported' survives", s["disputed"] and s["outcome"] == "unsupported" and not s["builder_eligible"], s)

    # Found by the v3 oracle comparison: a version with other bytes after a repair is a new conflict.
    L = Env()
    L.add("101", note("n2"))
    L.add("101", note("n2"), blob="%040x" % 999)
    L.add("900", rec("admin", "r1", action="repair-conflict", subject="idea-note/n2.r1", reason="checked"))
    check("a repaired conflict: the hold is lifted", not S(L, "idea-note/n2")["hold"], S(L, "idea-note/n2"))
    L.add("101", note("n2"), blob="%040x" % 998)
    s = S(L, "idea-note/n2")
    check("... a third version with other bytes after the repair: held again until a new repair", s["hold"], s)
    L.add("900", rec("admin", "r2", action="repair-conflict", subject="idea-note/n2.r1", reason="checked again"))
    check("... and a new repair lifts it", not S(L, "idea-note/n2")["hold"], S(L, "idea-note/n2"))

    # Directed cases from the v3 oracle's own readings (random histories rarely reach them), settled
    # from the contract text.
    L, mb, nb = confirmed()
    L.add("201", dispute("d1", "idea-note/n1.r1", nb))
    L.add("777", resolution("z1", "objection-rejected", "dispute/d1.r1"))
    j = len(L.events) - 1
    L.avail(j, False)
    L.avail(j, True)
    check("v3 reading R5: a rejecting resolution whose bytes went missing and came back never clears again",
          S(L, "idea-note/n1")["disputed"], S(L, "idea-note/n1"))
    L.add("777", resolution("z2", "objection-rejected", "dispute/d1.r1"))
    check("v3 reading R5 ... a replacement resolution can then be accepted and clears it",
          not S(L, "idea-note/n1")["disputed"], S(L, "idea-note/n1"))
    L = Env()
    nb = L.add("101", note("n1"))
    L.add("201", check_rec("k1", "idea-note/n1.r1", nb, {"C1": "confirmed"}), present=False)
    j = len(L.events) - 1
    L.add("301", check_rec("k2", "idea-note/n1.r1", nb, {"C1": "unsupported"}))
    L.avail(j, True)
    check("v3 reading R4: a confirming check whose bytes arrive after an unsupported one latches the disagreement",
          S(L, "idea-note/n1")["disputed"], S(L, "idea-note/n1"))
    L.avail(j, False)
    check("v3 reading R4 ... and the latch stays when those bytes go again", S(L, "idea-note/n1")["disputed"], S(L, "idea-note/n1"))
    L, mb, nb = confirmed()
    dup = copy.deepcopy(L.events[4])
    dup.update(seq=L.next, event_id="dup")
    L.next += 1
    L.events.append(dup)
    L.availability.append({"seq": L.next, "event_id": "dup", "present": False})
    L.next += 1
    check("v3 reading R3: an availability change naming a duplicate delivery applies to the same bytes",
          S(L, "idea-note/n1")["coverage"] == "none", S(L, "idea-note/n1"))
    L = Env()
    nb = L.add("101", note("n1"))
    r = check_rec("k1", "idea-note/n1.r1", nb, {"C1": "confirmed"})
    L.add("201", r, blob="%040x" % 777, published=False)
    L.add("201", copy.deepcopy(r), blob="%040x" % 777)
    check("contract: an unpublished delivery never shadows a later published delivery of the same bytes (P4)",
          S(L, "idea-note/n1")["coverage"] == "complete", S(L, "idea-note/n1"))
    L, mb, nb = confirmed()
    L.roles[0]["extra"] = 1
    try:
        refuse(L)()
        check("contract: a roles table with an unknown field is refused", False, "accepted")
    except Exception as e:
        check("contract: a roles table with an unknown field is refused", e.__class__.__name__ == "EnvelopeError", repr(e))

    # R2-S5: a maintainer-operated account never counts, whoever owns the subject.
    L = Env()
    mb = L.add("201", map_entry("m1"))
    L.add("901", check_rec("km1", "map-entry/m1.r1", mb, {"C1": "confirmed", "C2": "confirmed"}))
    L.add("900", rec("snapshot", "s1", action="add", entry="map-entry/m1.r1", reason="r"))
    nb = L.add("101", note("n1", maps=["map-entry/m1.r1"]))
    L.add("901", check_rec("kn1", "idea-note/n1.r1", nb, {"C1": "confirmed"}, maps=["map-entry/m1.r1"]))
    L.core = copy.deepcopy(CORE)
    o = L.out(mod)
    check("R2-S5 the maintainer-operated 901 checks Bob's map entry and Alice's note: no coverage, the snapshot "
          "refuses the entry, the note is not builder-eligible",
          o["states"]["map-entry/m1"]["coverage"] == "none" and not o["states"]["map-entry/m1"]["in_snapshot"]
          and o["states"]["idea-note/n1"]["coverage"] == "none" and not o["states"]["idea-note/n1"]["builder_eligible"],
          o["states"])

    # R2-S6: a known co-author checks through another account of the same owner.
    L = Env()
    nb = L.add("101", note("n1", coauthors=["302"]))
    L.add("301", check_rec("k1", "idea-note/n1.r1", nb, {"C1": "confirmed"}))
    check("R2-S6 co-author 302 is carol's; carol's 301 checks: no coverage", S(L, "idea-note/n1")["coverage"] == "none",
          S(L, "idea-note/n1"))
    L = Env()
    nb = L.add("101", note("n1", coauthors=["401"]))
    L.add("301", check_rec("k1", "idea-note/n1.r1", nb, {"C1": "confirmed"}))
    check("R2-S6 a co-author whose owner is unknown: the check is not counted (independence is not assumed)",
          S(L, "idea-note/n1")["coverage"] == "none", S(L, "idea-note/n1"))
    L = Env()
    L.roles[0]["acting_for"] = {"301": ["201"]}
    nb = L.add("101", note("n1", coauthors=["201"]))
    L.add("301", check_rec("k1", "idea-note/n1.r1", nb, {"C1": "confirmed"}))
    check("R2-S6 a checker acting for a co-author: not counted", S(L, "idea-note/n1")["coverage"] == "none",
          S(L, "idea-note/n1"))
    L = Env()
    nb = L.add("101", note("n1", coauthors=["201"]))
    L.add("301", check_rec("k1", "idea-note/n1.r1", nb, {"C1": "confirmed"}))
    check("R2-S6 control: a co-author with a known, different owner leaves carol's check counted",
          S(L, "idea-note/n1")["coverage"] == "complete", S(L, "idea-note/n1"))

    # R2-S7: malformed authority tables fail closed, before replay.
    bad_tables = {
        "qualified a string containing the account": ("qualified", "17770"),
        "maintainers a string": ("maintainers", "900"),
        "maintainer_operated not distinct": ("maintainer_operated", ["901", "901"]),
        "maintainer_operated with a number": ("maintainer_operated", [901]),
        "owners a list": ("owners", ["101"]),
        "an owner that is not a string": ("owners", {"101": 1}),
        "an owner key that is not an account id": ("owners", {"x": "alice"}),
        "acting_for a list value that is a string": ("acting_for", {"201": "101"}),
        "acting_for a list": ("acting_for", []),
        "policies a string": ("policies", "qpcp-check/0-calibration"),
        "policy not in policies": ("policy", "other"),
        "an empty maintainer_owner": ("maintainer_owner", ""),
        "a boolean from_seq": ("from_seq", False),
        "an empty provenance": ("provenance", ""),
    }
    for why, (field, value) in bad_tables.items():
        L, mb, nb = confirmed()
        L.roles[0][field] = value
        try:
            refuse(L)()
            check(f"R2-S7 refused before replay: {why}", False, "accepted")
        except Exception as e:
            check(f"R2-S7 refused before replay: {why}", e.__class__.__name__ == "EnvelopeError", repr(e))
    L, mb, nb = confirmed()
    L.add("201", dispute("d1", "idea-note/n1.r1", nb))
    L.roles[0]["qualified"] = "17770"
    L.add("777", resolution("z1", "objection-rejected", "dispute/d1.r1"))
    try:
        refuse(L)()
        check("R2-S7 the review's case: 'qualified' as the string 17770, then 777 rejects an objection: refused", False,
              "accepted")
    except Exception as e:
        check("R2-S7 the review's case: 'qualified' as the string 17770, then 777 rejects an objection: refused",
              e.__class__.__name__ == "EnvelopeError", repr(e))
    bad_core = {"provenance": 5, "entries": ["map-entry/m1"]}
    L, mb, nb = confirmed()
    L.core = bad_core
    try:
        refuse(L)()
        check("R2-S7 a core whose provenance is not a string: refused", False, "accepted")
    except Exception as e:
        check("R2-S7 a core whose provenance is not a string: refused", e.__class__.__name__ == "EnvelopeError", repr(e))
    bad_avail = {
        "names no event": {"event_id": "nope"},
        "comes before its event": {"seq": 0},
        "a boolean seq": {"seq": True},
        "present not a boolean": {"present": 0},
        "an extra field": {"why": "x"},
        "shares a seq with an event": {"seq": 1},
    }
    for why, change in bad_avail.items():
        L, mb, nb = confirmed()
        L.avail(1, False)
        L.availability[-1].update(change)
        try:
            refuse(L)()
            check(f"availability change refused: {why}", False, "accepted")
        except Exception as e:
            check(f"availability change refused: {why}", e.__class__.__name__ == "EnvelopeError", repr(e))
    L, mb, nb = confirmed()
    env = L.envelope()
    env["version"] = 3
    try:
        (mod or state).reduce(env)
        check("a version 3 envelope is refused (no silent reading under the old contract)", False, "accepted")
    except Exception as e:
        check("a version 3 envelope is refused (no silent reading under the old contract)",
              e.__class__.__name__ == "EnvelopeError", repr(e))


def test_review_r3(mod=None):
    """The internal review of revision 3 (REVIEW179-R3): R3-S8 as found, and one directed trace for
    each defect class the bounded exhaustive search (tests/test_research_latch.py) found before the
    fix, each a transition of the contract's inventory."""
    S = lambda L, sid="idea-note/n1": L.st(sid, mod)
    dis = lambda nb: {"subject": {"ref": "idea-note/n1.r1", "blob": nb}, "claim": "C1"}
    P2 = "qpcp-check/1-trial"

    # R3-S8 (T4): a check becoming usable on unblock latches its disagreement.
    L, mb, nb = confirmed()
    L.add("900", rec("admin", "block", action="block-reviewer", account="201", reason="hold"))
    L.add("201", check_rec("negative", "idea-note/n1.r1", nb, {"C1": "unsupported"}, maps=["map-entry/m1.r1"]))
    L.add("900", rec("admin", "unblock", action="unblock-reviewer", account="201", reason="released"))
    s = S(L)
    check("R3-S8 an unblock that makes a disagreement count latches it", s["disputed"] and not s["builder_eligible"], s)
    L.add("201", check_rec("negative", "idea-note/n1.r1", nb, {"C1": "confirmed"}, rev=2, maps=["map-entry/m1.r1"]))
    s = S(L)
    check("R3-S8 ... a later revision of the check to confirmed does not clear it", s["disputed"] and not s["builder_eligible"], s)
    L.add("777", resolution("z1", "claim-supported", disagreement=dis(nb)))
    s = S(L)
    check("R3-S8 ... a qualified ruling clears it: eligible", not s["disputed"] and s["builder_eligible"], s)

    # T6: a check published before its subject; the subject's publication latches.
    L = Env()
    mb = L.add("201", map_entry("m1"))
    L.add("301", check_rec("km1", "map-entry/m1.r1", mb, {"C1": "confirmed", "C2": "confirmed"}))
    L.add("900", rec("snapshot", "s1", action="add", entry="map-entry/m1.r1", reason="core"))
    nb = "%040x" % 0xA11CE
    L.add("301", check_rec("kn1", "idea-note/n1.r1", nb, {"C1": "confirmed"}, maps=["map-entry/m1.r1"]))
    L.add("201", check_rec("kx", "idea-note/n1.r1", nb, {"C1": "unsupported"}, maps=["map-entry/m1.r1"]))
    L.add("101", note("n1", maps=["map-entry/m1.r1"]), blob=nb)
    L.core = copy.deepcopy(CORE)
    s = S(L)
    check("R3 orphan checks: the subject's publication latches their disagreement", s["disputed"], s)

    # L3: a ruling, then a new disagreeing verdict it never saw: a new episode, a second ruling.
    L, mb, nb = confirmed()
    L.add("201", check_rec("kx", "idea-note/n1.r1", nb, {"C1": "unsupported"}, maps=["map-entry/m1.r1"]))
    L.add("777", resolution("z1", "claim-supported", disagreement=dis(nb)))
    check("R3 L3 baseline: the ruling clears the episode", not S(L)["disputed"], S(L))
    L.add("201", check_rec("kx", "idea-note/n1.r1", nb, {"C1": "confirmed"}, rev=2, maps=["map-entry/m1.r1"]))
    check("R3 L3 a new verdict agreeing with the ruling opens nothing", not S(L)["disputed"], S(L))
    L.add("201", check_rec("kx", "idea-note/n1.r1", nb, {"C1": "unsupported"}, rev=3, maps=["map-entry/m1.r1"]))
    s = S(L)
    check("R3 L3 a new disagreeing verdict the ruling never saw opens a new episode", s["disputed"] and not s["builder_eligible"], s)
    L.add("777", resolution("z2", "claim-supported", disagreement=dis(nb)))
    o = L.out(mod)
    check("R3 L3 ... a second ruling is accepted and clears it",
          o["decisions"][-1]["accepted"] and not o["states"]["idea-note/n1"]["disputed"], o["decisions"][-1])
    L.add("777", resolution("z3", "claim-supported", disagreement=dis(nb)))
    o = L.out(mod)
    check("R3 a ruling with no open episode is refused", not o["decisions"][-1]["accepted"], o["decisions"][-1])

    # No re-latch by an unrelated event: a covered verdict counting again after a block and an unblock.
    L, mb, nb = confirmed()
    L.add("201", check_rec("kx", "idea-note/n1.r1", nb, {"C1": "unsupported"}, maps=["map-entry/m1.r1"]))
    L.add("777", resolution("z1", "claim-supported", disagreement=dis(nb)))
    L.add("900", rec("admin", "block", action="block-reviewer", account="201", reason="hold"))
    L.add("900", rec("admin", "unblock", action="unblock-reviewer", account="201", reason="released"))
    s = S(L)
    check("R3 a covered verdict counting again after an unblock does not re-latch", not s["disputed"] and s["builder_eligible"], s)

    # T5: a roles table taking effect after the last event (a point that is no event) makes a
    # persisting negative count: its check's policy becomes known.
    L, mb, nb = confirmed()
    L.add("201", check_rec("kx", "idea-note/n1.r1", nb, {"C1": "unsupported"}, policy=P2, maps=["map-entry/m1.r1"]))
    L.avail(len(L.events) - 1, False)
    check("R3 roles baseline: a negative under an unknown policy does not count", not S(L)["disputed"], S(L))
    t = copy.deepcopy(TABLE0)
    t.update(from_seq=L.next, provenance="P2 known", policies=[POLICY, P2])
    L.roles.append(t)
    L.next += 1
    s = S(L)
    check("R3 roles a table taking effect after the last event latches the disagreement it makes count",
          s["disputed"] and not s["builder_eligible"], s)
    L.roles.append(dict(copy.deepcopy(TABLE0), from_seq=L.next, provenance="P2 dropped"))
    L.next += 1
    check("R3 roles ... and it stays latched when the policy is dropped again", S(L)["disputed"], S(L))

    # A table whose from_seq equals an event's seq: its point comes just before that event, so a
    # ruling at that seq sees (and clears) the episode the table opened.
    L, mb, nb = confirmed()
    L.add("201", check_rec("kx", "idea-note/n1.r1", nb, {"C1": "unsupported"}, policy=P2, maps=["map-entry/m1.r1"]))
    L.avail(len(L.events) - 1, False)
    t = copy.deepcopy(TABLE0)
    t.update(from_seq=L.next, provenance="P2 known", policies=[POLICY, P2])
    L.roles.append(t)
    L.add("777", resolution("z1", "claim-supported", disagreement=dis(nb)))
    o = L.out(mod)
    check("R3 roles a table at a ruling's own seq opens its episode first: the ruling is accepted and clears it",
          o["decisions"][-1]["accepted"] and not o["states"]["idea-note/n1"]["disputed"], o["decisions"][-1])

    # v4.1: a ruling on a claim does not lift older-policy reassessment (found by the extended
    # universe: the reducer and the oracle had disagreed here since version 3).
    L, mb, nb = confirmed()
    L.add("201", check_rec("kx", "idea-note/n1.r1", nb, {"C1": "unsupported"}, maps=["map-entry/m1.r1"]))
    L.add("777", resolution("z1", "claim-supported", disagreement=dis(nb)))
    t = copy.deepcopy(TABLE0)
    t.update(from_seq=L.next, provenance="P2 current", policy=P2, policies=[POLICY, P2])
    L.roles.append(t)
    L.next += 1
    s = S(L)
    check("R3 a ruling does not lift reassessment of a claim counted only under older policies",
          any("C1" in x and "older policy" in x for x in s["reassessment_reasons"]) and not s["disputed"]
          and not s["builder_eligible"], s)

    # T7: removing a current-policy verdict exposes an older-policy disagreeing one.
    L, mb, nb = confirmed()
    t = copy.deepcopy(TABLE0)
    t.update(from_seq=L.next, provenance="P2 current", policy=P2, policies=[POLICY, P2])
    L.roles.append(t)
    L.next += 1
    L.add("201", check_rec("kx", "idea-note/n1.r1", nb, {"C1": "unsupported"}, policy=P2, maps=["map-entry/m1.r1"]))
    check("R3 T7 baseline: the current-policy verdict alone counts: no conflict", not S(L)["disputed"], S(L))
    L.avail(len(L.events) - 1, False)
    s = S(L)
    check("R3 T7 its bytes go missing: the persisting negative and the older confirmation conflict: latched", s["disputed"], s)


# ------------------------------------------------------------------ 2. the oracle and its traces

ORACLE_PATH = ROOT / "tests" / "research_oracle.py"
TRACES_PATH = ROOT / "tests" / "research_make_traces.py"
FIELDS = ("revision", "lifecycle", "coverage", "outcome", "disputed", "closed_administratively", "needs_reassessment",
          "hold", "in_snapshot", "snapshot_member", "builder_eligible")


def summary(out):
    if isinstance(out, Exception):
        return ("error", out.__class__.__name__)
    return ({sid: tuple(s[f] for f in FIELDS) for sid, s in out["states"].items()},
            tuple((d["seq"], d["accepted"]) for d in out["decisions"]), tuple(out["holds"]))


def run(mod, env):
    try:
        return mod.reduce(copy.deepcopy(env)) if hasattr(mod, "reduce") else mod.oracle(copy.deepcopy(env))
    except Exception as e:
        return e


def matches_expect(out, expect):
    if expect.get("envelope_error"):
        return isinstance(out, Exception) and out.__class__.__name__ == "EnvelopeError"
    if isinstance(out, Exception):
        return False
    for k, v in expect.items():
        if k == "decisions":
            got = {d["seq"]: d for d in out["decisions"]}
            if any(d["seq"] not in got or any(got[d["seq"]].get(f) != d[f] for f in d) for d in v):
                return False
        elif k == "holds":
            if sorted(v) != sorted(out["holds"]):
                return False
        elif k == "states":
            if any(sid not in out["states"] or any(out["states"][sid].get(f) != x for f, x in want.items())
                   for sid, want in v.items()) or (v == {} and out["states"] != {}):
                return False
        elif k in out["states"] or isinstance(v, dict):
            s = out["states"].get(k)
            if s is None or any(s.get(f) != x for f, x in v.items()):
                return False
        else:
            return False
    return True


def test_oracle_traces(mod=None):
    mod = mod or state
    if not TRACES_PATH.exists():
        return check("2. the oracle's fixed traces exist", False, TRACES_PATH)
    traces = load("research_make_traces", TRACES_PATH).traces()
    bad = []
    n = 0
    for t in traces:
        if "not_expressible" in t:
            continue
        n += 1
        if not matches_expect(run(mod, t["envelope"]), t["expect"]):
            bad.append(t["name"])
    check(f"2. the reducer meets every expectation in the oracle's {n} fixed traces", not bad, bad)


# ------------------------------------------------------------------ 3. random histories

ACCOUNTS = ["101", "102", "201", "301", "302", "401", "900", "901", "777"]


def random_env(rng, n):
    L = Env()
    subjects = {}                       # (type, id) -> [owner, current rev, blob]
    records = []                        # every event added: for conflicts, withdrawals and duplicates
    if rng.random() < 0.35:
        t = copy.deepcopy(TABLE0)
        t["from_seq"] = rng.randint(1, max(1, n))
        t["provenance"] = "a roles change"
        change = rng.choice(["policy", "owner", "maintainer", "qualified", "acting"])
        if change == "policy":
            t["policy"], t["policies"] = "qpcp-check/1", [POLICY, "qpcp-check/1"]
        elif change == "owner":
            t["owners"]["301"] = "bob"
        elif change == "maintainer":
            t["maintainers"] = ["901"]
        elif change == "qualified":
            t["qualified"] = []
        else:
            t["acting_for"] = {"301": ["201"]}
        L.roles.append(t)
    L.core = rng.choice([None, copy.deepcopy(CORE), copy.deepcopy(CORE), copy.deepcopy(CORE),
                         {"entries": ["map-entry/m1", "map-entry/m2"], "provenance": "two"}])
    pick = lambda xs: rng.choice(xs)
    if rng.random() < 0.7:
        # A coherent start, so that authority-granting paths are reached: a confirmed core entry in the
        # snapshot, and a confirmed note citing it. Random operations then perturb it.
        mb = L.add("201", map_entry("m1"))
        subjects[("map-entry", "m1")] = ["201", 1, mb]
        L.add("301", check_rec("km1", "map-entry/m1.r1", mb, {"C1": "confirmed", "C2": "confirmed"}))
        L.add("900", rec("snapshot", "s0", action="add", entry="map-entry/m1.r1", reason="core"))
        if rng.random() < 0.5:
            mb2 = L.add("201", map_entry("m2"))
            subjects[("map-entry", "m2")] = ["201", 1, mb2]
            L.add("302", check_rec("km2", "map-entry/m2.r1", mb2, {"C1": "confirmed", "C2": "confirmed"}))
        nb = L.add("101", note("n1", maps=["map-entry/m1.r1"], claims=("C1", "C2")))
        subjects[("idea-note", "n1")] = ["101", 1, nb]
        L.add("301", check_rec("kn1", "idea-note/n1.r1", nb, {"C1": "confirmed", "C2": "confirmed"}, maps=["map-entry/m1.r1"]))
        n = max(0, n - 6)
    for i in range(n):
        op = rng.choice(["map", "map", "note", "note", "revise", "check", "check", "check", "check", "dispute",
                         "resolution", "resolution", "withdraw", "admin", "snapshot", "snapshot", "snapshot", "conflict",
                         "duplicate", "check", "snapshot", "availability", "availability"])
        pub = rng.random() > 0.08
        pres = pub and rng.random() > 0.06
        try:
            if op == "map":
                mid = pick(["m1", "m2"])
                if ("map-entry", mid) in subjects:
                    continue
                who = pick(["201", "201", "301", "101"])
                b = L.add(who, map_entry(mid), published=pub, present=pres)
                subjects[("map-entry", mid)] = [who, 1, b]
            elif op == "note":
                nid = pick(["n1", "n2"])
                if ("idea-note", nid) in subjects:
                    continue
                maps = [f"map-entry/{k[1]}.r{v[1]}" for k, v in subjects.items() if k[0] == "map-entry" and rng.random() < 0.6]
                extra = {"supersedes": "idea-note/n1.r1"} if nid == "n2" and rng.random() < 0.2 else {}
                who = pick(["101", "101", "201"])
                b = L.add(who, note(nid, maps=maps, claims=("C1", "C2"), **extra), published=pub, present=pres)
                subjects[("idea-note", nid)] = [who, 1, b]
            elif op == "revise" and subjects:
                key = pick(sorted(subjects))
                owner, cur, _ = subjects[key]
                who = owner if rng.random() < 0.85 else pick(ACCOUNTS[:5])
                r = map_entry(key[1], rev=cur + 1) if key[0] == "map-entry" else note(key[1], rev=cur + 1, claims=("C1", "C2"))
                b = L.add(who, r, published=pub, present=pres)
                if who == owner and pub:
                    subjects[key] = [owner, cur + 1, b]
            elif op == "check" and subjects:
                key = pick(sorted(subjects))
                owner, cur, b = subjects[key]
                claims = ["C1", "C2"] if rng.random() < 0.8 else [pick(["C1", "C2"])]
                v = {c: rng.choice(["confirmed"] * 7 + ["unsupported", "unknown"]) for c in claims}
                maps = []
                if key[0] == "idea-note":
                    for e in L.events:
                        r = e["record"]
                        if (r["type"], r["id"], r["revision"]) == (key[0], key[1], cur) and e["blob"] == b:
                            maps = r["map_entries"]
                pol = POLICY if rng.random() < 0.8 else "qpcp-check/1"
                k = check_rec(f"k{i}", f"{key[0]}/{key[1]}.r{cur}", b, v, policy=pol, maps=maps)
                if rng.random() < 0.07:
                    k["sources"] = []
                L.add(pick(["301", "301", "302", "201", "101", "401", "901"]), k, published=pub, present=pres)
            elif op == "dispute" and subjects:
                key = pick(sorted(subjects))
                owner, cur, b = subjects[key]
                L.add(pick(["201", "301", "101"]), dispute(f"d{i}", f"{key[0]}/{key[1]}.r{cur}", b), published=pub, present=pres)
            elif op == "resolution":
                ds = [e for e in L.events if e["record"]["type"] == "dispute"]
                who = "777" if rng.random() < 0.85 else pick(["201", "900"])
                if ds and rng.random() < 0.6:
                    d = pick(ds)["record"]
                    L.add(who, resolution(f"z{i}", pick(["objection-upheld", "objection-rejected"]),
                                          f"dispute/{d['id']}.r{d['revision']}"), published=pub, present=pres)
                elif subjects:
                    key = pick(sorted(subjects))
                    owner, cur, b = subjects[key]
                    dis = {"subject": {"ref": f"{key[0]}/{key[1]}.r{cur}", "blob": b}, "claim": pick(["C1", "C2"])}
                    L.add(who, resolution(f"z{i}", pick(["claim-supported", "claim-unsupported"]), disagreement=dis),
                          published=pub, present=pres)
            elif op == "withdraw" and L.events:
                e = pick(L.events)
                r = e["record"]
                who = e["author"] if rng.random() < 0.8 else pick(ACCOUNTS)
                L.add(who, rec("withdrawal", f"w{i}", subject=f"{r['type']}/{r['id']}.r{r['revision']}", reason="r"),
                      published=pub, present=pres)
            elif op == "admin":
                a = pick(["redact", "withdraw", "close-dispute", "reopen-dispute", "block-reviewer", "unblock-reviewer",
                          "repair-conflict"])
                who = "900" if rng.random() < 0.85 else pick(["901", "201"])
                if a in ("block-reviewer", "unblock-reviewer"):
                    r = rec("admin", f"a{i}", action=a, account=pick(["301", "302", "201"]), reason="r")
                elif a in ("close-dispute", "reopen-dispute"):
                    ds = [e["record"] for e in L.events if e["record"]["type"] == "dispute"]
                    if not ds:
                        continue
                    d = pick(ds)
                    r = rec("admin", f"a{i}", action=a, subject=f"dispute/{d['id']}.r{d['revision']}", reason="r")
                elif a == "repair-conflict":
                    if not records:
                        continue
                    t_ = pick(records)["record"]
                    r = rec("admin", f"a{i}", action=a, subject=f"{t_['type']}/{t_['id']}.r{t_['revision']}", reason="r")
                else:
                    if not L.events:
                        continue
                    t_ = pick(L.events)["record"]
                    r = rec("admin", f"a{i}", action=a, subject=f"{t_['type']}/{t_['id']}.r{t_['revision']}", reason="r")
                L.add(who, r, published=pub, present=pres)
            elif op == "snapshot":
                maps = [f"map-entry/{k[1]}.r{v[1]}" for k, v in subjects.items() if k[0] == "map-entry"]
                if not maps:
                    continue
                a = pick(["add", "add", "replace", "remove", "restore"])
                extra = {"replaces": pick(maps)} if a == "replace" else {}
                who = "900" if rng.random() < 0.9 else pick(["901", "777"])
                L.add(who, rec("snapshot", f"p{i}", action=a, entry=pick(maps), reason="r", **extra), published=pub, present=pres)
            elif op == "conflict" and L.events:
                # A second version of an accepted record, usually saying something different.
                e = pick(L.events)
                r = copy.deepcopy(e["record"])
                if rng.random() < 0.75:
                    refs = [f"{k[0]}/{k[1]}.r{v[1]}" for k, v in subjects.items()]
                    if r["type"] in ("dispute", "check") and refs:
                        other = pick(refs)
                        key = tuple(other.rsplit(".r", 1)[0].split("/", 1))
                        r["subject"] = {"ref": other, "blob": subjects[key][2]}
                    elif r["type"] == "resolution":
                        r["decision"] = {"objection-upheld": "objection-rejected", "objection-rejected": "objection-upheld",
                                         "claim-supported": "claim-unsupported",
                                         "claim-unsupported": "claim-supported"}[r["decision"]]
                    elif r["type"] == "snapshot" and r["action"] in ("add", "remove", "restore"):
                        r["action"] = pick(["add", "remove", "restore"])
                    elif r["type"] == "admin" and "account" in r:
                        r["action"] = pick(["block-reviewer", "unblock-reviewer"])
                    elif r["type"] in ("map-entry", "idea-note"):
                        r["title"] = "a different title"
                L.add(e["author"], r, blob="%040x" % (10 ** 6 + i), published=pub, present=pres)
                records.append(L.events[-1])
            elif op == "availability" and any(e["published"] for e in L.events):
                # an ordered change: a published event's bytes go missing, or come back (R2-S4)
                j = pick([k for k, e in enumerate(L.events) if e["published"]])
                L.avail(j, rng.random() < 0.3)
            elif op == "duplicate" and L.events:
                e = copy.deepcopy(pick(L.events))
                L.events.append(e)          # the same delivery again: same event_id, same seq
        except form.FormError:
            pass
    return L


def prefixes(env):
    evs = sorted(env["events"], key=lambda e: (e["seq"], e["event_id"]))
    seen, uniq = set(), []
    for e in evs:
        if e["event_id"] not in seen:
            seen.add(e["event_id"])
            uniq.append(e)
    changes = env.get("availability", [])
    for i in range(len(uniq) + 1):
        # The prefix holds the availability changes made before the next event: facts as they were then.
        cut = uniq[i]["seq"] if i < len(uniq) else None
        kept = [a for a in changes if cut is None or a["seq"] < cut]
        yield i, uniq[i - 1] if i else None, dict(env, events=copy.deepcopy(uniq[:i]), availability=copy.deepcopy(kept))


def not_expressible(*outs):
    """A variant the reducer under test cannot express (only the f24ca30 evidence adapter raises this)."""
    return any(isinstance(o, Exception) and o.__class__.__name__ == "NotExpressible" for o in outs)


def eligible(out):
    return {sid for sid, s in out["states"].items() if s["builder_eligible"]} if not isinstance(out, Exception) else set()


def usable(out):
    return {sid for sid, s in out["states"].items() if s["in_snapshot"]} if not isinstance(out, Exception) else set()


def properties(mod, env, oracle=None):
    """Every violated property for this envelope, as (name, prefix length)."""
    bad = []
    outs = []
    for i, ev, pre in prefixes(env):
        out = run(mod, pre)
        outs.append((i, ev, out))
        if oracle is not None and summary(out) != summary(run(oracle, pre)):
            bad.append(("the reducer and the independent oracle disagree", i))
    final = outs[-1][2]
    if isinstance(final, Exception):
        return bad + [("the reducer raised on a valid history", len(outs) - 1)] if final.__class__.__name__ != "EnvelopeError" else bad
    final_dec = {d["seq"]: d["accepted"] for d in final["decisions"]}
    replaced_at = {}
    for (i, ev, out), (_, _, prev) in zip(outs[1:], outs[:-1]):
        if isinstance(out, Exception):
            continue
        r = ev["record"]
        for d in out["decisions"]:
            if d["seq"] in final_dec and final_dec[d["seq"]] != d["accepted"]:
                bad.append(("a decision changed in an extension of its prefix", i))
        up = r["type"] == "resolution" and r["decision"] == "objection-upheld"
        conflicting = any("conflicts with" in x for x in out["reports"][len(prev["reports"]):]) if not isinstance(prev, Exception) else False
        if (up or conflicting) and not isinstance(prev, Exception):
            if not eligible(out) <= eligible(prev) or not usable(out) <= usable(prev):
                bad.append(("an upheld objection granted authority" if up else "a conflicting record granted authority", i))
        dec = {d["seq"]: d for d in out["decisions"]}
        if r["type"] == "snapshot" and dec.get(ev["seq"], {}).get("accepted"):
            if r["action"] == "replace":
                replaced_at[r["replaces"].split(".r")[0]] = i
            if r["action"] == "restore":
                replaced_at.pop(r["entry"].split(".r")[0], None)
        for sid in replaced_at:
            s = out["states"].get(sid)
            if s is not None and (s["in_snapshot"] or s["lifecycle"] == "active"):
                bad.append(("a replaced entry is usable or active again without a restore", i))
        for sid, s in out["states"].items():
            if s["builder_eligible"] and (s["lifecycle"] != "active" or s["hold"] or s["disputed"] or s["outcome"] != "confirmed"):
                bad.append(("eligible without its conditions", i))
    # delivery order, a JSON round trip, idempotent duplicate delivery
    if not_expressible(final):
        return bad
    shuffled = copy.deepcopy(env)
    random.Random(len(env["events"])).shuffle(shuffled["events"])
    if summary(run(mod, shuffled)) != summary(final):
        bad.append(("the result depends on delivery order", -1))
    if summary(run(mod, json.loads(json.dumps(env)))) != summary(final):
        bad.append(("a JSON round trip changes the result", -1))
    if env["events"]:
        twice = copy.deepcopy(env)
        twice["events"].append(copy.deepcopy(env["events"][0]))
        if summary(run(mod, twice)) != summary(final):
            bad.append(("a repeated delivery changes the result", -1))
        fresh = copy.deepcopy(env)
        e0 = copy.deepcopy(env["events"][0])
        e0.update(seq=10 ** 6, event_id="re-delivered")
        fresh["events"].append(e0)
        if summary(run(mod, fresh))[0] != summary(final)[0]:
            bad.append(("a re-delivery under a new event id changes the states", -1))
    # P4: unpublished is nothing; missing bytes remove only positive effects; removing a positive check
    for j, e in enumerate(env["events"]):
        r = e["record"]
        if not e["published"] or j % 3:
            continue
        unpub = copy.deepcopy(env)
        unpub["events"][j].update(published=False, present=False)
        gone = copy.deepcopy(env)
        del gone["events"][j]
        a_, b_ = run(mod, unpub), run(mod, gone)
        if not not_expressible(a_, b_) and not any(x["event_id"] == e["event_id"] for x in gone["events"]) \
                and summary(a_)[0] != summary(b_)[0]:
            bad.append(("an unpublished event is not the same as no event", j))
        # The only version at its reference: a check with a second version (other bytes) is void and held in
        # the full history, so removing one of the pair removes a conflict, not a positive check.
        first_version = not any((x["record"]["type"], x["record"]["id"], x["record"]["revision"]) ==
                                (r["type"], r["id"], r["revision"]) and x["event_id"] != e["event_id"]
                                for x in env["events"])
        if r["type"] == "check" and first_version and all(v["outcome"] == "confirmed" for v in r["verdicts"]):
            fewer = run(mod, gone)
            if not not_expressible(fewer) and not eligible(fewer) <= eligible(final):
                bad.append(("removing a positive check increased eligibility", j))
            wd = copy.deepcopy(env)
            wd["events"].append({"seq": 10 ** 6 + 1, "event_id": "wd", "author": e["author"], "blob": "d" * 40,
                                 "published": True, "present": True,
                                 "record": rec("withdrawal", "wd-test", subject=f"check/{r['id']}.r{r['revision']}", reason="r")})
            w_ = run(mod, wd)
            if not not_expressible(w_) and not eligible(w_) <= eligible(final):
                bad.append(("withdrawing a positive check increased eligibility", j))
        if e["present"] and r["type"] in ("check", "resolution", "snapshot"):
            miss = copy.deepcopy(env)
            miss["events"][j]["present"] = False
            out = run(mod, miss)
            if not not_expressible(out) and (not eligible(out) <= eligible(final) or not usable(out) <= usable(final)):
                bad.append(("missing bytes of a positive record increased authority", j))
    return bad


def minimise(mod, env, oracle, name):
    """Drop events one at a time while the named failure persists."""
    env = copy.deepcopy(env)
    changed = True
    while changed:
        changed = False
        for j in range(len(env["events"])):
            trial = copy.deepcopy(env)
            del trial["events"][j]
            if any(b[0] == name for b in properties(mod, trial, oracle)):
                env, changed = trial, True
                break
    return env


MALFORMED_ROLES = [
    ("qualified", "17770"), ("qualified", ["777", "777"]), ("qualified", [777]), ("maintainers", "900"),
    ("maintainers", None), ("maintainer_operated", "901"), ("owners", ["101"]), ("owners", {"101": ""}),
    ("owners", {"101": 1}), ("owners", {"abc": "alice"}), ("acting_for", {"201": "101"}), ("acting_for", []),
    ("acting_for", {"201": [101]}), ("policies", POLICY), ("policies", [POLICY, POLICY]), ("policy", ""),
    ("policy", 1), ("maintainer_owner", ""), ("maintainer_owner", ["maint"]), ("provenance", 0), ("from_seq", True),
]


def malformed_env(rng, base):
    """A well-shaped history made malformed in one authority-bearing or availability field (R2-S7)."""
    env = copy.deepcopy(base)
    kind = rng.choice(["roles", "roles", "roles", "core", "availability", "version"])
    if kind == "roles":
        field, value = rng.choice(MALFORMED_ROLES)
        rng.choice(env["roles"])[field] = copy.deepcopy(value)
    elif kind == "core":
        env["core"] = rng.choice([{"entries": ["map-entry/m1"], "provenance": 5}, {"entries": "map-entry/m1", "provenance": "p"},
                                  {"entries": ["map-entry/m1"], "provenance": ""}, {"entries": ["idea-note/n1"], "provenance": "p"}])
    elif kind == "availability":
        e = rng.choice(env["events"]) if env["events"] else None
        env["availability"] = env["availability"] + [rng.choice([
            {"seq": 10 ** 6, "event_id": "nope", "present": False},
            {"seq": e["seq"] if e else 0, "event_id": e["event_id"] if e else "x", "present": False},
            {"seq": True, "event_id": e["event_id"] if e else "x", "present": False},
            {"seq": 10 ** 6, "event_id": e["event_id"] if e else "x", "present": "no"},
            {"seq": 10 ** 6, "event_id": e["event_id"] if e else "x"},
        ])]
    else:
        env["version"] = rng.choice([3, "4", None])
    return env


def test_malformed(mod=None, oracle=None, n=120, seed=20261130):
    """Malformed envelopes in the comparison: the reducer and the oracle must both refuse each one."""
    mod = mod or state
    rng = random.Random(seed)
    wrong = []
    for trial in range(n):
        env = malformed_env(rng, random_env(rng, rng.randint(1, 12)).envelope())
        a = run(mod, env)
        b = run(oracle, env) if oracle is not None else None
        a_ok = isinstance(a, Exception) and a.__class__.__name__ == "EnvelopeError"
        b_ok = oracle is None or (isinstance(b, Exception) and b.__class__.__name__ == "EnvelopeError")
        if not (a_ok and b_ok):
            wrong.append((trial, repr(a)[:120], repr(b)[:120], json.dumps(env)[:600]))
    check(f"3. {n} malformed envelopes (role types, core, availability, version): the reducer"
          + (" and the independent oracle" if oracle is not None else "") + " refuse every one", not wrong, wrong[:2])
    return wrong


def test_random(mod=None, oracle=None, n=160, seed=20261129, quiet=False):
    mod = mod or state
    rng = random.Random(seed)
    if not quiet:
        print(f"  (seed {seed}, {n} histories)")
    found = []
    stats = {"eligible": 0, "in_snapshot": 0, "disputed": 0, "held": 0, "superseded": 0, "decisions": 0, "refused": 0}
    for trial in range(n):
        env = random_env(rng, rng.randint(1, 26)).envelope()
        bad = properties(mod, env, oracle)
        out = run(mod, env)
        if not isinstance(out, Exception):
            for s in out["states"].values():
                stats["eligible"] += s["builder_eligible"]
                stats["in_snapshot"] += s["in_snapshot"]
                stats["disputed"] += s["disputed"]
                stats["held"] += s["hold"]
                stats["superseded"] += s["lifecycle"] == "superseded"
            stats["decisions"] += len(out["decisions"])
            stats["refused"] += sum(not d["accepted"] for d in out["decisions"])
        if bad:
            found.append((trial, bad[0], env))
            if quiet:
                return found, stats
    if not quiet:
        print(f"  (exercised: {stats})")
        detail = ""
        if found:
            trial, (name, i), env = found[0]
            small = minimise(mod, env, oracle, name)
            detail = f"trial {trial}: {name} (prefix {i}); minimised trace: {json.dumps(small)[:1500]}"
        check(f"3. {n} random histories, every prefix" + (" against the independent oracle" if oracle else "")
              + ": every property of REVIEW179 section D holds", not found, detail)
        check("3. the generator reaches eligible notes, snapshot members, disputes, holds, supersession and refusals",
              all(v > 0 for v in stats.values()), stats)
    return found, stats


def test_determinism():
    code = ("import importlib.util, json, sys\n"
            "sys.path.insert(0, %r)\n"
            "spec = importlib.util.spec_from_file_location('t', %r); t = importlib.util.module_from_spec(spec); spec.loader.exec_module(t)\n"
            "import random\n"
            "rng = random.Random(5)\n"
            "envs = [t.random_env(rng, 24).envelope() for _ in range(12)]\n"
            "print(json.dumps([t.state.reduce(e) if True else None for e in envs if not t.isinstance_error(t.run(t.state, e))], sort_keys=True))\n"
            ) % (str(ROOT / "tests"), str(Path(__file__).resolve()))
    outs = set()
    for seed in ("1", "2", "3"):
        env = dict(os.environ, PYTHONHASHSEED=seed)
        p = subprocess.run([sys.executable, "-s", "-c", code], capture_output=True, text=True, env=env, cwd=str(ROOT / "tests"))
        outs.add(p.stdout if p.returncode == 0 else "error:" + p.stderr[-300:])
    check("3. the same histories give byte-identical output in three fresh processes with different hash seeds",
          len(outs) == 1 and not next(iter(outs)).startswith("error"), list(outs)[:1])


def isinstance_error(x):
    return isinstance(x, Exception)


# ------------------------------------------------------------------ 4. mutations

MUTATIONS = [
    ("an upheld objection keeps the claim's authority",
     'self.rulings.setdefault((d["key"], d["rev"], claim), []).append(("unsupported", None))', "pass"),
    ("a snapshot decision is not checked for readiness", 'if not self.ready(r["entry"], restoring=(a == "restore")):', "if False:"),
    ("a replaced entry is not kept as replaced", 'self.replaced[okey] = r["entry"]', "pass"),
    ("a conflict places no hold", 'c["subjects"] |= s', "pass"),
    ("disagreements are not latched",
     'eps.append({"opened": self.cursor, "cause": cause, "witness": set(V), "rulings": []})', "pass"),
    ("after a ruling, a new disagreeing verdict never opens an episode (R3 L3)",
     "if not any(v not in covered and v[3] != want for v in V):", "if True:"),
    ("a ruling covers nothing: any conflict after it re-latches (R3 L3)",
     "if not any(v not in covered and v[3] != want for v in V):", "if False:"),
    ("unknown ownership counts as different ownership", "if oc is None or os_ is None or oc == os_:", "if oc == os_ and oc is not None:"),
    ("resolutions need no qualified person", 'if e["author"] not in self.table(e["seq"])["qualified"]:', "if False:"),
    ("missing bytes keep positive effects", "return (self.available(e) and", "return (True and"),
    ("availability is read at the prefix, not now (R2-S4)", "if at is None or seq <= at:", "if True:"),
    ("a resolution that lost its bytes clears again when they return (R5)",
     'return self.positive(e) and not (e["record"]["type"] == "resolution" and self.ever_lost(e))', "return self.positive(e)"),
    ("the latch rule applied only at a check's publication (R3-S8)",
     "        s.latch_rule(", "        (kind == 0 and e['record']['type'] == 'check') and s.latch_rule("),
    ("a ruling lifts older-policy reassessment (v4.1)",
     '                counted[claim] = {"confirmed"}\n',
     '                counted[claim] = {"confirmed"}\n                old_policy = [c for c in old_policy if c != claim]\n'),
    ("roles boundaries are not timeline points (R3, T5)",
     'points = [(t["from_seq"], 2, None) for t in roles if t["from_seq"] not in set(change_seqs)] \\', "points = [] \\"),
    ("a table at an event's seq takes its point after the event (R3, T5)",
     "key=lambda x: (x[0], x[1] != 2)", "key=lambda x: (x[0], x[1] == 2)"),
    ("a maintainer-operated checker counts on a subject the maintainer does not own (R2-S5)",
     'if checker in t["maintainer_operated"]:\n            return False', 'if False:\n            return False'),
    ("a co-author through another account of the same owner (R2-S6)", "if oca is None or oca == oc:", "if False:"),
    ("authority tables used without type validation (R2-S7)", "        _check_table(t)", "        pass"),
    ("a non-owner may revise", 'elif e["author"] != i["owner"]:', "elif False:"),
    ("old-policy checks need no reassessment", 'reasons = [f"claim {c} checked only under an older policy" for c in old_policy]', "reasons = []"),
    ("a withdrawn dispute closes", "def dispute_open(self, d):", "def dispute_open(self, d):\n        if not self.positive(d['event']): return False"),
    ("the core is a sticky bit", "core_ok = (self.core is not None and bool(self.core[\"entries\"])", "core_ok = (self.core is not None or True"),
    ("a map input outside the snapshot needs no reassessment", 'reasons.append(f"{m}: not in the current map snapshot")', "pass"),
    ("a block lasts only while its record keeps its positive effect", 'state = True                      # restrictive', 'state = self.positive(e)  #'),
]


def test_mutations(oracle):
    src = STATE_PATH.read_text()
    survived = []
    for name, old, new in MUTATIONS:
        if src.count(old) != 1:
            survived.append((name, "the mutation's anchor is not in the source"))
            continue
        mod = type(sys)("mutant")
        exec(compile(src.replace(old, new), "mutant", "exec"), mod.__dict__)
        global fails
        before = fails
        import io
        import contextlib
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                test_traces(mod)
                test_review_r2(mod)
                test_review_r3(mod)
                test_oracle_traces(mod)
            caught = fails > before
        except Exception:
            caught = True               # a crash on a fixed trace is a caught mutation
        fails = before
        if not caught:
            found, _ = test_random(mod, oracle, n=60, seed=7, quiet=True)
            caught = bool(found)
        if not caught:
            survived.append(name)
    check(f"4. every one of {len(MUTATIONS)} guard mutations is caught by the suite", not survived, survived)


def main():
    print("Research records: the state reducer (scripts/research_state.py)")
    try:
        test_traces()
        test_review_r2()
        test_review_r3()
        oracle = load("research_oracle", ORACLE_PATH) if ORACLE_PATH.exists() else None
        check("2. the independent oracle is present", oracle is not None, ORACLE_PATH)
        test_oracle_traces()
        if oracle is not None:
            # The oracle must pass the same fixed traces (R2 and the directed v3 readings) on its own.
            class OracleAsReducer:
                reduce = staticmethod(oracle.oracle)
            import io
            import contextlib
            global fails
            before, buf = fails, io.StringIO()
            with contextlib.redirect_stdout(buf):
                test_review_r2(OracleAsReducer)
                test_review_r3(OracleAsReducer)
            bad = [l for l in buf.getvalue().splitlines() if "FAIL" in l]
            fails = before
            check("2. the independent oracle passes every R2 and directed fixed trace", not bad, bad[:3])
        test_random(oracle=oracle)
        test_malformed(oracle=oracle)
        test_determinism()
        test_mutations(oracle)
    except Exception as e:  # a crash is a failure, never a skip
        import traceback
        traceback.print_exc()
        check("the test ran to completion", False, repr(e))
    print(f"{'FAILED' if fails else 'passed'}: {fails} failure(s)")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
