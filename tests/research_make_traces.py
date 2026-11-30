"""The independent oracle's fixed traces, built as data, every record validated by research_form.validate.

    python3 research_make_traces.py    builds the traces in memory and prints how many there are

Envelopes are version 4 (qpcp-research-state/4). The traces whose source starts with "contract v4
latch rule" test the single latch rule L1 to L3, with expectations written from the contract text;
those starting with "oracle reading" would pin one of the oracle's own readings (none since v4.1).
"""

import copy
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
import importlib.util  # noqa: E402
_spec = importlib.util.spec_from_file_location("research_form", os.path.join(HERE, "..", "scripts", "research_form.py"))
research_form = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(research_form)

SCHEMA = research_form.SCHEMA
SRC = {"ref": "arXiv:2101.00001v1", "sha256": "ab" * 32, "location": "section 2"}
PROV = {"model": "none", "instructions": "none", "tools": "none", "human_reader": "trace author"}
SPEND = {"minutes": 1, "tokens": None}
V1, V2 = "qpcp-check/v1", "qpcp-check/v2"

A, A2, B, C, D = "101", "111", "102", "103", "104"      # A2 shares A's owner
M, Q = "900", "800"                                       # maintainer, qualified person
MO, MOP, X = "901", "902", "903"                          # maintainer-owned author, maintainer-operated, other
STRANGER = "555"                                          # no owner entry


def table(from_seq=0, **kw):
    t = {"from_seq": from_seq, "provenance": "trace fixture",
         "owners": {A: "a", A2: "a", B: "b", C: "c", D: "d", M: "m", Q: "q", MO: "m", MOP: "x", X: "x2"},
         "maintainers": [M], "maintainer_owner": "m", "maintainer_operated": [MOP], "qualified": [Q],
         "acting_for": {}, "policy": V1, "policies": [V1]}
    t.update(kw)
    return t


def git_blob(data):
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def fields(text="x"):
    return {f: text for f in research_form.MAP_FIELDS}


def map_entry(i, rev=1, claims=("C1",), title="entry", **extra):
    r = {"schema": SCHEMA, "type": "map-entry", "id": i, "revision": rev, "kind": "qualitative", "title": title,
         "sources": [SRC], "claims": [{"id": c, "text": "claim " + c} for c in claims], "fields": fields(),
         "provenance": PROV, "spend": SPEND}
    r.update(extra)
    return r


def idea_note(i, rev=1, map_entries=(), claims=("C1",), title="note", **extra):
    r = {"schema": SCHEMA, "type": "idea-note", "id": i, "revision": rev, "title": title, "idea": "idea",
         "sources": [SRC], "map_entries": list(map_entries), "claims": [{"id": c, "text": "claim " + c} for c in claims],
         "tests": ["test"], "definitions_needed": [], "failure_criterion": "fails", "provenance": PROV, "spend": SPEND}
    r.update(extra)
    return r


class Trace:
    def __init__(self):
        self.events = []
        self.blobs = {}
        self.seq = 0
        self.changes = []

    def skip(self, to):
        """The next event or change takes seq `to` (leaves room for a roles table between events)."""
        assert to >= self.seq
        self.seq = to
        return self

    def avail(self, event_seq, present):
        """An availability change at the next seq for the event published at `event_seq` (v3)."""
        self.changes.append({"seq": self.seq, "event_id": f"e{event_seq}", "present": present})
        self.seq += 1
        return self

    def preblob(self, rec):
        """Record the blob a record will have, so a check can name a subject not yet published."""
        data = json.dumps(rec, ensure_ascii=False, indent=1).encode()
        self.blobs.setdefault(f"{rec['type']}/{rec['id']}.r{rec['revision']}", git_blob(data))
        return self

    def add(self, author, rec, published=True, present=True):
        path = f"research/{rec['type']}/{rec['id']}.r{rec['revision']}.json"
        data = json.dumps(rec, ensure_ascii=False, indent=1).encode()
        research_form.validate(path, data)
        blob = git_blob(data)
        ref = f"{rec['type']}/{rec['id']}.r{rec['revision']}"
        self.blobs.setdefault(ref, blob)
        self.events.append({"seq": self.seq, "event_id": f"e{self.seq}", "author": author, "blob": blob,
                            "published": published, "present": present and published, "record": rec})
        self.seq += 1
        return self

    def ref_blob(self, ref):
        return {"ref": ref, "blob": self.blobs[ref]}

    # ---- record helpers
    def entry(self, author, i, rev=1, **kw):
        flags = self._flags(kw)
        return self.add(author, map_entry(i, rev, **kw), *flags)

    def note(self, author, i, rev=1, **kw):
        flags = self._flags(kw)
        return self.add(author, idea_note(i, rev, **kw), *flags)

    def _flags(self, kw):
        return kw.pop("published", True), kw.pop("present", True)

    def check(self, author, i, subject, rev=1, verdicts=None, map_entries=(), policy=V1, sources=None,
              coverage=None, published=True, present=True, justification="ok"):
        verdicts = verdicts or {"C1": "confirmed"}
        cov = coverage or {c: "done" for c in verdicts}
        rec = {"schema": SCHEMA, "type": "check", "id": i, "revision": rev, "subject": self.ref_blob(subject),
               "map_entries": list(map_entries), "policy": policy, "attestation": research_form.ATTESTATION,
               "sources": [SRC] if sources is None else sources,
               "verdicts": [{"claim": c, "attribution": "found", "hypotheses": "explicit-match",
                             "justification": justification, "outcome": o} for c, o in verdicts.items()],
               "coverage": [{"claim": c, "state": s} for c, s in cov.items()], "provenance": PROV, "spend": SPEND}
        return self.add(author, rec, published, present)

    def dispute(self, author, i, subject, rev=1, claims=("C1",), reason="wrong", published=True, present=True):
        rec = {"schema": SCHEMA, "type": "dispute", "id": i, "revision": rev, "subject": self.ref_blob(subject),
               "claims": list(claims), "reason": reason, "provenance": PROV}
        return self.add(author, rec, published, present)

    def resolve_dispute(self, author, i, dispute, decision, rev=1, basis="decided", published=True, present=True):
        rec = {"schema": SCHEMA, "type": "resolution", "id": i, "revision": rev, "decision": decision,
               "basis": basis, "dispute": dispute}
        return self.add(author, rec, published, present)

    def resolve_disagreement(self, author, i, subject, claim, decision, rev=1, basis="decided", published=True,
                             present=True):
        rec = {"schema": SCHEMA, "type": "resolution", "id": i, "revision": rev, "decision": decision,
               "basis": basis, "disagreement": {"subject": self.ref_blob(subject), "claim": claim}}
        return self.add(author, rec, published, present)

    def withdraw(self, author, i, subject, rev=1, published=True, present=True):
        rec = {"schema": SCHEMA, "type": "withdrawal", "id": i, "revision": rev, "subject": subject,
               "reason": "withdrawn"}
        return self.add(author, rec, published, present)

    def admin(self, author, i, action, rev=1, published=True, present=True, reason="admin", **target):
        rec = {"schema": SCHEMA, "type": "admin", "id": i, "revision": rev, "action": action, "reason": reason}
        rec.update(target)
        return self.add(author, rec, published, present)

    def snap(self, author, i, action, entry, rev=1, replaces=None, published=True, present=True, reason="steward"):
        rec = {"schema": SCHEMA, "type": "snapshot", "id": i, "revision": rev, "action": action, "entry": entry,
               "reason": reason}
        if replaces:
            rec["replaces"] = replaces
        return self.add(author, rec, published, present)

    def envelope(self, roles=None, core=("map-entry/m1",)):
        return {"version": 4, "events": copy.deepcopy(self.events), "availability": copy.deepcopy(self.changes),
                "roles": roles or [table()],
                "core": None if core is None else {"entries": list(core), "provenance": "trace core"}}


def baseline():
    """m1 confirmed by B and admitted; n1 on m1.r1 confirmed by B; core [m1]: n1 is builder-eligible."""
    t = Trace()
    t.entry(A, "m1").check(B, "k1", "map-entry/m1.r1").snap(M, "s1", "add", "map-entry/m1.r1")
    t.note(A, "n1", map_entries=["map-entry/m1.r1"])
    t.check(B, "k2", "idea-note/n1.r1", map_entries=["map-entry/m1.r1"])
    return t


TRACES = []


