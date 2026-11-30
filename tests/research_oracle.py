"""An independent reference oracle for the research state contract `qpcp-research-state/4`
(v3 with clarifications v3.1 and v3.2, and version 4's single latch rule L1 to L3 with conflict
episodes, as amended in v4.1; an availability change has exactly seq, event_id and present; a
version 3 envelope is an EnvelopeError).

    oracle(envelope) -> {"states", "decisions", "holds", "reports"}

Shape: no forward pass. A View(k, now) is the state of the first k events (in seq order),
computed from scratch by queries over that prefix, with the roles table and the byte
availability AS OF seq `now`. Per-event and per-point historical facts are memoised, each judged
on its own prefix with "now" pinned to its seq:

    accepted(j)        is event j an accepted revision of its identity          (section 2)
    withdrawal(j)      is withdrawal event j accepted                           (section 6)
    decision(j)        the decision of an admin, snapshot or resolution event   (sections 5, 7, 9)
    opened(p)          the (subject, revision, claim) triples whose conflict episode opens at
                       timeline point p (L2 or L3), judged on the state AT p    (latch rule)
    cleared_by(r)      the episodes ruling r cleared: those open on its prefix  (latch rule)
    covers(r)          the verdicts ruling r covers                             (latch rule, L3)
    witness(E, s)      the verdicts episode E gained by L1 at points before s   (latch rule)

Timeline points (v4) are every kept event's seq, every availability change's seq and every roles
table's from_seq, keyed (seq, 1); a table whose from_seq equals an event's seq adds the point
(seq, 0) just before that event (v4.1, R9). The state at point (p, 1) is View(events with
seq <= p, now = p); at (p, 0) it is View(events with seq < p, now = p). An episode is the
pair of a triple (S, n, c) and the point q that opened it; it is open in a View unless some ruling
that cleared it clears in that View. Nothing is carried forward: a View asks opened(q) for the
points before its now, and each opened(q) asks its own View. output() evaluates opened() over the
points in order only to keep the recursion shallow; the facts are the same in any order.

The final state is View(all events, now = None: the last roles table and the last change), which
is the state at the last point.

Availability (v3). An event's `present` is whether its bytes were available when it was observed
published. The envelope's ordered `availability` changes {"seq", "event_id", "present"} override
it from their seq on: the availability of event e at seq s is its last change with seq <= s,
else its own `present`. Every View answers availability at its own `now`, so every memoised
historical judgement uses availability AS OF ITS PREFIX, never the final value; only the final
View uses the last change. Bytes missing now never rewrite a decision taken while they were
present (P3); they only remove the record's positive effect now (P2).

Readings (where the contract is silent, the more conservative one):
  R1  The availability list may come in any order; it is applied in seq order (as the events
      are). An unordered list is not an EnvelopeError (the error list does not name it).
  R2  Repeated identical availability changes are not dropped as duplicates: any repeated seq
      across events and changes is an EnvelopeError. A no-op change (same value) is allowed.
  R3  (stated in v3.1) A change naming a published event that was dropped as an identity
      duplicate (same identity, blob and author) applies to the kept event: same bytes, same
      availability. It must still come after the named event's seq. Of such duplicates the kept
      one is the earliest PUBLISHED delivery (the earliest delivery if none is published).
  R4  (retired by v4) The v3.1 reading that latched a disagreement only at a check's publication
      and at an availability change that made its verdicts count is withdrawn. Version 4 states
      one rule, L1 to L3, applied after every timeline point (event seq, availability change seq,
      roles table from_seq); R9 to R13 are this oracle's readings of it.
  R5  (stated in v3.1) A resolution whose bytes were unavailable at any change since its publication (up to the
      View's now) never clears again, even if the bytes return: "can never clear a dispute or a
      latch". In v4 this means it never clears a conflict episode again, so every episode it
      cleared reopens unless another ruling that cleared it still clears. Its permanent
      unsupported ruling stays. The "episode open" test of a later resolution uses the same rule,
      so a replacement resolution can be accepted. R5 applies to resolutions only: a check's,
      admin's or snapshot record's positive effect returns with its bytes (availability now is
      the last change).
  R6  A co-author list that is not a list of decimal account ids makes the check uncountable.
  R7  (reversed by v3.1) A roles table with an unknown field is an EnvelopeError; the listed
      keys are all required and typed.
  R8  (v3.1) A repair covers the versions on record when it was accepted: a repair-conflict
      lifts only the conflicts whose versions both precede it; a later version with other
      bytes is a new conflict, held until a new repair.
  R9  (v4.1: the contract now states the point before an event; this reading only keys it) A
      roles table whose from_seq equals an event's seq makes the point (seq, 0) just before that
      event's point (seq, 1); every other point is (seq, 1). An event at seq s is judged on the
      events strictly before s, with the table and availability at s and the episodes of every
      point before (s, 1) on record, so it sees what a table at s opened (a ruling there can
      clear it). Episodes are identified by the point key; the contract identifies them by seq,
      and no two episodes of one (k, n, c) can open at one seq (one opened at (s, 0) can be
      cleared only by a ruling at s, which covers all of V there, so L3 opens nothing at (s, 1)).
  R10 (v4.1: now the contract's text) A witness grows only at points where L1 applies. Kept
      here: the verdicts of the opening point join it, and when several episodes of (k, n, c)
      are open at a point all of them gain the verdicts.
  R11 (v4.1: now the contract's text) A ruling naming revision n is accepted if an episode of
      (k, n, c) is open, current or not, and covers V(k, n, c) only if n is current at its seq.
      Kept here: the witnesses it covers are those gained at points before its own point.
  R12 (v4.1: now the contract's text, T6) V never reads the subject's lifecycle.
  R13 (v4.1: now the contract's text) L2 is "no episode exists"; the latest clearing ruling is
      the greatest seq among those that clear now; an unknown verdict always differs from it.

Python 3 standard library only; pure (no I/O, clock, randomness or environment).
"""

import re
import sys

SUBJECT_TYPES = ("map-entry", "idea-note")
DECISION_TYPES = ("snapshot", "admin", "resolution")
HEX40 = re.compile(r"[0-9a-f]{40}")
DECIMAL = re.compile(r"[0-9]+")
REF_RE = re.compile(r"([a-z-]+)/([a-z0-9][a-z0-9-]{0,63})\.r([1-9][0-9]*)")
CORE_ENTRY = re.compile(r"map-entry/[a-z0-9][a-z0-9-]{0,63}")
EVENT_KEYS = ("seq", "event_id", "author", "blob", "published", "present", "record")
TABLE_KEYS = ("from_seq", "provenance", "owners", "maintainers", "maintainer_owner", "maintainer_operated",
              "qualified", "acting_for", "policy", "policies")