def trace(name, source, t, expect, roles=None, core=("map-entry/m1",)):
    env = t if t is None or isinstance(t, dict) else t.envelope(roles, core)
    TRACES.append({"name": name, "source": source, "envelope": env, "expect": expect})


ELIG = {"idea-note/n1": {"builder_eligible": True}, "map-entry/m1": {"in_snapshot": True}}


def not_elig(**kw):
    d = {"builder_eligible": False}
    d.update(kw)
    return d


def build():
    # ------------------------------------------------------------ baseline and duplicate delivery
    trace("baseline: confirmed, admitted, core accepted", "contract §9 §10 (positive twin)", baseline(),
          dict(ELIG, decisions=[{"seq": 2, "accepted": True}]))
    t = baseline()
    env = t.envelope()
    env["events"].append(copy.deepcopy(env["events"][4]))           # same event_id, identical
    dup = copy.deepcopy(env["events"][1])
    dup["event_id"] = "e99"
    dup["seq"] = 50                                                  # same record, blob, author; new delivery
    env["events"].append(dup)
    env["events"].reverse()
    trace("duplicate deliveries are idempotent", "contract §1 (duplicates)", env, ELIG)

    # ------------------------------------------------------------ REVIEW179 S1
    t = baseline().dispute(C, "d1", "idea-note/n1.r1").resolve_dispute(Q, "r1", "dispute/d1.r1", "objection-upheld")
    trace("S1: upholding an objection does not restore eligibility", "REVIEW179 S1", t,
          {"idea-note/n1": not_elig(disputed=False, outcome="unsupported"), "decisions": [{"seq": 6, "accepted": True}]})
    t = baseline().dispute(C, "d1", "idea-note/n1.r1").resolve_dispute(Q, "r1", "dispute/d1.r1", "objection-rejected")
    trace("S1 twin: rejecting the objection keeps the evidence", "REVIEW179 S1 (twin)", t,
          {"idea-note/n1": {"builder_eligible": True, "disputed": False, "outcome": "confirmed"}})
    t = baseline().dispute(C, "d1", "idea-note/n1.r1")
    trace("S1 base: an open dispute blocks", "contract §5", t, {"idea-note/n1": not_elig(disputed=True)})
    t = baseline().dispute(C, "d1", "idea-note/n1.r1").resolve_dispute(Q, "r1", "dispute/d1.r1", "objection-upheld")
    t.note(A, "n1", rev=2, map_entries=["map-entry/m1.r1"])
    t.check(B, "k2", "idea-note/n1.r2", rev=2, map_entries=["map-entry/m1.r1"])
    trace("upheld objection: a later revision starts afresh", "contract §5 (objection-upheld)", t,
          {"idea-note/n1": {"builder_eligible": True, "revision": 2}})

    # ------------------------------------------------------------ REVIEW179 S2
    t = Trace().entry(A, "m1").snap(M, "s1", "add", "map-entry/m1.r1").check(B, "k1", "map-entry/m1.r1")
    trace("S2a: a refused add never activates after a later check", "REVIEW179 S2 (first case)", t,
          {"decisions": [{"seq": 1, "accepted": False}],
           "map-entry/m1": {"snapshot_member": False, "in_snapshot": False, "outcome": "confirmed"}})
    t = Trace().entry(A, "m1").check(B, "k1", "map-entry/m1.r1").snap(M, "s1", "add", "map-entry/m1.r1")
    trace("S2a twin: the add after the check is accepted", "REVIEW179 S2 (twin)", t,
          {"decisions": [{"seq": 2, "accepted": True}], "map-entry/m1": {"in_snapshot": True}})

    def two_entries():
        t = Trace().entry(A, "m1").check(B, "k1", "map-entry/m1.r1").entry(A, "m2").check(B, "k3", "map-entry/m2.r1")
        t.snap(M, "s1", "add", "map-entry/m1.r1").snap(M, "s2", "replace", "map-entry/m2.r1", replaces="map-entry/m1.r1")
        return t
    t = two_entries().dispute(C, "d1", "map-entry/m2.r1")
    trace("S2b: a disputed replacement does not resurrect the replaced entry", "REVIEW179 S2 (second case)", t,
          {"decisions": [{"seq": 4, "accepted": True}, {"seq": 5, "accepted": True}],
           "map-entry/m1": {"lifecycle": "superseded", "in_snapshot": False, "snapshot_member": False},
           "map-entry/m2": {"snapshot_member": True, "in_snapshot": False, "disputed": True}}, core=None)
    trace("S2b twin: the undisputed replacement is in the snapshot", "REVIEW179 S2 (twin)", two_entries(),
          {"map-entry/m1": {"lifecycle": "superseded", "in_snapshot": False},
           "map-entry/m2": {"in_snapshot": True}}, core=None)
    t = two_entries().snap(M, "s3", "remove", "map-entry/m2.r1").snap(M, "s4", "restore", "map-entry/m1.r1")
    trace("restore of a replaced entry (readiness ignores the replacement's supersession)", "contract §9 (restore)", t,
          {"decisions": [{"seq": 6, "accepted": True}, {"seq": 7, "accepted": True}],
           "map-entry/m1": {"lifecycle": "active", "snapshot_member": True, "in_snapshot": True},
           "map-entry/m2": {"snapshot_member": False, "in_snapshot": False}}, core=None)
    t = Trace().entry(A, "m1").check(B, "k1", "map-entry/m1.r1").entry(A, "m2", supersedes="map-entry/m1.r1")
    t.check(B, "k3", "map-entry/m2.r1").snap(M, "s1", "add", "map-entry/m1.r1")
    trace("an owner's supersedes blocks the add", "contract §3 §9", t,
          {"map-entry/m1": {"lifecycle": "superseded", "in_snapshot": False}, "decisions": [{"seq": 4, "accepted": False}]},
          core=None)
    t = Trace().entry(A, "m1").check(B, "k1", "map-entry/m1.r1").snap(M, "s1", "add", "map-entry/m1.r1")
    t.snap(M, "s2", "remove", "map-entry/m1.r1").snap(M, "s3", "restore", "map-entry/m1.r1")
    trace("remove then restore", "contract §9", t,
          {"decisions": [{"seq": 3, "accepted": True}, {"seq": 4, "accepted": True}],
           "map-entry/m1": {"in_snapshot": True, "snapshot_member": True}}, core=None)
    t = Trace().entry(A, "m1").check(B, "k1", "map-entry/m1.r1").snap(M, "s1", "add", "map-entry/m1.r1")
    t.snap(M, "s2", "remove", "map-entry/m1.r1")
    trace("remove ends membership", "contract §9", t,
          {"map-entry/m1": {"in_snapshot": False, "snapshot_member": False}}, core=None)

    # ------------------------------------------------------------ REVIEW179 S3 and conflicts
    t = baseline().dispute(C, "d1", "idea-note/n1.r1")
    t.add(C, {"schema": SCHEMA, "type": "dispute", "id": "d1", "revision": 1, "subject": t.ref_blob("map-entry/m1.r1"),
              "claims": ["C1"], "reason": "moved", "provenance": PROV})
    trace("S3: a conflicting dispute revision does not clear the note", "REVIEW179 S3", t,
          {"idea-note/n1": not_elig(disputed=True, hold=True), "holds": ["idea-note/n1", "map-entry/m1"]})
    t = baseline().dispute(C, "d1", "idea-note/n1.r1").resolve_dispute(Q, "r1", "dispute/d1.r1", "objection-rejected")
    t.resolve_dispute(Q, "r1", "dispute/d1.r1", "objection-rejected", basis="other bytes")
    trace("a conflicting resolution cannot keep clearing the dispute", "REVIEW179 S3 (control records)", t,
          {"idea-note/n1": not_elig(disputed=True, hold=True),
           "decisions": [{"seq": 6, "accepted": True}, {"seq": 7, "accepted": False}]})
    t = baseline().dispute(C, "d1", "idea-note/n1.r1")
    t.add(C, {"schema": SCHEMA, "type": "dispute", "id": "d1", "revision": 1, "subject": t.ref_blob("map-entry/m1.r1"),
              "claims": ["C1"], "reason": "moved", "provenance": PROV})
    t.admin(M, "a1", "repair-conflict", subject="dispute/d1.r1")
    trace("repair lifts the hold but the conflicted dispute stays open", "contract §8 (repair)", t,
          {"idea-note/n1": not_elig(disputed=True, hold=False), "holds": [],
           "decisions": [{"seq": 7, "accepted": True}]})
    t = baseline().note(A, "n1", title="other bytes", map_entries=["map-entry/m1.r1"])
    trace("a conflicted subject revision is held", "contract §8", t,
          {"idea-note/n1": not_elig(lifecycle="conflict", hold=True)})
    t = baseline().note(A, "n1", title="other bytes", map_entries=["map-entry/m1.r1"])
    t.admin(M, "a1", "repair-conflict", subject="idea-note/n1.r1")
    trace("repair-conflict lifts the hold without reviving either version", "contract §8", t,
          {"idea-note/n1": not_elig(lifecycle="conflict", hold=False), "decisions": [{"seq": 6, "accepted": True}]})
    t.note(A, "n1", rev=2, map_entries=["map-entry/m1.r1"])
    t.check(B, "k2", "idea-note/n1.r2", rev=2, map_entries=["map-entry/m1.r1"])
    trace("after repair the owner's next revision is accepted", "contract §8 (twin)", t,
          {"idea-note/n1": {"builder_eligible": True, "revision": 2, "lifecycle": "active"}})
    t = baseline().admin(M, "a1", "block-reviewer", account=B).admin(M, "a1", "block-reviewer", account=C,
                                                                        reason="other bytes")
    trace("conflicted block: the first version's block stays", "contract §8 (blocks)", t,
          {"idea-note/n1": not_elig(), "map-entry/m1": {"coverage": "none"}})
    t = Trace().entry(A, "m1").check(C, "k1", "map-entry/m1.r1").admin(M, "a1", "block-reviewer", account=D)
    t.admin(M, "a1", "block-reviewer", account=C, reason="other bytes")
    trace("conflicted block: an account named by the other version is blocked while held", "contract §8 (blocks)", t,
          {"map-entry/m1": {"coverage": "none"}}, core=None)
    t.admin(M, "a2", "repair-conflict", subject="admin/a1.r1")
    trace("conflicted block: repair lifts the hold-block", "contract §8 (twin)", t,
          {"map-entry/m1": {"coverage": "complete", "outcome": "confirmed"}, "decisions": [{"seq": 4, "accepted": True}]},
          core=None)

    # ------------------------------------------------------------ TRACE S01
    trace("S01 withdrawn: K stops granting coverage", "TRACE S01",
          baseline().withdraw(B, "w1", "check/k1.r1"),
          {"decisions": [{"seq": 2, "accepted": True}],
           "map-entry/m1": {"snapshot_member": True, "in_snapshot": False, "coverage": "none"},
           "idea-note/n1": not_elig(needs_reassessment=True)})
    trace("S01 redacted", "TRACE S01", baseline().admin(M, "a1", "redact", subject="check/k1.r1"),
          {"decisions": [{"seq": 2, "accepted": True}, {"seq": 5, "accepted": True}],
           "map-entry/m1": {"snapshot_member": True, "in_snapshot": False, "coverage": "none"}})
    trace("S01 revised to a non-confirming verdict", "TRACE S01",
          baseline().check(B, "k1", "map-entry/m1.r1", rev=2, verdicts={"C1": "unknown"}),
          {"map-entry/m1": {"snapshot_member": True, "in_snapshot": False, "outcome": "unknown"}})
    trace("S01 conflicted", "TRACE S01", baseline().check(B, "k1", "map-entry/m1.r1", justification="other bytes"),
          {"map-entry/m1": {"snapshot_member": True, "in_snapshot": False, "coverage": "none", "hold": True}})
    trace("S01 missing bytes", "TRACE S01 / contract §2 (missing)",
          Trace().entry(A, "m1").check(B, "k1", "map-entry/m1.r1", present=False),
          {"map-entry/m1": {"coverage": "none"}}, core=None)

    # ------------------------------------------------------------ TRACE S02
    def disagreement():
        return Trace().entry(A, "m1").check(B, "k1", "map-entry/m1.r1") \
            .check(C, "k3", "map-entry/m1.r1", verdicts={"C1": "unsupported"})
    trace("S02: withdrawing the disagreeing check does not clear the latch", "TRACE S02",
          disagreement().withdraw(C, "w1", "check/k3.r1"), {"map-entry/m1": {"disputed": True}}, core=None)
    trace("S02: nor an independently open dispute", "TRACE S02",
          disagreement().dispute(D, "d1", "map-entry/m1.r1").withdraw(C, "w1", "check/k3.r1")
          .resolve_disagreement(Q, "r1", "map-entry/m1.r1", "C1", "claim-supported"),
          {"map-entry/m1": {"disputed": True}, "decisions": [{"seq": 5, "accepted": True}]}, core=None)
    trace("disagreement ruling claim-supported", "contract §5",
          disagreement().resolve_disagreement(Q, "r1", "map-entry/m1.r1", "C1", "claim-supported"),
          {"map-entry/m1": {"disputed": False, "outcome": "confirmed", "coverage": "complete"},
           "decisions": [{"seq": 3, "accepted": True}]}, core=None)
    trace("disagreement ruling claim-unsupported", "contract §5",
          disagreement().resolve_disagreement(Q, "r1", "map-entry/m1.r1", "C1", "claim-unsupported"),
          {"map-entry/m1": {"disputed": False, "outcome": "unsupported"}}, core=None)
    trace("ruling by an unqualified author is refused", "contract §5",
          disagreement().resolve_disagreement(B, "r1", "map-entry/m1.r1", "C1", "claim-supported"),
          {"map-entry/m1": {"disputed": True}, "decisions": [{"seq": 3, "accepted": False}]}, core=None)
    trace("ruling with no latched disagreement is refused", "contract §5",
          Trace().entry(A, "m1").check(B, "k1", "map-entry/m1.r1")
          .resolve_disagreement(Q, "r1", "map-entry/m1.r1", "C1", "claim-supported"),
          {"decisions": [{"seq": 2, "accepted": False}]}, core=None)
    def split():
        return Trace().entry(A, "m1", claims=("C1", "C2")).check(B, "k1", "map-entry/m1.r1") \
            .check(C, "k3", "map-entry/m1.r1", verdicts={"C2": "unsupported"})
    trace("negative verdicts persist after withdrawal", "contract §4 (negative verdicts persist)",
          split().withdraw(C, "w1", "check/k3.r1"),
          {"map-entry/m1": {"coverage": "complete", "outcome": "unsupported", "open_claims": []}}, core=None)
    trace("negative verdicts persist after redaction", "contract §4 (negative verdicts persist)",
          split().admin(M, "a1", "redact", subject="check/k3.r1"),
          {"map-entry/m1": {"coverage": "complete", "outcome": "unsupported"}}, core=None)
    trace("a withdrawn confirming check stops counting", "contract §4 (twin)",
          split().withdraw(B, "w1", "check/k1.r1"),
          {"map-entry/m1": {"coverage": "partial", "outcome": "none", "open_claims": ["C1"]}}, core=None)
    trace("a missing check still latches with its negative verdict", "contract §4 §5",
          Trace().entry(A, "m1").check(B, "k1", "map-entry/m1.r1")
          .check(C, "k3", "map-entry/m1.r1", verdicts={"C1": "unsupported"}, present=False),
          {"map-entry/m1": {"disputed": True, "outcome": "unsupported"}}, core=None)

    # ------------------------------------------------------------ TRACE S03 and the core
    trace("S03: dispute on a map input at an unchanged revision", "TRACE S03",
          baseline().dispute(C, "d1", "map-entry/m1.r1"),
          {"map-entry/m1": {"disputed": True, "snapshot_member": True, "in_snapshot": False},
           "idea-note/n1": not_elig(needs_reassessment=True)})
    t = baseline().note(A, "n2").check(B, "k5", "idea-note/n2.r1")
    trace("core twin: a note with no map inputs is eligible while the core is accepted", "contract §10", t,
          {"idea-note/n2": {"builder_eligible": True, "needs_reassessment": False}})
    trace("core is a current judgement", "contract §10", t.dispute(C, "d1", "map-entry/m1.r1"),
          {"idea-note/n2": not_elig(needs_reassessment=False)})
    trace("no core, no eligibility", "contract §10", baseline().note(A, "n2").check(B, "k5", "idea-note/n2.r1"),
          {"idea-note/n2": not_elig()}, core=None)
    trace("core naming an entry not in the snapshot", "contract §10",
          baseline().note(A, "n2").check(B, "k5", "idea-note/n2.r1"),
          {"idea-note/n2": not_elig(), "idea-note/n1": not_elig()}, core=("map-entry/m1", "map-entry/zz"))

    # ------------------------------------------------------------ TRACE S04: revision authority
    trace("S04: another author's higher revision is ignored", "TRACE S04",
          baseline().note(B, "n1", rev=2, map_entries=["map-entry/m1.r1"]),
          {"idea-note/n1": {"revision": 1, "builder_eligible": True}})
    trace("S04: no takeover clears a withdrawal", "TRACE S04",
          baseline().withdraw(A, "w1", "idea-note/n1.r1").note(B, "n1", rev=2, map_entries=["map-entry/m1.r1"]),
          {"idea-note/n1": not_elig(revision=1, lifecycle="withdrawn")})
    trace("S04: no revision clears a dispute", "TRACE S04",
          baseline().dispute(C, "d1", "idea-note/n1.r1").note(B, "n1", rev=2, title="takeover", map_entries=["map-entry/m1.r1"])
          .note(A, "n1", rev=2, map_entries=["map-entry/m1.r1"])
          .check(B, "k2", "idea-note/n1.r2", rev=2, map_entries=["map-entry/m1.r1"]),
          {"idea-note/n1": not_elig(revision=2, disputed=True)})
    trace("withdrawn identity accepts no revision", "contract §2",
          baseline().withdraw(A, "w1", "idea-note/n1.r1").note(A, "n1", rev=2, map_entries=["map-entry/m1.r1"]),
          {"idea-note/n1": {"revision": 1, "lifecycle": "withdrawn", "builder_eligible": False}})
    trace("first published revision must be r1", "contract §2",
          Trace().entry(A, "m1", rev=2), {"states": {}}, core=None)
    trace("withdrawal by a non-owner is refused", "contract §6",
          baseline().withdraw(B, "w1", "idea-note/n1.r1"), {"idea-note/n1": {"lifecycle": "active", "builder_eligible": True}})
    trace("supersedes by another owner is ignored", "contract §6",
          baseline().entry(B, "m3", supersedes="map-entry/m1.r1"),
          {"map-entry/m1": {"lifecycle": "active", "in_snapshot": True}})
    trace("non-owner revision of a snapshot record is listed and refused", "contract §2 §11",
          baseline().snap(M, "s1", "remove", "map-entry/m1.r1", rev=2).snap(B, "s1", "remove", "map-entry/m1.r1", rev=3),
          {"decisions": [{"seq": 2, "accepted": True}, {"seq": 6, "accepted": False}]})

    # ------------------------------------------------------------ TRACE S05: eligibility
    trace("S05: empty claim list", "TRACE S05", None, None)
    trace("S05: incomplete coverage", "TRACE S05",
          Trace().entry(A, "m1", claims=("C1", "C2")).check(B, "k1", "map-entry/m1.r1"),
          {"map-entry/m1": {"coverage": "partial", "outcome": "none", "open_claims": ["C2"]}}, core=None)
    trace("S05: coverage open does not count", "TRACE S05",
          Trace().entry(A, "m1").check(B, "k1", "map-entry/m1.r1", coverage={"C1": "open"}),
          {"map-entry/m1": {"coverage": "none", "outcome": "none"}}, core=None)
    for name, author, roles, extra in [
            ("S05: unknown checker owner", STRANGER, None, {}),
            ("S05: same-owner checker", A2, None, {}),
            ("S05: coauthor checker", B, None, {"coauthors": [B]}),
            ("acting_for the subject's owner", B, [table(acting_for={B: [A]})], {}),
            ("eligibility under the check's own table as well", B, [table(acting_for={B: [A]}), table(5)], {})]:
        t = Trace().entry(A, "m1", **extra).check(author, "k1", "map-entry/m1.r1")
        trace(name, "TRACE S05" if name.startswith("S05") else "contract §4", t,
              {"map-entry/m1": {"coverage": "none"}}, roles=roles, core=None)
    trace("unknown subject owner", "contract §4 (unknown ownership)",
          Trace().entry(STRANGER, "m1").check(B, "k1", "map-entry/m1.r1"),
          {"map-entry/m1": {"coverage": "none"}}, core=None)
    trace("acting_for added later applies under the current table", "contract §4",
          Trace().entry(A, "m1").check(B, "k1", "map-entry/m1.r1"),
          {"map-entry/m1": {"coverage": "none"}}, roles=[table(), table(5, acting_for={B: [A]})], core=None)
    trace("maintainer-operated checker of a maintainer-owned subject", "contract §4",
          Trace().entry(MO, "m1").check(MOP, "k1", "map-entry/m1.r1"), {"map-entry/m1": {"coverage": "none"}}, core=None)
    trace("maintainer-owned subject, ordinary checker", "contract §4 (twin)",
          Trace().entry(MO, "m1").check(X, "k1", "map-entry/m1.r1"),
          {"map-entry/m1": {"coverage": "complete", "outcome": "confirmed"}}, core=None)
    trace("source binding", "contract §4",
          Trace().entry(A, "m1").check(B, "k1", "map-entry/m1.r1", sources=[dict(SRC, sha256="cd" * 32)]),
          {"map-entry/m1": {"coverage": "none"}}, core=None)
    trace("map_entries binding", "contract §4",
          baseline().check(B, "k2", "idea-note/n1.r1", rev=2, map_entries=[]),
          {"idea-note/n1": not_elig(coverage="none")})
    trace("check of an older revision is history", "contract §4",
          Trace().entry(A, "m1").check(B, "k1", "map-entry/m1.r1").entry(A, "m1", rev=2),
          {"map-entry/m1": {"revision": 2, "coverage": "none"}}, core=None)
    trace("unknown policy", "contract §4", Trace().entry(A, "m1").check(B, "k1", "map-entry/m1.r1", policy="qpcp-check/zz"),
          {"map-entry/m1": {"coverage": "none"}}, core=None)

    # ------------------------------------------------------------ TRACE S06: policy
    roles2 = [table(), table(3, policy=V2, policies=[V1, V2])]
    t = Trace().entry(A, "m1").check(B, "k1", "map-entry/m1.r1").check(C, "k3", "map-entry/m1.r1",
                                                                      verdicts={"C1": "unsupported"})
    trace("S06: policy change makes old checks need reassessment", "TRACE S06", t,
          {"map-entry/m1": {"needs_reassessment": True, "disputed": True}}, roles=roles2, core=None)
    t.check(D, "k4", "map-entry/m1.r1", policy=V2)
    trace("S06: a new-policy check finishes reassessment, the disagreement stays", "TRACE S06", t,
          {"map-entry/m1": {"needs_reassessment": False, "disputed": True}}, roles=roles2, core=None)
    t.resolve_disagreement(Q, "r1", "map-entry/m1.r1", "C1", "claim-supported")
    trace("S06: then the ruling clears it", "TRACE S06", t,
          {"map-entry/m1": {"needs_reassessment": False, "disputed": False, "outcome": "confirmed"},
           "decisions": [{"seq": 4, "accepted": True}]}, roles=roles2, core=None)
    t = baseline().snap(M, "s2", "remove", "map-entry/m1.r1").snap(M, "s3", "restore", "map-entry/m1.r1")
    trace("policy change: reassessment blocks a restore", "contract §4 §9", t,
          {"map-entry/m1": {"needs_reassessment": True, "in_snapshot": False},
           "decisions": [{"seq": 2, "accepted": True}, {"seq": 5, "accepted": True}, {"seq": 6, "accepted": False}]},
          roles=[table(), table(6, policy=V2, policies=[V1, V2])])

    # ------------------------------------------------------------ TRACE S07: unpublished and missing
    trace("S07: unpublished check grants nothing", "TRACE S07",
          Trace().entry(A, "m1").check(B, "k1", "map-entry/m1.r1", published=False)
          .snap(M, "s1", "add", "map-entry/m1.r1"),
          {"map-entry/m1": {"coverage": "none", "snapshot_member": False}, "decisions": [{"seq": 2, "accepted": False}]},
          core=None)
    trace("S07: unpublished admission is not a decision", "TRACE S07",
          Trace().entry(A, "m1").check(B, "k1", "map-entry/m1.r1").snap(M, "s1", "add", "map-entry/m1.r1", published=False),
          {"map-entry/m1": {"snapshot_member": False, "in_snapshot": False}, "decisions": []}, core=None)
    trace("S07: missing admitting record ends membership", "TRACE S07 / contract §9",
          Trace().entry(A, "m1").check(B, "k1", "map-entry/m1.r1").snap(M, "s1", "add", "map-entry/m1.r1", present=False),
          {"map-entry/m1": {"snapshot_member": False, "in_snapshot": False}, "decisions": [{"seq": 2, "accepted": True}]},
          core=None)
    trace("S07: missing subject bytes", "TRACE S07",
          Trace().entry(A, "m1", present=False).check(B, "k1", "map-entry/m1.r1"),
          {"map-entry/m1": {"lifecycle": "missing", "in_snapshot": False}}, core=None)
    trace("S07: edited published bytes are a conflict", "TRACE S07",
          baseline().entry(A, "m1", title="edited"),
          {"map-entry/m1": {"lifecycle": "conflict", "hold": True, "in_snapshot": False}, "idea-note/n1": not_elig()})
    trace("missing dispute stays open", "contract §2 §5 (missing restrictive)",
          baseline().dispute(C, "d1", "idea-note/n1.r1", present=False), {"idea-note/n1": not_elig(disputed=True)})
    trace("withdrawn dispute stays open", "contract §5", baseline().dispute(C, "d1", "idea-note/n1.r1")
          .withdraw(C, "w1", "dispute/d1.r1"), {"idea-note/n1": not_elig(disputed=True)})
    trace("unpublished dispute has no effect", "contract P4", baseline().dispute(C, "d1", "idea-note/n1.r1", published=False),
          {"idea-note/n1": {"builder_eligible": True, "disputed": False}})
    trace("unpublished withdrawal has no effect", "contract P4", baseline().withdraw(A, "w1", "idea-note/n1.r1", published=False),
          {"idea-note/n1": {"lifecycle": "active", "builder_eligible": True}})
    trace("unpublished block has no effect and is not a decision", "contract P4 §11",
          baseline().admin(M, "a1", "block-reviewer", account=B, published=False),
          dict(ELIG, decisions=[{"seq": 2, "accepted": True}]))
    trace("missing resolution: its clearance is undone", "contract §5",
          baseline().dispute(C, "d1", "idea-note/n1.r1")
          .resolve_dispute(Q, "r1", "dispute/d1.r1", "objection-rejected", present=False),
          {"idea-note/n1": not_elig(disputed=True), "decisions": [{"seq": 6, "accepted": False}]})
    trace("missing upheld resolution is refused and imposes nothing", "contract §5 (published and present)",
          baseline().dispute(C, "d1", "idea-note/n1.r1")
          .resolve_dispute(Q, "r1", "dispute/d1.r1", "objection-upheld", present=False),
          {"idea-note/n1": not_elig(disputed=True, outcome="confirmed"), "decisions": [{"seq": 6, "accepted": False}]})
    trace("withdrawal whose bytes are missing still takes effect", "contract §6",
          baseline().withdraw(A, "w1", "idea-note/n1.r1", present=False),
          {"idea-note/n1": not_elig(lifecycle="withdrawn")})

    # ------------------------------------------------------------ admin
    trace("admin close-dispute is administrative", "contract §5 §7",
          baseline().dispute(C, "d1", "idea-note/n1.r1").admin(M, "a1", "close-dispute", subject="dispute/d1.r1"),
          {"idea-note/n1": not_elig(disputed=False, closed_administratively=True), "decisions": [{"seq": 6, "accepted": True}]})
    trace("admin close by a non-maintainer is refused", "contract §7",
          baseline().dispute(C, "d1", "idea-note/n1.r1").admin(B, "a1", "close-dispute", subject="dispute/d1.r1"),
          {"idea-note/n1": not_elig(disputed=True), "decisions": [{"seq": 6, "accepted": False}]})
    t = baseline().dispute(C, "d1", "idea-note/n1.r1").resolve_dispute(Q, "r1", "dispute/d1.r1", "objection-rejected")
    t.admin(M, "a1", "reopen-dispute", subject="dispute/d1.r1")
    trace("admin reopen undoes the resolution's clearance", "contract §5 §7 (reopen)", t,
          {"idea-note/n1": not_elig(disputed=True, closed_administratively=False), "decisions": [{"seq": 7, "accepted": True}]})
    t.resolve_dispute(Q, "r2", "dispute/d1.r1", "objection-rejected")
    trace("reopened dispute can be resolved again", "contract §5 (twin)", t,
          {"idea-note/n1": {"builder_eligible": True, "disputed": False}, "decisions": [{"seq": 8, "accepted": True}]})
    t = baseline().dispute(C, "d1", "idea-note/n1.r1").admin(M, "a1", "close-dispute", subject="dispute/d1.r1")
    t.admin(M, "a2", "reopen-dispute", subject="dispute/d1.r1").resolve_dispute(Q, "r1", "dispute/d1.r1", "objection-rejected")
    trace("admin close, reopen, then resolution", "contract §5", t,
          {"idea-note/n1": {"builder_eligible": True, "closed_administratively": False}})
    t = baseline().dispute(C, "d1", "idea-note/n1.r1").resolve_dispute(Q, "r1", "dispute/d1.r1", "objection-upheld")
    t.admin(M, "a1", "reopen-dispute", subject="dispute/d1.r1").resolve_dispute(Q, "r2", "dispute/d1.r1", "objection-rejected")
    trace("reopen does not undo an upheld objection's loss of authority", "contract §5 (P2)", t,
          {"idea-note/n1": not_elig(disputed=False, outcome="unsupported")})
    t = baseline().dispute(C, "d1", "idea-note/n1.r1").resolve_dispute(Q, "r1", "dispute/d1.r1", "objection-rejected")
    t.resolve_dispute(Q, "r2", "dispute/d1.r1", "objection-upheld")
    trace("a resolution of a closed dispute is refused", "contract §5", t,
          {"idea-note/n1": {"builder_eligible": True}, "decisions": [{"seq": 7, "accepted": False}]})
    trace("block makes the checker's checks unusable", "contract §7",
          baseline().admin(M, "a1", "block-reviewer", account=B),
          {"idea-note/n1": not_elig(), "map-entry/m1": {"coverage": "none", "in_snapshot": False, "snapshot_member": True}})
    trace("unblock lifts the block", "contract §7",
          baseline().admin(M, "a1", "block-reviewer", account=B).admin(M, "a2", "unblock-reviewer", account=B), ELIG)
    trace("an unblock that loses its effect is undone, the block stays", "contract §7",
          baseline().admin(M, "a1", "block-reviewer", account=B).admin(M, "a2", "unblock-reviewer", account=B)
          .admin(M, "a3", "redact", subject="admin/a2.r1"),
          {"idea-note/n1": not_elig(), "map-entry/m1": {"coverage": "none"}})
    trace("redacted block stays", "contract §7",
          baseline().admin(M, "a1", "block-reviewer", account=B).admin(M, "a3", "redact", subject="admin/a1.r1"),
          {"idea-note/n1": not_elig()})
    trace("redacting a subject: tombstone", "contract §3 §7",
          baseline().admin(M, "a1", "redact", subject="idea-note/n1.r1"),
          {"idea-note/n1": not_elig(lifecycle="redacted", publication="tombstone")})
    trace("admin withdraw", "contract §7", baseline().admin(M, "a1", "withdraw", subject="idea-note/n1.r1"),
          {"idea-note/n1": not_elig(lifecycle="withdrawn")})
    trace("admin redact of a missing target is refused", "contract §7",
          baseline().admin(M, "a1", "redact", subject="idea-note/zz.r1"), dict(ELIG, decisions=[{"seq": 2}, {"seq": 5, "accepted": False}]))
    trace("maintainers come from the table in effect at the seq", "contract §7",
          baseline().dispute(C, "d1", "idea-note/n1.r1").admin(M, "a1", "close-dispute", subject="dispute/d1.r1"),
          {"decisions": [{"seq": 6, "accepted": False}], "idea-note/n1": not_elig(disputed=True)},
          roles=[table(), table(6, maintainers=[])])
    trace("withdrawn admitting record ends membership; the replacement stays", "contract §9",
          two_entries().withdraw(M, "w1", "snapshot/s2.r1"),
          {"map-entry/m1": {"lifecycle": "superseded", "in_snapshot": False},
           "map-entry/m2": {"snapshot_member": False, "in_snapshot": False}}, core=None)

    # ------------------------------------------------------------ envelope refusals
    base = baseline().envelope()

    def bad(name, mutate):
        env = copy.deepcopy(base)
        mutate(env)
        trace(name, "contract §1", env, {"envelope_error": True})
    bad("refuse: duplicate seq", lambda e: e["events"][1].__setitem__("seq", 0))
    bad("refuse: bool seq", lambda e: e["events"][0].__setitem__("seq", False))
    bad("refuse: negative seq", lambda e: e["events"][0].__setitem__("seq", -1))
    bad("refuse: event_id reused with different fields", lambda e: e["events"][1].__setitem__("event_id", "e0"))
    bad("refuse: uppercase blob", lambda e: e["events"][0].__setitem__("blob", e["events"][0]["blob"].upper()))
    bad("refuse: non-decimal author", lambda e: e["events"][0].__setitem__("author", "alice"))
    bad("refuse: present without published", lambda e: e["events"][0].__setitem__("published", False))
    bad("refuse: missing field", lambda e: e["events"][0].pop("present"))

    def two_authors(e):
        x = copy.deepcopy(e["events"][0])
        x["seq"], x["event_id"], x["author"] = 40, "e40", B
        e["events"].append(x)
    bad("refuse: one record and blob, two authors", two_authors)
    bad("refuse: empty roles", lambda e: e.__setitem__("roles", []))
    bad("refuse: first table not at 0", lambda e: e.__setitem__("roles", [table(1)]))
    bad("refuse: tables share from_seq", lambda e: e.__setitem__("roles", [table(), table(0)]))
    bad("refuse: policy not in policies", lambda e: e.__setitem__("roles", [table(policy=V2)]))
    bad("refuse: empty table provenance", lambda e: e.__setitem__("roles", [table(provenance="")]))
    bad("refuse: table lacks a field", lambda e: e["roles"][0].pop("qualified"))
    bad("refuse: bad core entry", lambda e: e.__setitem__("core", {"entries": ["idea-note/n1"], "provenance": "p"}))
    bad("refuse: empty core provenance", lambda e: e.__setitem__("core", {"entries": ["map-entry/m1"], "provenance": ""}))
    bad("refuse: a version 3 envelope", lambda e: e.__setitem__("version", 3))
    bad("refuse: a bool version", lambda e: e.__setitem__("version", True))

    latch_traces()


LATCH = "contract v4 latch rule"
READING = "oracle reading (v4 latch rule)"


def latch_traces():
    """Version 4: the single latch rule (L1 to L3) applied after every timeline point. The traces
    whose source starts with LATCH have expectations derived from the contract text (section
    "Transitions and the latch rule", and "Disputes"); those whose source starts with READING
    would pin one of the oracle's own numbered readings (since v4.1 there are none: the contract
    states what R9, R10 and R12 used to read). None was taken from running the oracle."""
    def disagreement():
        return Trace().entry(A, "m1").check(B, "k1", "map-entry/m1.r1") \
            .check(C, "k3", "map-entry/m1.r1", verdicts={"C1": "unsupported"})

    # -------------------------------------------------- T4: an unblock makes a disagreement count (R3-S8)
    # (The review's account 201 is not in the fixture table; the blocked checker here is C.)
    t = baseline().admin(M, "a1", "block-reviewer", account=C)
    t.check(C, "k3", "idea-note/n1.r1", verdicts={"C1": "unsupported"}, map_entries=["map-entry/m1.r1"])
    t.admin(M, "a2", "unblock-reviewer", account=C)
    t.check(C, "k3", "idea-note/n1.r1", rev=2, verdicts={"C1": "confirmed"}, map_entries=["map-entry/m1.r1"],
            justification="revised")
    trace("v4 R3-S8: an unblock makes a disagreement count; a later revision to confirmed does not clear it",
          LATCH + " T4, L2; consequence 'no silent clearance'", t,
          {"idea-note/n1": not_elig(disputed=True, coverage="complete", outcome="confirmed"),
           "map-entry/m1": {"in_snapshot": True},
           "decisions": [{"seq": 5, "accepted": True}, {"seq": 7, "accepted": True}]})
    t = baseline().admin(M, "a1", "block-reviewer", account=C)
    t.check(C, "k3", "idea-note/n1.r1", verdicts={"C1": "confirmed"}, map_entries=["map-entry/m1.r1"])
    t.admin(M, "a2", "unblock-reviewer", account=C)
    trace("v4 R3-S8 twin: an unblock that brings back an agreeing verdict latches nothing",
          LATCH + " T4 (twin)", t, {"idea-note/n1": {"builder_eligible": True, "disputed": False}})

    # -------------------------------------------------- T6: a check published before its subject
    t = Trace().preblob(map_entry("m1"))
    t.check(B, "k1", "map-entry/m1.r1").check(C, "k3", "map-entry/m1.r1", verdicts={"C1": "unsupported"})
    t.entry(A, "m1")
    trace("v4: checks published before their subject latch when the subject is published",
          LATCH + " T6, L2", t,
          {"map-entry/m1": {"disputed": True, "coverage": "complete", "outcome": "unsupported"}}, core=None)
    t = Trace().preblob(map_entry("m1"))
    t.check(B, "k1", "map-entry/m1.r1").check(C, "k3", "map-entry/m1.r1").entry(A, "m1")
    trace("v4 twin: agreeing orphan checks latch nothing", LATCH + " T6 (twin)", t,
          {"map-entry/m1": {"disputed": False, "coverage": "complete", "outcome": "confirmed"}}, core=None)

    # -------------------------------------------------- T1 after a ruling: a new disagreeing revision
    t = disagreement().resolve_disagreement(Q, "r1", "map-entry/m1.r1", "C1", "claim-supported")
    t.check(C, "k3", "map-entry/m1.r1", rev=2, verdicts={"C1": "unsupported"}, justification="still wrong")
    trace("v4: after a ruling, a new revision of the objecting check that disagrees opens a new episode",
          LATCH + " T1, L3; consequence 'a new verdict the ruling never saw'", t,
          {"map-entry/m1": {"disputed": True, "outcome": "confirmed"},
           "decisions": [{"seq": 3, "accepted": True}]}, core=None)
    t.resolve_disagreement(Q, "r2", "map-entry/m1.r1", "C1", "claim-supported")
    trace("v4: a second ruling is accepted for the new episode and clears it",
          LATCH + " L3; Resolutions (accepted only when an episode is open)", t,
          {"map-entry/m1": {"disputed": False, "outcome": "confirmed", "coverage": "complete"},
           "decisions": [{"seq": 3, "accepted": True}, {"seq": 5, "accepted": True}]}, core=None)
    t = disagreement().resolve_disagreement(Q, "r1", "map-entry/m1.r1", "C1", "claim-supported")
    t.check(C, "k3", "map-entry/m1.r1", rev=2, verdicts={"C1": "confirmed"}, justification="convinced")
    trace("v4 twin: a new revision agreeing with the ruling opens nothing", LATCH + " L3 (twin)", t,
          {"map-entry/m1": {"disputed": False, "outcome": "confirmed"}}, core=None)
    t = disagreement().resolve_disagreement(Q, "r1", "map-entry/m1.r1", "C1", "claim-supported")
    t.check(D, "k4", "map-entry/m1.r1")
    trace("v4: a new verdict agreeing with the ruling opens nothing while the old conflict still counts",
          LATCH + " L3; consequence 'no re-latch by an unrelated event'", t,
          {"map-entry/m1": {"disputed": False, "outcome": "confirmed"}}, core=None)
    t = disagreement().resolve_disagreement(Q, "r1", "map-entry/m1.r1", "C1", "claim-unsupported")
    t.check(D, "k4", "map-entry/m1.r1")
    trace("v4: after claim-unsupported, a new confirming verdict opens a new episode; the restriction stays",
          LATCH + " L3; consequence 'claim-unsupported restriction stays permanent'", t,
          {"map-entry/m1": {"disputed": True, "outcome": "unsupported"},
           "decisions": [{"seq": 3, "accepted": True}]}, core=None)

    # -------------------------------------------------- T4 after a ruling: a covered verdict comes back
    t = disagreement().admin(M, "a1", "block-reviewer", account=C)
    t.resolve_disagreement(Q, "r1", "map-entry/m1.r1", "C1", "claim-supported")
    t.admin(M, "a2", "unblock-reviewer", account=C)
    trace("v4: after a ruling, an unblock that only brings back a covered verdict opens nothing",
          LATCH + " T4, L3 (COVERS the witnesses); consequence 'no re-latch'", t,
          {"map-entry/m1": {"disputed": False, "outcome": "confirmed", "coverage": "complete"},
           "decisions": [{"seq": 3, "accepted": True}, {"seq": 4, "accepted": True},
                         {"seq": 5, "accepted": True}]}, core=None)
    t = disagreement().resolve_disagreement(Q, "r1", "map-entry/m1.r1", "C1", "claim-supported")
    t.admin(M, "a1", "block-reviewer", account=C)
    t.check(C, "k3", "map-entry/m1.r1", rev=2, verdicts={"C1": "unsupported"}, justification="still wrong")
    t.admin(M, "a2", "unblock-reviewer", account=C)
    trace("v4 twin: after a ruling, an unblock that brings back a verdict the ruling never saw opens a new episode",
          LATCH + " T4, L3 (twin)", t,
          {"map-entry/m1": {"disputed": True}, "decisions": [{"seq": 6, "accepted": True}]}, core=None)

    # -------------------------------------------------- T3: returning bytes
    t = disagreement().resolve_disagreement(Q, "r1", "map-entry/m1.r1", "C1", "claim-supported")
    t.avail(1, False).avail(1, True)
    trace("v4: after a ruling, a covered confirming verdict whose bytes return opens nothing",
          LATCH + " T3, L3; consequence 'no re-latch'", t,
          {"map-entry/m1": {"disputed": False, "outcome": "confirmed"}}, core=None)
    t = disagreement().resolve_disagreement(Q, "r1", "map-entry/m1.r1", "C1", "claim-unsupported")
    t.check(D, "k4", "map-entry/m1.r1", present=False)
    t.avail(4, True)
    trace("v4: after claim-unsupported, the bytes of an unseen confirming check returning open a new episode",
          LATCH + " T3, L3", t, {"map-entry/m1": {"disputed": True, "outcome": "unsupported"}}, core=None)
    t = Trace().entry(A, "m1").check(B, "k1", "map-entry/m1.r1", present=False)
    t.check(C, "k3", "map-entry/m1.r1", verdicts={"C1": "unsupported"}).avail(1, True)
    trace("v4: a confirming check's bytes arriving after a dissent latch at the availability change",
          LATCH + " T3, L2", t, {"map-entry/m1": {"disputed": True, "outcome": "unsupported"}}, core=None)

    # -------------------------------------------------- T5: a roles table between events or after the last
    roles_t5 = [table(), table(2, acting_for={B: [A]}), table(5)]
    t = Trace().entry(A, "m1").check(B, "k1", "map-entry/m1.r1").skip(3)
    t.check(C, "k3", "map-entry/m1.r1", verdicts={"C1": "unsupported"})
    trace("v4: a roles table after the last event makes a disagreeing checker eligible again (latched at seq 5)",
          LATCH + " T5, L2 (timeline point 'after the last event')", t,
          {"map-entry/m1": {"disputed": True, "outcome": "unsupported"}}, roles=roles_t5, core=None)
    t = Trace().entry(A, "m1").check(B, "k1", "map-entry/m1.r1").skip(3)
    t.check(C, "k3", "map-entry/m1.r1", verdicts={"C1": "unsupported"}).skip(10).entry(D, "m9")
    trace("v4: a roles table between events makes a disagreeing checker eligible again (latched at a non-event point)",
          LATCH + " T5, L2 (timeline point 'between events')", t,
          {"map-entry/m1": {"disputed": True}, "map-entry/m9": {"disputed": False}}, roles=roles_t5, core=None)
    t = Trace().entry(A, "m1").check(B, "k1", "map-entry/m1.r1").skip(3)
    t.check(C, "k3", "map-entry/m1.r1", verdicts={"C1": "unsupported"}).skip(10)
    t.resolve_disagreement(Q, "r1", "map-entry/m1.r1", "C1", "claim-supported")
    trace("v4: the episode opened at a non-event point is on record: a later ruling is accepted and clears it",
          LATCH + " T5; Resolutions", t,
          {"map-entry/m1": {"disputed": False, "outcome": "confirmed"},
           "decisions": [{"seq": 10, "accepted": True}]}, roles=roles_t5, core=None)
    t = Trace().entry(A, "m1").check(B, "k1", "map-entry/m1.r1").skip(3)
    t.check(C, "k3", "map-entry/m1.r1", verdicts={"C1": "unsupported"})
    t.resolve_disagreement(Q, "r1", "map-entry/m1.r1", "C1", "claim-supported")
    trace("v4: a ruling before the episode opens is refused and never clears the later episode",
          LATCH + " Causality (P3); Resolutions", t,
          {"map-entry/m1": {"disputed": True, "outcome": "unsupported"},
           "decisions": [{"seq": 4, "accepted": False}]}, roles=roles_t5, core=None)
    t = Trace().entry(A, "m1").check(B, "k1", "map-entry/m1.r1").skip(3)
    t.check(C, "k3", "map-entry/m1.r1", verdicts={"C1": "unsupported"})
    trace("v4 twin: without the restoring table the checker stays ineligible; nothing latches",
          LATCH + " T5 (twin)", t,
          {"map-entry/m1": {"disputed": False, "outcome": "unsupported", "coverage": "complete"}},
          roles=roles_t5[:2], core=None)

    # -------------------------------------------------- T7: removal of a current-policy verdict
    roles_t7 = [table(), table(2, policy=V2, policies=[V1, V2])]

    def hidden():
        t = Trace().entry(A, "m1").check(B, "k1", "map-entry/m1.r1").skip(3)
        t.check(D, "k4", "map-entry/m1.r1", policy=V2)
        t.check(C, "k3", "map-entry/m1.r1", verdicts={"C1": "unsupported"})          # older policy V1, hidden
        return t
    trace("v4: redacting a current-policy check exposes older-policy verdicts that disagree (latched)",
          LATCH + " T7, L2", hidden().admin(M, "a1", "redact", subject="check/k4.r1"),
          {"map-entry/m1": {"disputed": True, "needs_reassessment": True, "outcome": "unsupported"},
           "decisions": [{"seq": 5, "accepted": True}]}, roles=roles_t7, core=None)
    trace("v4 twin: while the current-policy check counts, the older disagreement is hidden",
          LATCH + " T7 (twin)", hidden(),
          {"map-entry/m1": {"disputed": False, "needs_reassessment": False, "outcome": "confirmed"}},
          roles=roles_t7, core=None)

    # -------------------------------------------------- rulings
    t = disagreement().resolve_disagreement(Q, "r1", "map-entry/m1.r1", "C1", "claim-supported")
    t.resolve_disagreement(Q, "r2", "map-entry/m1.r1", "C1", "claim-unsupported")
    trace("v4: a second ruling is refused when no episode is open", LATCH + " Resolutions (accepted only when "
          "an episode is open)", t,
          {"map-entry/m1": {"disputed": False, "outcome": "confirmed"},
           "decisions": [{"seq": 3, "accepted": True}, {"seq": 4, "accepted": False}]}, core=None)
    t = disagreement().resolve_disagreement(Q, "r1", "map-entry/m1.r1", "C1", "claim-supported")
    t.withdraw(Q, "w1", "resolution/r1.r1")
    trace("v4: a ruling that loses its positive effect reopens the episode it cleared",
          LATCH + " (episode reopens if every ruling that cleared it loses its positive effect)", t,
          {"map-entry/m1": {"disputed": True}}, core=None)
    t.resolve_disagreement(Q, "r2", "map-entry/m1.r1", "C1", "claim-supported")
    trace("v4: a replacement ruling is accepted for the reopened episode", LATCH + " Resolutions", t,
          {"map-entry/m1": {"disputed": False, "outcome": "confirmed"},
           "decisions": [{"seq": 3, "accepted": True}, {"seq": 5, "accepted": True}]}, core=None)
    trace("v4: a block of the dissenting checker does not silently clear the episode",
          LATCH + " T4; consequence 'no silent clearance'",
          disagreement().admin(M, "a1", "block-reviewer", account=C),
          {"map-entry/m1": {"disputed": True, "outcome": "confirmed"}}, core=None)
    t = disagreement().entry(A, "m1", rev=2).check(B, "k1", "map-entry/m1.r2", rev=2)
    trace("v4: a new subject revision has its own verdict sets and episodes",
          LATCH + " T6 (verdict sets are per revision); 'disputed (latched part)'", t,
          {"map-entry/m1": {"revision": 2, "disputed": False, "outcome": "confirmed", "coverage": "complete"}},
          core=None)

    # -------------------------------------------------- v4.1: a roles table at an event's seq is a point just BEFORE it
    roles_r9 = [table(), table(2, acting_for={B: [A]}), table(4)]
    t = Trace().entry(A, "m1").check(B, "k1", "map-entry/m1.r1").skip(3)
    t.check(C, "k3", "map-entry/m1.r1", verdicts={"C1": "unsupported"})
    t.resolve_disagreement(Q, "r1", "map-entry/m1.r1", "C1", "claim-supported")
    # v4.1 changed this expectation (it was "refused, disputed" under reading R9): the table at
    # seq 4 is a point of its own just before the ruling, "so the event at that seq is judged with
    # every episode the table opened (... a ruling there can clear it)".
    trace("v4.1: a ruling at the seq where a roles table opens the episode is accepted and clears it",
          LATCH + " Timeline points (v4.1: a table at an event's seq is a point just before it); Resolutions", t,
          {"map-entry/m1": {"disputed": False, "outcome": "confirmed"},
           "decisions": [{"seq": 4, "accepted": True}]},
          roles=roles_r9, core=None)
    # The same through T5's current-policy switch: two V2 verdicts that disagree are hidden by a
    # current V1 check until the table at seq 4 makes V2 current; the claim-unsupported ruling at
    # seq 4 is judged after that point, so it is accepted and clears the episode.
    roles_pol = [table(policies=[V1, V2]), table(4, policy=V2, policies=[V1, V2])]
    t = Trace().entry(A, "m1").check(D, "k4", "map-entry/m1.r1")
    t.check(B, "k1", "map-entry/m1.r1", policy=V2).check(C, "k3", "map-entry/m1.r1", policy=V2,
                                                         verdicts={"C1": "unsupported"})
    t.resolve_disagreement(Q, "r1", "map-entry/m1.r1", "C1", "claim-unsupported")
    trace("v4.1: a policy switch at a ruling's seq opens the episode before the ruling, which is accepted",
          LATCH + " T5 (current policy); Timeline points (v4.1); Resolutions", t,
          {"map-entry/m1": {"disputed": False, "outcome": "unsupported", "needs_reassessment": False},
           "decisions": [{"seq": 4, "accepted": True}]}, roles=roles_pol, core=None)
    t = Trace().entry(A, "m1").check(D, "k4", "map-entry/m1.r1")
    t.check(B, "k1", "map-entry/m1.r1", policy=V2).check(C, "k3", "map-entry/m1.r1", policy=V2,
                                                         verdicts={"C1": "unsupported"})
    trace("v4.1 twin: while V1 is current the V2 disagreement is hidden (no episode, a ruling would be refused)",
          LATCH + " T5 (twin)", t.resolve_disagreement(Q, "r1", "map-entry/m1.r1", "C1", "claim-unsupported"),
          {"map-entry/m1": {"disputed": False, "outcome": "confirmed"},
           "decisions": [{"seq": 4, "accepted": False}]}, roles=roles_pol[:1], core=None)
    # After a claim-supported ruling the outcome is confirmed, so readiness turns on "disputed" alone.
    # D's unsupported check, published while D is blocked, counts only once D is unblocked AND the
    # table at seq 9 (the add's own seq) lifts acting_for: the new episode opens at the point 9.
    roles_r9b = [table(), table(6, acting_for={D: [A]}), table(9)]
    t = disagreement().resolve_disagreement(Q, "r1", "map-entry/m1.r1", "C1", "claim-supported")
    t.admin(M, "a1", "block-reviewer", account=D).check(D, "k5", "map-entry/m1.r1", verdicts={"C1": "unsupported"})
    t.skip(7).admin(M, "a2", "unblock-reviewer", account=D).skip(9).snap(M, "s1", "add", "map-entry/m1.r1")
    # Expectation unchanged by v4.1; the reason is now the contract's: the episode the table at
    # seq 9 opens is on record when the add at seq 9 is judged ("a snapshot decision there sees
    # the dispute").
    trace("v4.1: an add at the seq of a table that makes an uncovered dissent count sees the dispute and is refused",
          LATCH + " T5, L3; Timeline points (v4.1); Snapshot readiness", t,
          {"map-entry/m1": {"disputed": True, "outcome": "confirmed", "snapshot_member": False},
           "decisions": [{"seq": 3, "accepted": True}, {"seq": 4, "accepted": True}, {"seq": 7, "accepted": True},
                         {"seq": 9, "accepted": False}]}, roles=roles_r9b, core=None)

    # -------------------------------------------------- the witness grows only where L1 applies (v4.1)
    # k4 (D, confirmed) counts while the episode is open but while no conflict exists (C blocked),
    # and no longer counts at the ruling's seq (D blocked): the ruling never covered it.
    t = disagreement().admin(M, "a1", "block-reviewer", account=C).check(D, "k4", "map-entry/m1.r1")
    t.admin(M, "a2", "block-reviewer", account=D)
    t.resolve_disagreement(Q, "r1", "map-entry/m1.r1", "C1", "claim-unsupported")
    t.admin(M, "a3", "unblock-reviewer", account=C).admin(M, "a4", "unblock-reviewer", account=D)
    trace("v4.1: a verdict counted only while no conflict existed is not covered by the ruling",
          LATCH + " L1, L3 (v4.1: WITNESS 'at a point where L1 applies')", t,
          {"map-entry/m1": {"disputed": True, "outcome": "unsupported"},
           "decisions": [{"seq": 6, "accepted": True}, {"seq": 7, "accepted": True}, {"seq": 8, "accepted": True}]},
          core=None)

    # -------------------------------------------------- L3: "the latest clearing ruling's outcome"
    t = disagreement().resolve_disagreement(Q, "r1", "map-entry/m1.r1", "C1", "claim-supported")
    t.check(C, "k3", "map-entry/m1.r1", rev=2, verdicts={"C1": "unsupported"}, justification="still wrong")
    t.resolve_disagreement(Q, "r2", "map-entry/m1.r1", "C1", "claim-unsupported")
    t.check(D, "k4", "map-entry/m1.r1", verdicts={"C1": "unsupported"})
    trace("v4: L3 compares a new verdict with the LATEST clearing ruling (claim-unsupported): an unsupported one opens nothing",
          LATCH + " L3 ('the latest clearing ruling's outcome')", t,
          {"map-entry/m1": {"disputed": False, "outcome": "unsupported"},
           "decisions": [{"seq": 3, "accepted": True}, {"seq": 5, "accepted": True}]}, core=None)

    # -------------------------------------------------- a ruling's bytes lost and returned
    t = disagreement().resolve_disagreement(Q, "r1", "map-entry/m1.r1", "C1", "claim-supported")
    t.avail(3, False).avail(3, True)
    trace("v4: a ruling whose bytes went missing never clears again, even when they return",
          LATCH + " Resolutions ('can never clear ... a latch again'); episode reopens", t,
          {"map-entry/m1": {"disputed": True}}, core=None)
    t.resolve_disagreement(Q, "r2", "map-entry/m1.r1", "C1", "claim-supported")
    trace("v4: then a replacement ruling is accepted for the reopened episode and clears it",
          LATCH + " Resolutions ('a replacement resolution may then be accepted')", t,
          {"map-entry/m1": {"disputed": False, "outcome": "confirmed"},
           "decisions": [{"seq": 3, "accepted": True}, {"seq": 6, "accepted": True}]}, core=None)

    # -------------------------------------------------- V while the subject is void (v4.1, T6)
    t = Trace().entry(A, "m1", present=False).check(B, "k1", "map-entry/m1.r1")
    t.check(C, "k3", "map-entry/m1.r1", verdicts={"C1": "unsupported"}).admin(M, "a1", "block-reviewer", account=C)
    t.avail(0, True)
    trace("v4.1: a conflict that counts while the subject's bytes are missing latches",
          LATCH + " T6 (v4.1: the subject's missing bytes do NOT change V; its conflicts still latch)", t,
          {"map-entry/m1": {"lifecycle": "active", "disputed": True, "outcome": "confirmed"}}, core=None)

def traces():
    """The fixed traces, built in memory (the test calls this; nothing is written)."""
    TRACES.clear()
    build()
    out = []
    for tr in TRACES:
        if tr["envelope"] is None:
            out.append({"name": tr["name"], "source": tr["source"],
                        "not_expressible": "research_form.validate requires at least one claim in a map entry and an "
                                           "idea note, so an empty claim list cannot be a record"})
        else:
            out.append(tr)
    return out


if __name__ == "__main__":
    print(len(traces()), "traces")