class EnvelopeError(Exception):
    pass


def parse_ref(ref):
    """(type, id, revision) of `type/id.rn`, or None."""
    if not isinstance(ref, str):
        return None
    m = REF_RE.fullmatch(ref)
    return (m.group(1), m.group(2), int(m.group(3))) if m else None


def ident_of_ref(ref):
    p = parse_ref(ref)
    return (p[0], p[1]) if p else None


def key(ident):
    return f"{ident[0]}/{ident[1]}"


# ====================================================================== section 1: the envelope

def _is_int(v):
    return type(v) is int


def _is_str_list(v):
    return isinstance(v, list) and all(isinstance(x, str) for x in v)


def _check_event(e):
    if not isinstance(e, dict):
        raise EnvelopeError("an event is not an object")
    for k in EVENT_KEYS:
        if k not in e:
            raise EnvelopeError(f"an event lacks {k}")
    if not _is_int(e["seq"]) or e["seq"] < 0:
        raise EnvelopeError("seq is not a non-negative int")
    if not isinstance(e["event_id"], str) or not 1 <= len(e["event_id"]) <= 80:
        raise EnvelopeError("event_id is not a 1..80 character string")
    if not isinstance(e["author"], str) or not DECIMAL.fullmatch(e["author"]):
        raise EnvelopeError("author is not a decimal string")
    if not isinstance(e["blob"], str) or not HEX40.fullmatch(e["blob"]):
        raise EnvelopeError("blob is not 40 lowercase hex")
    if type(e["published"]) is not bool or type(e["present"]) is not bool:
        raise EnvelopeError("published/present is not a bool")
    if e["present"] and not e["published"]:
        raise EnvelopeError("present is true while published is false")
    r = e["record"]
    if not isinstance(r, dict):
        raise EnvelopeError("record is not an object")
    if not isinstance(r.get("type"), str) or not isinstance(r.get("id"), str) or not _is_int(r.get("revision")):
        raise EnvelopeError("record lacks type/id/revision")


def _is_decimal(v):
    return isinstance(v, str) and DECIMAL.fullmatch(v) is not None


def _is_nonempty_str(v):
    return isinstance(v, str) and v != ""


def _is_distinct_ids(v):
    return isinstance(v, list) and all(_is_decimal(x) for x in v) and len(set(v)) == len(v)


def _check_table(t):
    if not isinstance(t, dict):
        raise EnvelopeError("a roles table is not an object")
    for k in TABLE_KEYS:
        if k not in t:
            raise EnvelopeError(f"a roles table lacks {k}")
    for k in t:
        if k not in TABLE_KEYS:
            raise EnvelopeError(f"a roles table has an unknown field {k!r}")
    if not _is_int(t["from_seq"]) or t["from_seq"] < 0:
        raise EnvelopeError("from_seq is not a non-negative int")
    for k in ("provenance", "maintainer_owner", "policy"):
        if not _is_nonempty_str(t[k]):
            raise EnvelopeError(f"a roles table's {k} is not a non-empty string")
    if not isinstance(t["owners"], dict) or not all(_is_decimal(a) and _is_nonempty_str(o)
                                                     for a, o in t["owners"].items()):
        raise EnvelopeError("owners is not a map from decimal account id to a non-empty owner string")
    for k in ("maintainers", "maintainer_operated", "qualified"):
        if not _is_distinct_ids(t[k]):
            raise EnvelopeError(f"{k} is not a list of distinct decimal account ids")
    if not isinstance(t["acting_for"], dict) or not all(_is_decimal(a) and _is_distinct_ids(v)
                                                         for a, v in t["acting_for"].items()):
        raise EnvelopeError("acting_for is not a map from decimal account id to distinct account ids")
    pol = t["policies"]
    if not isinstance(pol, list) or not all(_is_nonempty_str(x) for x in pol) or len(set(pol)) != len(pol):
        raise EnvelopeError("policies is not a list of distinct non-empty strings")
    if t["policy"] not in pol:
        raise EnvelopeError("policy is not in policies")


def _check_change(c):
    if not isinstance(c, dict):
        raise EnvelopeError("an availability change is not an object")
    for k in ("seq", "event_id", "present"):
        if k not in c:
            raise EnvelopeError(f"an availability change lacks {k}")
    if set(c) != {"seq", "event_id", "present"}:
        raise EnvelopeError("an availability change has a field other than seq, event_id and present")
    if not _is_int(c["seq"]) or c["seq"] < 0:
        raise EnvelopeError("an availability change's seq is not a non-negative int")
    if not isinstance(c["event_id"], str):
        raise EnvelopeError("an availability change's event_id is not a string")
    if type(c["present"]) is not bool:
        raise EnvelopeError("an availability change's present is not a bool")


def _validate(env):
    """(kept events sorted by seq, roles, core, reports, availability changes), where each change
    is (seq, event_id of the kept event, present), sorted by seq."""
    if not isinstance(env, dict):
        raise EnvelopeError("the envelope is not an object")
    for k in ("version", "events", "availability", "roles", "core"):
        if k not in env:
            raise EnvelopeError(f"the envelope lacks {k}")
    if not _is_int(env["version"]) or env["version"] != 4:
        raise EnvelopeError("version is not 4")
    if not isinstance(env["events"], list) or not isinstance(env["roles"], list) \
            or not isinstance(env["availability"], list):
        raise EnvelopeError("events/availability/roles is not a list")
    for e in env["events"]:
        _check_event(e)
    for c in env["availability"]:
        _check_change(c)
    roles = env["roles"]
    if not roles:
        raise EnvelopeError("roles is empty")
    for t in roles:
        _check_table(t)
    if roles[0]["from_seq"] != 0:
        raise EnvelopeError("the first roles table's from_seq is not 0")
    seqs = [t["from_seq"] for t in roles]
    if len(set(seqs)) != len(seqs):
        raise EnvelopeError("two roles tables share a from_seq")
    if seqs != sorted(seqs):
        raise EnvelopeError("roles tables are not in from_seq order")
    core = env["core"]
    if core is not None:
        if not isinstance(core, dict) or "entries" not in core or "provenance" not in core:
            raise EnvelopeError("core is malformed")
        if not isinstance(core["entries"], list) or not all(isinstance(x, str) and CORE_ENTRY.fullmatch(x)
                                                             for x in core["entries"]):
            raise EnvelopeError("core entries are not map-entry/<id> strings")
        if not _is_nonempty_str(core["provenance"]):
            raise EnvelopeError("core provenance is not a non-empty string")

    reports = []
    # Identical deliveries of one event_id collapse first, then seq must be unique.
    by_id = {}
    for e in env["events"]:
        prev = by_id.get(e["event_id"])
        if prev is None:
            by_id[e["event_id"]] = e
        elif prev != e:
            raise EnvelopeError(f"event_id {e['event_id']!r} is delivered with different fields")
        else:
            reports.append(f"duplicate delivery of event_id {e['event_id']!r} dropped")
    events = sorted(by_id.values(), key=lambda e: e["seq"])
    if len({e["seq"] for e in events}) != len(events):
        raise EnvelopeError("two events share a seq")
    # Same record identity and blob: one author only; a second delivery is a duplicate.
    # Of such duplicates the PUBLISHED delivery is kept (the earliest published one; if none is
    # published, the earliest): an unpublished delivery never shadows a published one (P4).
    groups = {}
    for e in events:
        r = e["record"]
        k = (r["type"], r["id"], r["revision"], e["blob"])
        g = groups.setdefault(k, [])
        if g:
            if g[0]["author"] != e["author"]:
                raise EnvelopeError("one record identity and blob with two authors (inconsistent provenance)")
            if g[0]["record"] != r:
                raise EnvelopeError("one record identity and blob with two different records")
        g.append(e)
    keep = {}
    for k, g in groups.items():
        pub = [e for e in g if e["published"]]
        keep[k] = (pub or g)[0]
    kept = []
    alias = {}                                   # event_id -> event_id of the kept event (R3)
    for e in events:
        r = e["record"]
        k = (r["type"], r["id"], r["revision"], e["blob"])
        alias[e["event_id"]] = keep[k]["event_id"]
        if keep[k] is e:
            kept.append(e)
        else:
            reports.append(f"duplicate delivery of {r['type']}/{r['id']}.r{r['revision']} (seq {e['seq']}) dropped")

    # Availability changes: seq unique across events and changes, naming a published event,
    # strictly after it.
    used = {e["seq"] for e in events}
    changes = []
    for c in sorted(env["availability"], key=lambda c: c["seq"]):     # R1
        if c["seq"] in used:
            raise EnvelopeError(f"availability change seq {c['seq']} repeats a seq")      # R2
        used.add(c["seq"])
        named = by_id.get(c["event_id"])
        if named is None or not named["published"]:
            raise EnvelopeError(f"availability change at seq {c['seq']} names no published event")
        if c["seq"] <= named["seq"]:
            raise EnvelopeError(f"availability change at seq {c['seq']} does not come after its event")
        changes.append((c["seq"], alias[c["event_id"]], c["present"]))
    return kept, roles, core, reports, changes


def validate_envelope(env):
    """(events sorted by seq with duplicates dropped, roles tables, core, reports). The
    availability changes are validated too; `validate_availability` returns them."""
    return _validate(env)[:4]


def validate_availability(env):
    """The validated availability changes [(seq, event_id of the kept event, present)] in seq order."""
    return _validate(env)[4]


# ====================================================================== the oracle

def _memo(f):
    """Per-instance memoisation (no global cache outlives an oracle() call)."""
    def g(self, *args):
        cache = self.__dict__.setdefault("_cache", {})
        k = (f.__name__,) + args
        if k not in cache:
            cache[k] = f(self, *args)
        return cache[k]
    g.__name__ = f.__name__
    return g


class Oracle:
    def __init__(self, events, roles, core, availability=()):
        """availability: validated changes [(seq, event_id, present)] (validate_availability)."""
        self.E = events
        self.N = len(events)
        self.roles = roles
        self.core = core
        index = {e["event_id"]: j for j, e in enumerate(events)}
        self.changes = sorted((s, index[eid], p) for s, eid, p in availability)
        self.avail = {}                                   # event index -> [(seq, present)] in seq order
        for s, j, p in self.changes:
            self.avail.setdefault(j, []).append((s, p))

    # ---------------------------------------------------------------- helpers on events
    def rec(self, j):
        return self.E[j]["record"]

    def ident(self, j):
        r = self.rec(j)
        return (r["type"], r["id"])

    def rev(self, j):
        return self.rec(j)["revision"]

    def ref(self, j):
        r = self.rec(j)
        return f"{r['type']}/{r['id']}.r{r['revision']}"

    def seq(self, j):
        return self.E[j]["seq"]

    def table_at(self, s):
        t = self.roles[0]
        for x in self.roles:
            if x["from_seq"] <= s:
                t = x
        return t

    def present_at(self, j, s):
        """Availability of event j's bytes at seq s (None: now, the last change)."""
        p = self.E[j]["present"]
        for cs, cp in self.avail.get(j, ()):
            if s is None or cs <= s:
                p = cp
        return p

    def ever_lost(self, j, s):
        """Were event j's bytes made unavailable by any change with seq <= s (None: any)?"""
        return any(not cp and (s is None or cs <= s) for cs, cp in self.avail.get(j, ()))

    def events_before(self, s):
        return sum(1 for e in self.E if e["seq"] < s)

    @_memo
    def view(self, k, now_seq, pos=None):
        """pos: the point key before which episodes are on record in this view (None: all)."""
        return View(self, k, now_seq, now_seq, pos)

    def hist(self, j):
        """The historical view used to judge event j: strictly earlier events, now = seq of j
        (roles table and availability as of that seq), with every episode opened at a point before
        the event's own point on record, including the point just before it when a roles table
        takes effect at its seq (v4.1)."""
        return self.view(j, self.seq(j), (self.seq(j), 1))

    def final(self):
        return self.view(self.N, None)

    # ---------------------------------------------------------------- section 2: revision acceptance
    @_memo
    def accepted(self, j):
        """(bool, reason) for event j as a revision of its identity."""
        e = self.E[j]
        if not e["published"]:
            return False, "unpublished (P4)"
        V = self.hist(j)
        I = self.ident(j)
        acc = V.accepted_events(I)
        n = self.rev(j)
        same = [i for i in acc if self.rev(i) == n]
        if same:
            return False, f"conflicting version of {self.ref(j)}" if self.E[same[0]]["blob"] != e["blob"] \
                else f"repeat of {self.ref(j)}"
        if not acc:
            if n != 1:
                return False, f"first published revision of {key(I)} is r{n}, not r1"
            return True, "first revision"
        if e["author"] != V.owner(I):
            return False, f"author is not the owner of {key(I)} (no ownership transfer)"
        if V.withdrawn(I):
            return False, f"{key(I)} is withdrawn"
        cur = V.cur_rev(I)
        if n != cur + 1:
            return False, f"r{n} does not follow the current revision r{cur}"
        if V.unrepaired_conflicts(I, cur):
            return False, f"r{cur} is conflicted and not repaired"
        return True, "next revision by the owner"

    # ---------------------------------------------------------------- section 6: withdrawal acceptance
    @_memo
    def withdrawal(self, j):
        ok, why = self.accepted(j)
        if not ok:
            return False, why
        target = ident_of_ref(self.rec(j)["subject"])
        V = self.hist(j)
        if target is None or V.owner(target) is None:
            return False, "the withdrawn record does not exist"
        if self.E[j]["author"] != V.owner(target):
            return False, f"author is not the owner of {key(target)}"
        return True, "withdrawal by the owner"

    # ---------------------------------------------------------------- sections 5, 7, 9: decisions
    @_memo
    def decision(self, j):
        ok, why = self.accepted(j)
        if not ok:
            return False, why
        V = self.hist(j)
        T = self.table_at(self.seq(j))
        r = self.rec(j)
        a = self.E[j]["author"]
        t = r["type"]
        if t == "admin":
            if a not in T["maintainers"]:
                return False, "author is not a maintainer"
            return V.judge_admin(r)
        if t == "snapshot":
            if a not in T["maintainers"]:
                return False, "author is not a maintainer"
            return V.judge_snapshot(r)
        if t == "resolution":
            if a not in T["qualified"]:
                return False, "author is not qualified"
            if not V.present(j):
                return False, "the resolution is not present (section 5: published and present)"
            return V.judge_resolution(r)
        raise AssertionError(t)

    # ---------------------------------------------------------------- the latch rule (v4)
    @_memo
    def points(self):
        """Every timeline point, in order, as a key (seq, 1); a roles table whose from_seq equals
        an event's seq adds the point (seq, 0) just BEFORE that event (v4.1)."""
        ev = {e["seq"] for e in self.E}
        seqs = ev | {s for s, _, _ in self.changes} | {t["from_seq"] for t in self.roles}
        pre = {t["from_seq"] for t in self.roles} & ev
        return tuple(sorted({(s, 1) for s in seqs} | {(s, 0) for s in pre}))

    def point_view(self, p):
        """The state at point p = (seq, half): everything at or before it (for (seq, 0): the events
        strictly before seq), with the table and availability at seq; the episodes of the points
        before p are on record."""
        s, half = p
        k = sum(1 for e in self.E if e["seq"] < s or (half == 1 and e["seq"] == s))
        return self.view(k, s, p)

    @_memo
    def opened(self, p):
        """The triples (S, n, c) whose new conflict episode opens at point p (L2, L3)."""
        return self.point_view(p).would_open()

    @_memo
    def cleared_by(self, r):
        """The episodes accepted disagreement ruling r clears: those of its (S, n, c) open on its
        prefix (R9, R11)."""
        rec = self.rec(r)
        if rec["type"] != "resolution" or "disagreement" not in rec or not self.decision(r)[0]:
            return frozenset()
        H = self.hist(r)
        S, n, c = self.ruling_triple(r)
        return frozenset(E for E in H.episodes(S, n, c) if H.episode_open(E))

    def ruling_triple(self, r):
        d = self.rec(r)["disagreement"]
        p = parse_ref(d["subject"]["ref"])
        return (p[0], p[1]), p[2], d["claim"]

    @_memo
    def covers(self, r):
        """The verdict identities ruling r covers: the witnesses of the episodes it cleared and
        V(S, n, c) at its seq (L3, R11)."""
        E_ = self.cleared_by(r)
        if not E_:
            return frozenset()
        H = self.hist(r)
        S, n, c = self.ruling_triple(r)
        out = set()
        for E in E_:
            out |= self.witness(E, (self.seq(r), 1))
        if H.cur_rev(S) == n:
            out |= H.verdict_set(S, c)
        return frozenset(out)

    @_memo
    def witness(self, E, s):
        """The verdicts episode E = (S, n, c, q) gained by L1 at the points q <= p < s (R10)."""
        S, n, c, q = E
        out = set()
        for p in self.points():
            if p < q or p >= s:
                continue
            W = self.point_view(p)
            if W.cur_rev(S) != n:
                continue
            vs = W.verdict_set(S, c)
            if len({v[3] for v in vs}) >= 2 and W.episode_open(E):
                out |= vs
        return frozenset(out)

    # ---------------------------------------------------------------- output
    def output(self):
        for p in self.points():                        # evaluation order only (shallow recursion)
            self.opened(p)
        F = self.final()
        reports = []
        decisions = []
        for j in range(self.N):
            r = self.rec(j)
            if r["type"] in DECISION_TYPES and self.E[j]["published"]:
                ok, why = self.decision(j)
                action = r.get("decision") if r["type"] == "resolution" else r.get("action")
                decisions.append({"seq": self.seq(j), "type": r["type"], "id": r["id"], "action": action,
                                  "accepted": ok, "reason": why})
                if not ok:
                    reports.append(f"seq {self.seq(j)}: {self.ref(j)} refused: {why}")
            ok, why = self.accepted(j)
            if not ok and (r["type"] not in DECISION_TYPES or not self.E[j]["published"]):
                reports.append(f"seq {self.seq(j)}: {self.ref(j)} ignored: {why}")
            if r["type"] == "withdrawal" and ok:
                wok, wwhy = self.withdrawal(j)
                if not wok:
                    reports.append(f"seq {self.seq(j)}: withdrawal {self.ref(j)} refused: {wwhy}")
        reports.extend(F.supersedes_reports())
        for m, i in F.conflict_pairs():
            reports.append(f"seq {self.seq(m)}: {self.ref(i)} is conflicted")
        states = {}
        for I in F.identities():
            if I[0] in SUBJECT_TYPES:
                states[key(I)] = F.state(I)
        holds = sorted(key(I) for I in F.held_identities())
        return {"states": states, "decisions": decisions, "holds": holds, "reports": reports}


class View:
    """The state of the first k events, built from scratch on query.

    now_seq: the seq whose roles table is current (None: the last table). avail_seq: the seq at
    which byte availability is read (None: the last change); since v4 it always equals now_seq
    (the v3 view "just before" an availability change is retired with R4)."""

    def __init__(self, O, k, now_seq, avail_seq, pos=None):
        self.O, self.k = O, k
        self.now_seq, self.avail_seq, self.pos = now_seq, avail_seq, pos
        self.table = O.roles[-1] if now_seq is None else O.table_at(now_seq)
        self._memo = {}

    def present(self, j):
        """Are event j's bytes available as of this view (P3: availability at the prefix)?"""
        return self.O.present_at(j, self.avail_seq)

    def changes_in(self):
        """Indices of the availability changes that this view has seen."""
        return [ci for ci, (s, _, _) in enumerate(self.O.changes) if self.avail_seq is None or s <= self.avail_seq]

    def memo(self, name, *args):
        return self._memo.get((name,) + args)

    def _set(self, name, args, v):
        self._memo[(name,) + args] = v
        return v

    def idx(self):
        return range(self.k)

    # ---------------------------------------------------------------- identities and revisions
    def accepted_events(self, I):
        return [j for j in self.idx() if self.O.ident(j) == I and self.O.accepted(j)[0]]

    def identities(self):
        out = []
        for j in self.idx():
            I = self.O.ident(j)
            if I not in out and self.accepted_events(I):
                out.append(I)
        return out

    def owner(self, I):
        acc = self.accepted_events(I)
        return self.O.E[acc[0]]["author"] if acc else None

    def cur_index(self, I):
        acc = self.accepted_events(I)
        return max(acc, key=self.O.rev) if acc else None

    def cur_rev(self, I):
        j = self.cur_index(I)
        return self.O.rev(j) if j is not None else None

    def ref_index(self, ref):
        """The accepted event for a reference, or None."""
        p = parse_ref(ref)
        if p is None:
            return None
        for j in self.accepted_events((p[0], p[1])):
            if self.O.rev(j) == p[2]:
                return j
        return None

    # ---------------------------------------------------------------- section 8: conflicts
    def conflict_pairs(self):
        """(conflicting event m, accepted event i) for every published version m that differs in bytes."""
        c = self.memo("cp")
        if c is not None:
            return c
        out = []
        for m in self.idx():
            if not self.O.E[m]["published"] or self.O.accepted(m)[0]:
                continue
            i = self.ref_index(self.O.ref(m))
            if i is not None and self.O.E[i]["blob"] != self.O.E[m]["blob"]:
                out.append((m, i))
        return self._set("cp", (), out)

    def conflicted(self, j):
        return any(i == j for _, i in self.conflict_pairs())

    def conflict_time(self, m, i):
        return max(self.O.seq(m), self.O.seq(i))

    def pair_repaired(self, m, i):
        ref = self.O.ref(i)
        t = self.conflict_time(m, i)
        for a in self.idx():
            r = self.O.rec(a)
            if r["type"] == "admin" and r.get("action") == "repair-conflict" and r.get("subject") == ref \
                    and self.O.seq(a) > t and self.O.decision(a)[0] and self.effective(a):
                return True
        return False

    def unrepaired_conflicts(self, I, rev):
        return [(m, i) for m, i in self.conflict_pairs()
                if self.O.ident(i) == I and self.O.rev(i) == rev and not self.pair_repaired(m, i)]

    def dispute_subjects(self, D):
        return {ident_of_ref(self.O.rec(j)["subject"]["ref"]) for j in self.accepted_events(D)}

    def named_subjects(self, rec):
        """Subject identities a record version names, for a hold (section 8; A9)."""
        t = rec["type"]
        out = set()

        def via_ref(ref):
            I = ident_of_ref(ref)
            if I is None:
                return
            if I[0] in SUBJECT_TYPES:
                out.add(I)
            elif I[0] == "dispute":
                out.update(self.dispute_subjects(I))
                j = self.ref_index(ref)
                if j is not None:
                    out.add(ident_of_ref(self.O.rec(j)["subject"]["ref"]))
            elif I[0] == "check":
                j = self.ref_index(ref)
                if j is not None:
                    out.add(ident_of_ref(self.O.rec(j)["subject"]["ref"]))
        if t in SUBJECT_TYPES:
            out.add((t, rec["id"]))
        elif t in ("check", "dispute"):
            via_ref(rec["subject"]["ref"])
        elif t == "resolution":
            if "dispute" in rec:
                via_ref(rec["dispute"])
            else:
                via_ref(rec["disagreement"]["subject"]["ref"])
        elif t in ("admin", "withdrawal"):
            if "subject" in rec:
                via_ref(rec["subject"])
        elif t == "snapshot":
            via_ref(rec["entry"])
            if "replaces" in rec:
                via_ref(rec["replaces"])
        return {x for x in out if x is not None}

    def standing_holds(self):
        """[(m, i, subjects)] for every conflict whose hold is not lifted."""
        h = self.memo("holds")
        if h is not None:
            return h
        out = []
        for m, i in self.conflict_pairs():
            if not self.pair_repaired(m, i):
                subs = self.named_subjects(self.O.rec(i)) | self.named_subjects(self.O.rec(m))
                out.append((m, i, subs))
        return self._set("holds", (), out)

    def held(self, I):
        return any(I in subs for _, _, subs in self.standing_holds())

    def held_identities(self):
        out = set()
        for _, _, subs in self.standing_holds():
            out |= subs
        return out

    # ---------------------------------------------------------------- redaction, withdrawal, effect
    def admin_accepted(self, action):
        return [a for a in self.idx() if self.O.rec(a)["type"] == "admin" and self.O.rec(a).get("action") == action
                and self.O.decision(a)[0]]

    def redacted(self, ref):
        return any(self.O.rec(a).get("subject") == ref for a in self.admin_accepted("redact"))

    def withdrawn(self, I):
        for w in self.idx():
            if self.O.rec(w)["type"] == "withdrawal" and self.O.withdrawal(w)[0] \
                    and ident_of_ref(self.O.rec(w)["subject"]) == I:
                return True
        return any(ident_of_ref(self.O.rec(a).get("subject")) == I for a in self.admin_accepted("withdraw"))

    def effective(self, j):
        """Does accepted event j keep its positive effect in this view?"""
        e = self.O.E[j]
        if not e["published"] or not self.present(j):
            return False
        return not (self.conflicted(j) or self.redacted(self.O.ref(j)) or self.withdrawn(self.O.ident(j)))

    # ---------------------------------------------------------------- section 7: blocks
    def blocked(self, acct):
        blocks = [a for a in self.admin_accepted("block-reviewer") if self.O.rec(a)["account"] == acct]
        if blocks:
            last = max(self.O.seq(a) for a in blocks)
            lifted = any(self.O.rec(u)["account"] == acct and self.O.seq(u) > last and self.effective(u)
                         for u in self.admin_accepted("unblock-reviewer"))
            if not lifted:
                return True
        for m, i, _ in self.standing_holds():
            for v in (m, i):
                r = self.O.rec(v)
                if r["type"] == "admin" and r.get("action") in ("block-reviewer", "unblock-reviewer") \
                        and r.get("account") == acct:
                    return True
        return False

    # ---------------------------------------------------------------- section 3: lifecycle
    def superseded_by_declaration(self, I):
        own = self.owner(I)
        for J in self.identities():
            if J == I or J[0] != I[0]:
                continue
            for j in self.accepted_events(J):
                if ident_of_ref(self.O.rec(j).get("supersedes")) == I and own is not None and self.owner(J) == own:
                    return True
        return False

    def supersedes_reports(self):
        out = []
        for J in self.identities():
            for j in self.accepted_events(J):
                I = ident_of_ref(self.O.rec(j).get("supersedes"))
                if I is not None and I != J and self.owner(I) != self.owner(J):
                    out.append(f"{self.O.ref(j)}: supersedes {key(I)} ignored (not the same owner)")
        return out

    def lifecycle(self, I, ignore_replaced=False):
        j = self.cur_index(I)
        if self.redacted(self.O.ref(j)):
            return "redacted"
        if self.O.E[j]["published"] and not self.present(j):
            return "missing"
        if self.conflicted(j):
            return "conflict"
        if self.withdrawn(I):
            return "withdrawn"
        if self.superseded_by_declaration(I):
            return "superseded"
        if not ignore_replaced and I in self.snapshot()[1]:
            return "superseded"
        return "active"

    # ---------------------------------------------------------------- section 4: checks
    def claim_ids(self, S):
        return [c["id"] for c in self.O.rec(self.cur_index(S))["claims"]]

    def eligible(self, T, checker, subj_owner, subj_rec):
        owners = T["owners"]
        # Never a maintainer-operated account, on ANY subject (qpcp-check/0-calibration).
        if checker in T["maintainer_operated"]:
            return False
        if checker == subj_owner:
            return False
        if checker not in owners or subj_owner not in owners or owners[checker] == owners[subj_owner]:
            return False
        coauthors = subj_rec.get("coauthors", [])
        if not isinstance(coauthors, list) or not all(_is_decimal(x) for x in coauthors):
            return False                                                       # R6
        for x in coauthors:
            # Not a co-author; every co-author's owner KNOWN and different from the checker's.
            if x == checker or x not in owners or owners[x] == owners[checker]:
                return False
        acting = T["acting_for"].get(checker, [])
        if subj_owner in acting or any(x in acting for x in coauthors):
            return False
        return True

    def check_usable(self, J):
        return self.check_counts(J) == "all"

    def check_counts(self, J):
        """'all' if the check is usable now (section 4, conditions 1-6); 'negative' if it meets
        conditions 2-6 but not condition 1's effect part, so only its unsupported and unknown
        verdicts count (negative verdicts persist); None otherwise."""
        c = self.memo("counts", J)
        if c is not None:
            return c or None
        v = self._check_counts(J)
        self._set("counts", (J,), v or "")
        return v

    def _check_counts(self, J):
        j = self.cur_index(J)
        if j is None:
            return None
        v = self._conditions_2_to_6(j)
        if not v:
            return None
        return "all" if self.effective(j) else "negative"

    def _conditions_2_to_6(self, j):
        r = self.O.rec(j)
        S = ident_of_ref(r["subject"]["ref"])
        if S is None or S[0] not in SUBJECT_TYPES or self.cur_index(S) is None:
            return False
        s = self.cur_index(S)
        if r["subject"]["ref"] != self.O.ref(s) or r["subject"]["blob"] != self.O.E[s]["blob"]:
            return False
        checker, subj_owner, srec = self.O.E[j]["author"], self.owner(S), self.O.rec(s)
        for T in (self.O.table_at(self.O.seq(j)), self.table):
            if not self.eligible(T, checker, subj_owner, srec):
                return False
        if self.blocked(checker):
            return False
        if r["policy"] not in self.table["policies"]:
            return False
        have = {(x["ref"], x["sha256"]) for x in r["sources"]}
        if any((x["ref"], x["sha256"]) not in have for x in srec["sources"]):
            return False
        if set(r["map_entries"]) != set(srec.get("map_entries", [])):
            return False
        return True

    def counting_checks(self, S):
        """[(check event, 'all' | 'negative')] for the checks of S whose verdicts count."""
        out = []
        for J in self.identities():
            if J[0] == "check":
                how = self.check_counts(J)
                j = self.cur_index(J)
                if how and ident_of_ref(self.O.rec(j)["subject"]["ref"]) == S:
                    out.append((j, how))
        return out

    def counted_verdicts(self, S, c):
        """(the verdicts counted for claim c of S, True if they are older-policy only). A verdict
        is identified by (check id, check revision, blob, outcome) (v4)."""
        m = self.memo("cv", S, c)
        if m is not None:
            return m
        if c not in self.claim_ids(S):
            return self._set("cv", (S, c), ([], False))
        cur, old, negative = [], [], []
        for j, how in self.counting_checks(S):
            r = self.O.rec(j)
            if not any(x["claim"] == c and x["state"] in ("done", "unknown") for x in r["coverage"]):
                continue
            for v in r["verdicts"]:
                if v["claim"] != c:
                    continue
                vid = (r["id"], r["revision"], self.O.E[j]["blob"], v["outcome"])
                if how == "negative":
                    if v["outcome"] != "confirmed":
                        negative.append(vid)                                   # A12
                else:
                    (cur if r["policy"] == self.table["policy"] else old).append(vid)
        if cur:
            return self._set("cv", (S, c), (cur + negative, False))
        return self._set("cv", (S, c), (old + negative, bool(old)))

    def counted(self, S, c):
        """(outcomes counted for claim c of S, True if they are older-policy only)."""
        vs, older = self.counted_verdicts(S, c)
        return [v[3] for v in vs], older

    def verdict_set(self, S, c):
        """V(S, n, c) at this view, n the current revision."""
        return frozenset(self.counted_verdicts(S, c)[0])

    # ---------------------------------------------------------------- section 5: disputes and latches
    def recorded_points(self):
        """The points before this view's own position (all points for the final view): their
        episodes are on record here."""
        return [q for q in self.O.points() if self.pos is None or q < self.pos]

    def episodes(self, S, n, c):
        """The episodes of (S, n, c) on record in this view, oldest first."""
        return [(S, n, c, q) for q in self.recorded_points() if (S, n, c) in self.O.opened(q)]

    def episode_open(self, E):
        """An episode is open unless a ruling that cleared it clears in this view (R5)."""
        return not any(E in self.O.cleared_by(r) and self.clears(r) for r in self.resolutions())

    def would_open(self):
        """The latch rule applied to this view's state: the triples (S, n, c) for which a new
        episode opens (L1 opens nothing; L2; L3)."""
        m = self.memo("wo")
        if m is not None:
            return m
        out = set()
        for S in self.identities():
            if S[0] not in SUBJECT_TYPES:
                continue
            n = self.cur_rev(S)
            for c in self.claim_ids(S):
                vs = self.verdict_set(S, c)
                if len({v[3] for v in vs}) < 2:
                    continue                                     # no conflict now
                eps = self.episodes(S, n, c)
                if any(self.episode_open(E) for E in eps):
                    continue                                     # L1
                if not eps:
                    out.add((S, n, c))                           # L2: no episode exists
                    continue
                rulings = [r for r in self.resolutions() if self.clears(r)
                           and any(E in self.O.cleared_by(r) for E in eps)]
                latest = max(rulings, key=self.O.seq)
                outcome = "confirmed" if self.O.rec(latest)["decision"] == "claim-supported" else "unsupported"
                covered = set()
                for r in rulings:
                    covered |= self.O.covers(r)
                if any(v not in covered and v[3] != outcome for v in vs):
                    out.add((S, n, c))                           # L3
        return self._set("wo", (), frozenset(out))

    def latch_open(self, S, n, c):
        """Is some episode of (S, n, c) open here? Includes the rule applied to this view's own
        state: for a point view, the episode opened at that point; for a judged prefix or the
        final view this adds nothing, since their state is that of a point already on record."""
        return any(self.episode_open(E) for E in self.episodes(S, n, c)) or (S, n, c) in self.would_open()

    def clears(self, r):
        """Can accepted resolution r clear a dispute or an episode in this view? It needs its
        positive effect now, and bytes never lost since publication (R5)."""
        return self.effective(r) and not self.O.ever_lost(r, self.avail_seq)

    def resolutions(self, accepted_only=True):
        return [r for r in self.idx() if self.O.rec(r)["type"] == "resolution"
                and (not accepted_only or self.O.decision(r)[0])]

    def open_latches(self, S):
        n = self.cur_rev(S)
        return [c for c in self.claim_ids(S) if self.latch_open(S, n, c)]

    def dispute_state(self, D):
        """'open', 'resolved' or 'admin', folding the effective closures and reopenings in seq order."""
        c = self.memo("ds", D)
        if c is not None:
            return c
        state = "open"
        for j in self.idx():
            r = self.O.rec(j)
            if r["type"] == "resolution" and ident_of_ref(r.get("dispute")) == D:
                kind = "resolved"
            elif r["type"] == "admin" and r.get("action") == "close-dispute" and ident_of_ref(r.get("subject")) == D:
                kind = "admin"
            elif r["type"] == "admin" and r.get("action") == "reopen-dispute" and ident_of_ref(r.get("subject")) == D:
                kind = "open"
            else:
                continue
            if self.O.decision(j)[0] and (self.clears(j) if r["type"] == "resolution" else self.effective(j)):
                state = kind
        return self._set("ds", (D,), state)

    def disputes_on(self, S):
        return [D for D in self.identities() if D[0] == "dispute" and S in self.dispute_subjects(D)]

    def disputed(self, S):
        return any(self.dispute_state(D) == "open" for D in self.disputes_on(S)) or bool(self.open_latches(S))

    def closed_admin(self, S):
        return any(self.dispute_state(D) == "admin" for D in self.disputes_on(S))

    def restricted(self, S, n, c):
        """An upheld objection or a claim-unsupported ruling at S.rn for c (kept whatever happens, P2)."""
        ref = f"{S[0]}/{S[1]}.r{n}"
        for r in self.resolutions():
            rec = self.O.rec(r)
            if rec["decision"] == "objection-upheld":
                d = self.ref_index(rec["dispute"])
                if d is not None:
                    drec = self.O.rec(d)
                    if drec["subject"]["ref"] == ref and c in drec["claims"]:
                        return True
            elif rec["decision"] == "claim-unsupported":
                if rec["disagreement"]["subject"]["ref"] == ref and rec["disagreement"]["claim"] == c:
                    return True
        return False

    def ruled_supported(self, S, n, c):
        ref = f"{S[0]}/{S[1]}.r{n}"
        for r in self.resolutions():
            rec = self.O.rec(r)
            if rec["decision"] == "claim-supported" and rec["disagreement"]["subject"]["ref"] == ref \
                    and rec["disagreement"]["claim"] == c and self.clears(r):
                return True
        return False

    # ---------------------------------------------------------------- coverage and outcome
    def assessment(self, S):
        """(coverage, open_claims, outcome, policy-reassessment claims)."""
        c = self.memo("assess", S)
        if c is not None:
            return c
        s = self.cur_index(S)
        claims = self.claim_ids(S)
        void = self.redacted(self.O.ref(s)) or self.conflicted(s) or \
            not self.present(s)
        n = self.O.rev(s)
        outs, open_claims, policy = [], [], []
        for c_ in claims:
            counted, older = self.counted(S, c_)
            if older:
                policy.append(c_)
            if void:
                open_claims.append(c_)
            elif self.restricted(S, n, c_):
                outs.append("unsupported")
            elif self.ruled_supported(S, n, c_):
                outs.append("confirmed")
            elif counted:
                outs.extend(counted)
            else:
                open_claims.append(c_)
        if len(open_claims) == len(claims):
            coverage = "none"
        elif open_claims:
            coverage = "partial"
        else:
            coverage = "complete"
        if coverage != "complete":
            outcome = "none"
        elif "unsupported" in outs:
            outcome = "unsupported"
        elif "unknown" in outs:
            outcome = "unknown"
        else:
            outcome = "confirmed"
        return self._set("assess", (S,), (coverage, open_claims, outcome, policy))

    def reassessment(self, S):
        reasons = [f"policy: claim {c} is covered only under an older policy" for c in self.assessment(S)[3]]
        if S[0] == "idea-note":
            for m in self.O.rec(self.cur_index(S))["map_entries"]:
                M = ident_of_ref(m)
                if self.cur_index(M) is None:
                    reasons.append(f"map input {m}: no such map entry")
                elif self.O.ref(self.cur_index(M)) != m:
                    reasons.append(f"map input {m}: not the entry's current revision")
                elif self.lifecycle(M) != "active":
                    reasons.append(f"map input {m}: entry is {self.lifecycle(M)}")
                elif not self.in_snapshot(M):
                    reasons.append(f"map input {m}: entry is not in the snapshot")
        return reasons

    # ---------------------------------------------------------------- section 9: snapshot
    def snapshot(self):
        """(members {identity: (ref, admitting event)}, replaced identities, removed identities),
        folding accepted decisions in seq order; a member whose admitting record lost its
        positive effect is not a member."""
        c = self.memo("snap")
        if c is not None:
            return c
        members, replaced, removed = {}, set(), set()
        for j in self.idx():
            r = self.O.rec(j)
            if r["type"] != "snapshot" or not self.O.decision(j)[0]:
                continue
            E = ident_of_ref(r["entry"])
            a = r["action"]
            if a == "add":
                members[E] = (r["entry"], j)
            elif a == "replace":
                R = ident_of_ref(r["replaces"])
                members.pop(R, None)
                replaced.add(R)
                members[E] = (r["entry"], j)
            elif a == "remove":
                members.pop(E, None)
                removed.add(E)
            elif a == "restore":
                members[E] = (r["entry"], j)
                replaced.discard(E)
                removed.discard(E)
        members = {I: v for I, v in members.items() if self.effective(v[1])}
        return self._set("snap", (), (members, replaced, removed))

    def ready(self, ref, ignore_replaced=False):
        p = parse_ref(ref)
        if p is None or p[0] != "map-entry":
            return False
        I = (p[0], p[1])
        if self.cur_index(I) is None or self.cur_rev(I) != p[2]:
            return False
        if self.lifecycle(I, ignore_replaced) != "active" or self.held(I):
            return False
        cov, _, out, _ = self.assessment(I)
        if cov != "complete" or out != "confirmed":
            return False
        if self.disputed(I) or self.closed_admin(I) or self.reassessment(I):
            return False
        return True

    def in_snapshot(self, I):
        members = self.snapshot()[0]
        return I in members and self.ready(members[I][0]) and not self.held(I)

    # ---------------------------------------------------------------- judgements (this view = strictly earlier)
    def judge_admin(self, r):
        a = r["action"]
        if a in ("block-reviewer",):
            return True, "block"
        if a == "unblock-reviewer":
            if not self.blocked(r["account"]):
                return False, "the account is not blocked"                       # A8
            return True, "unblock"
        ref = r["subject"]
        j = self.ref_index(ref)
        if j is None:
            return False, f"{ref} does not exist"
        if a in ("redact", "withdraw"):
            return True, a
        if a == "close-dispute":
            if self.dispute_state(self.O.ident(j)) != "open":
                return False, "the dispute is not open"
            return True, "administrative closure"
        if a == "reopen-dispute":
            if self.dispute_state(self.O.ident(j)) == "open":
                return False, "the dispute is not closed"
            return True, "reopened"
        if a == "repair-conflict":
            if not self.unrepaired_conflicts(self.O.ident(j), self.O.rev(j)):
                return False, f"{ref} has no unrepaired conflict"
            return True, "repair"
        return False, "unknown action"

    def judge_snapshot(self, r):
        members, replaced, removed = self.snapshot()
        E = ident_of_ref(r["entry"])
        a = r["action"]
        if a == "add":
            if E in members:
                return False, "already a member"
            if E in replaced:
                return False, "replaced"
            if not self.ready(r["entry"]):
                return False, "not ready"
            return True, "added"
        if a == "replace":
            R = ident_of_ref(r["replaces"])
            if R not in members or members[R][0] != r["replaces"]:
                return False, "replaces does not name a current member"
            if E in members:
                return False, "entry is already a member"
            if not self.ready(r["entry"]):
                return False, "entry not ready"
            return True, "replaced"
        if a == "remove":
            if E not in members or members[E][0] != r["entry"]:
                return False, "not a member"
            return True, "removed"
        if a == "restore":
            if E not in replaced and E not in removed:
                return False, "never replaced or removed"
            if E in members:
                return False, "already a member"
            if not self.ready(r["entry"], ignore_replaced=True):                 # A2
                return False, "not ready"
            return True, "restored"
        return False, "unknown action"

    def judge_resolution(self, r):
        if "dispute" in r:
            j = self.ref_index(r["dispute"])
            if j is None:
                return False, "no such dispute"
            D = self.O.ident(j)
            if self.cur_index(D) != j:
                return False, "names a superseded revision of the dispute"         # A7
            if self.dispute_state(D) != "open":
                return False, "the dispute is not open"
            return True, r["decision"]
        d = r["disagreement"]
        s = self.ref_index(d["subject"]["ref"])
        if s is None or self.O.E[s]["blob"] != d["subject"]["blob"]:
            return False, "the disagreement's subject does not match"
        S, n = self.O.ident(s), self.O.rev(s)
        eps = self.episodes(S, n, d["claim"])                                       # R9
        if not eps:
            return False, "no conflict episode is on record for the claim"
        if not any(self.episode_open(E) for E in eps):
            return False, "no conflict episode is open for the claim (all are cleared)"
        return True, r["decision"]

    # ---------------------------------------------------------------- section 10 and 11
    def core_accepted(self):
        core = self.O.core
        if core is None or not core["entries"]:
            return False
        for e in core["entries"]:
            I = ("map-entry", e.split("/", 1)[1])
            if self.cur_index(I) is None or not self.in_snapshot(I):
                return False
        return True

    def state(self, I):
        j = self.cur_index(I)
        lc = self.lifecycle(I)
        cov, open_claims, outcome, _ = self.assessment(I)
        reasons = self.reassessment(I)
        disputed, closed = self.disputed(I), self.closed_admin(I)
        hold = self.held(I)
        members = self.snapshot()[0]
        member = I in members
        insnap = I[0] == "map-entry" and self.in_snapshot(I)
        blocking = []
        if I[0] != "idea-note":
            blocking.append("not an idea note")
        if lc != "active":
            blocking.append(f"lifecycle is {lc}")
        if hold:
            blocking.append("held")
        if cov != "complete":
            blocking.append(f"coverage is {cov}")
        if outcome != "confirmed":
            blocking.append(f"outcome is {outcome}")
        if disputed:
            blocking.append("disputed")
        if closed:
            blocking.append("closed administratively")
        if reasons:
            blocking.append("needs reassessment")
        if not self.core_accepted():
            blocking.append("core not accepted")
        return {"type": I[0], "id": I[1], "revision": self.O.rev(j), "ref": self.O.ref(j), "lifecycle": lc,
                "publication": "tombstone" if lc == "redacted" else "published",
                "coverage": cov, "open_claims": open_claims, "outcome": outcome,
                "disputed": disputed, "closed_administratively": closed,
                "needs_reassessment": bool(reasons), "reassessment_reasons": reasons,
                "hold": hold, "in_snapshot": insnap, "snapshot_member": member,
                "builder_eligible": not blocking, "blocking_reasons": blocking}


def oracle(envelope):
    events, roles, core, reports, changes = _validate(envelope)
    old = sys.getrecursionlimit()
    sys.setrecursionlimit(max(old, 20000))
    try:
        out = Oracle(events, roles, core, changes).output()
    finally:
        sys.setrecursionlimit(old)
    out["reports"] = reports + out["reports"]
    return out
