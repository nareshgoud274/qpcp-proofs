#!/usr/bin/env python3
"""The state reducer for research records: contract `qpcp-research-state/4` (lanes addendum R1; #176).

    research_state.reduce(envelope) -> {"states", "decisions", "holds", "reports"}

Pure: no I/O, clock, randomness or environment; the same envelope always gives the same
output, whatever the order of its event list. Nothing in a record file sets a status, and
nothing here trusts a file's claims about who wrote it.

THE CONTRACT (the reducer must not guess; these are its decisions)

Principles
  P1  Fail closed on authority: anything that GRANTS authority (a confirming check, a clearing
      resolution, a snapshot admission, an unblock, a repair, a closure, a reopening) needs
      every condition below.
  P2  Restrictive effects persist: withdrawal, redaction, missing bytes or a conflict remove a
      record's POSITIVE effects only. An open dispute, a block, an upheld objection's loss of
      authority and a snapshot replacement's supersession stay.
  P3  Decisions are judged once, on their own prefix (the state built from strictly earlier
      events, with the facts AS THEY WERE at that prefix, availability included), and kept.
      Later evidence can make an accepted result unusable NOW; it never makes a refused
      decision accepted, and never silently undoes an accepted one. In particular, bytes that
      are missing now never rewrite a decision taken while they were present: the decision
      stands, and only its positive effect NOW is lost (P2).
  P4  Unpublished is nothing: an event not observed merged with these exact bytes has no effect.

Envelope  {"version": 4, "events": [...], "availability": [...], "roles": [...],
           "core": null | {"entries", "provenance"}}
  event   {"seq": int (not bool, >= 0, unique), "event_id": str, "author": decimal account id,
           "blob": 40 hex, "published": bool, "present": bool, "record": a validated record};
           `present` is whether the bytes were available when the event was observed published.
  availability  ordered changes {"seq", "event_id", "present"}: from `seq` on, the bytes of the
           published event `event_id` are (un)available. seq shares the events' seq space (an int,
           not bool, >= 0, unique across events and changes) and must be greater than the named
           event's seq. An event's availability at seq s is its last change with seq <= s, else its
           own `present`. Every judgement at a prefix uses availability at that prefix; the output
           (now) uses the last change. Availability is a fact about bytes, never about authority.
  roles   tables {"from_seq", "provenance", "owners", "maintainers", "maintainer_owner",
           "maintainer_operated", "qualified", "acting_for", "policy", "policies"}; the table in
           effect at seq s is the last with from_seq <= s; the current table is the last.
           Every authority-bearing field is validated by type BEFORE replay, and membership is
           exact list or key membership, never a substring or a truthiness test:
             from_seq int (not bool); provenance, maintainer_owner and policy non-empty strings;
             owners an object from decimal account id to a non-empty owner string; maintainers,
             maintainer_operated and qualified lists of distinct decimal account ids; acting_for
             an object from decimal account id to a list of distinct decimal account ids;
             policies a list of distinct non-empty strings containing policy.
  EnvelopeError (no state at all) on: a malformed field; a bool, negative or repeated seq; an
  event_id repeated with different content; the same record identity and blob from two authors;
  present without published; an availability change that is malformed (any field other than
  exactly seq, event_id and present included), names no published event, or does not come
  after it; empty, unordered or incomplete roles, or any role field of
  the wrong type; a malformed core (entries a list of map-entry ids, provenance a non-empty
  string).
  Duplicates (same event_id, or same identity, blob and author) are dropped as idempotent; of
  such duplicates the PUBLISHED delivery is the one kept (an unpublished delivery never shadows a
  published one: P4), and an availability change naming a dropped duplicate applies to the kept
  event with the same bytes (availability is a fact about the bytes). A roles table with an
  unknown field is an EnvelopeError (no unknown authority field is ever ignored).

Revisions and owners
  The owner of (type, id) is the author of its first published revision, which must be r1.
  Revision n is accepted only from the owner, only as current + 1, never after a withdrawal.
  There is no ownership transfer. The same revision with another blob CONFLICTS: both versions
  are void from then on, and every subject either names is HELD until an accepted
  repair-conflict, which lifts the hold and makes neither version effective. A repair covers
  the versions on record when it was accepted: a later version with other bytes is a new
  conflict, held until a new repair.

Subjects (map-entry, idea-note): lifecycle redacted > missing > conflict > withdrawn >
  superseded > active. A redacted, missing or conflicted current revision shows no coverage.
  A `supersedes` is honoured whenever the two identities share an owner, whichever came first.

Checks count now only if: it is the check's current revision; it names the subject's current revision and blob; its
  author is eligible under the table at its seq AND the current table; not blocked now; its
  policy known; it binds every subject source (ref and sha256) and exactly the subject's
  map_entries. Eligible means all of:
    - not the owner, and both owners KNOWN and different;
    - not a co-author; every co-author's owner KNOWN (an unknown co-author owner makes the check
      uncountable: independence is never assumed) and different from the checker's owner;
    - neither the owner nor any co-author in acting_for[checker];
    - NOT a maintainer-operated account, on ANY subject, whoever owns it. Adopted policy
      qpcp-check/0-calibration (#161): an agent the maintainer operates is internal review and
      never counts as a check of any record. Only a new contract version can change this; no
      roles table or policy entry can.
  Its CONFIRMED verdicts also need the check's positive effect (present, not void, redacted or
  withdrawn); its unsupported and unknown verdicts are restrictive and persist (P2).
  Per claim, current-policy verdicts win; older ones count only with "needs reassessment". A
  ruling on the claim does not lift that: a claim whose counted verdicts are all under older
  policies needs reassessment whatever its ruling (v4.1; the more conservative reading, found
  where the reducer and the oracle had disagreed since version 3).

Disputes apply to the whole identity (a revision does not clear them) and close only by an
  accepted resolution or an admin closure; a withdrawn, redacted or missing dispute stays open.
  Disagreements are LATCHED by the single rule in "Transitions and the latch rule" below.
  Resolutions (qualified at their seq) name their object: objection-upheld (the dispute closes
  AND the challenged claims are unsupported at that revision, permanently), objection-rejected
  (the dispute closes), claim-supported / claim-unsupported (it clears every conflict
  episode open for that claim at its seq; the claim is covered with that outcome at that revision;
  claim-unsupported's restriction is permanent). A disagreement resolution is accepted only when an
  episode is open for its subject revision, blob and claim.
  A clearance is undone if its resolution later loses its positive effect. A restriction is
  not: an upheld objection's and a claim-unsupported's "unsupported at that revision" survive
  the resolution's withdrawal, redaction, conflict or missing bytes; only the closure or the
  clearance is undone. A resolution that becomes conflicted, void or unavailable can never
  clear a dispute or a latch again, even if its bytes come back (a replacement resolution may
  then be accepted), and never undoes a permanent unsupported ruling.

Transitions and the latch rule (new in version 4; REVIEW179-R3 R3-S8)
  For a subject identity k at its current revision n and a required claim c, the COUNTED VERDICT
  SET V(k, n, c) at a point is the set of verdicts that count for c by "Checks count now only if"
  and the policy rule above, negatives that outlived their check's positive effect included. A
  verdict's identity is (check id, check revision, blob, outcome). A CONFLICT exists at a point
  when V(k, n, c) holds two different outcomes.
  Timeline points: every event seq, every availability change seq, and every roles table's
  from_seq (also between events, and after the last event). The state at a point is the state
  after everything at or before it, with the roles table and availability in effect there. A
  roles table whose from_seq equals an event's seq is a point of its own just BEFORE that event:
  the rule is applied under the new table first, so the event at that seq is judged with every
  episode the table opened (a snapshot decision there sees the dispute; a ruling there can clear
  it).
  Transition inventory: every kind of change that can alter some V(k, n, c). It is a
  description, not a dispatch list: the rule is applied after EVERY point, whatever happened.
    T1  a check published: a new identity, or a new revision that replaces the old revision's
        verdicts (the old revision's verdicts stop counting);
    T2  a check losing its positive effect: withdrawal by its author, an admin withdraw or
        redact, a conflict on its revision (void), its bytes going missing (its confirmations
        stop counting; its negatives persist, P2);
    T3  a check regaining its positive effect: its bytes returning; a conflict repair (which
        never makes either conflicting version effective, so only other records gain);
    T4  the checker blocked or unblocked: a block, an unblock, a conflict naming the account,
        its repair, and an unblock or repair gaining or losing its positive effect;
    T5  a roles table taking effect: owners (the checker's, the subject owner's, a co-author's
        becoming known, unknown, equal or different), acting_for, maintainer_operated, the
        current policy (current-policy verdicts win, so a switch can expose or hide older ones)
        and the policies list;
    T6  the subject: published after its checks (an orphan check starts to count), or a new
        subject revision (verdict sets are per revision). The subject's own conflict, redaction
        or missing bytes do NOT change V (counting never reads the subject's lifecycle): they
        remove its coverage, and its conflicts still latch;
    T7  removal of a counted verdict that was hiding another (a current-policy check lost, so
        older-policy verdicts count again).
  Rulings (accepted disagreement resolutions) never change V; they change what is latched.
  Conflict episodes: for each (k, n, c) an ordered list of episodes. An episode's identity is
  (k, n, c, the seq of the point that opened it); it records its CAUSE (the event, availability
  change or roles table at that point), its WITNESS (every verdict counted for c while it was
  open, at a point where L1 applies) and its RULINGS (the resolutions that cleared it). It is
  OPEN unless one of its rulings clears now (positive effect, bytes never lost: see
  Resolutions).
  The rule, after every point, for every subject identity k at its current revision n and every
  claim c with a conflict now:
    L1  if an episode of (k, n, c) is open, every verdict in V(k, n, c) joins its witness; no new
        episode opens;
    L2  otherwise, if no episode of (k, n, c) exists, a new episode opens;
    L3  otherwise a new episode opens if and only if V(k, n, c) holds a verdict that is NOT
        COVERED and whose outcome differs from the latest clearing ruling's outcome
        (claim-supported: confirmed; claim-unsupported: unsupported). A ruling, accepted at its
        seq, COVERS the witnesses of the episodes it cleared and every verdict counted for c at
        that seq; a verdict is covered if a ruling that clears now covers it.
  A ruling names a revision n; it is accepted if an episode of (k, n, c) is open, whether or not
  n is still current, and then covers V(k, n, c) only if n is current at its seq (else only the
  witnesses). "The latest clearing ruling" is the one with the greatest seq among those that
  clear now; an unknown verdict always differs from it.
  A ruling's identity is its resolution record's (id, revision, blob). Episodes, their causes,
  witnesses and coverage are the reducer's internal record: the output shows only their effect
  (disputed, and each ruling's decision); a later contract version may publish them.
  Causality: a ruling clears only episodes open at its seq; an episode opened later is never
  cleared by an earlier ruling (P3). An episode, once opened, stays on record; it is closed only
  by a ruling and reopens if every ruling that cleared it loses its positive effect.
  Consequences (decisions of the contract, not inferences):
    - no silent clearance: once a conflict has counted, the subject revision stays disputed
      whatever later changes V (a revision of the check, a withdrawal, a block, a roles change),
      until an accepted qualified ruling clears it;
    - no re-latch by an unrelated event: after a ruling, a point that adds no uncovered
      disagreeing verdict (a covered verdict counting again after an unblock, a roles change or
      returning bytes; a new verdict agreeing with the ruling) opens nothing;
    - a new verdict the ruling never saw that disagrees with it opens a new episode, which needs
      a new ruling; a claim-unsupported restriction stays permanent whatever happens after it.
  disputed (latched part) = some episode of (k, n, c) open now, for a required claim c of the
  current revision n.

Admin (a maintainer at its seq): redact, withdraw, close-dispute, reopen-dispute,
  block-reviewer, unblock-reviewer, repair-conflict. Positive parts (unblock, repair, closure,
  reopening) are undone if the admin record loses its positive effect; restrictive parts stay.

Snapshot (the steward, a maintainer at its seq), judged on the prefix: add (not a member, not
  replaced, ready), replace (replaces a member with a ready non-member; the replaced entry is
  superseded until restored), remove (a member), restore (a replaced or removed non-member,
  ready). Ready = the current revision, active, no hold, complete, confirmed, undisputed, not
  closed administratively, no reassessment (a restore ignores the supersession its own replacement
  caused, or nothing replaced could be restored). in_snapshot = a member whose admitting record keeps
  its positive effect, ready now, not held.

Idea notes need every map input current, active and in_snapshot (else "needs reassessment").
  The core is accepted only if listed and every core entry is in_snapshot now.
  builder_eligible = an idea note, active, not held, complete, confirmed, not disputed, not
  closed administratively, no reassessment, core accepted.
  NO CONSUMER MAY USE builder_eligible FOR ANY AUTHORITY (publication, admission, merging, or any
  claim equivalent to a specialist's review) until a reviewed predecessor-verdict latch exists, or
  an explicit conservative guard implemented and tested in its place (REVIEW179-R4). Under this
  version a lone checker can revise its own "unsupported" to "confirmed" with no latch: T1 replaces
  the old revision's verdicts, so V never holds both and no episode opens, and the claim ends
  confirmed, undisputed and builder_eligible. This is the contract as written (the reducer, the
  oracle and the latch harness's ground model agree; tests/test_research_latch.py records it as a
  known limitation), not a defect to be relied on. Until then builder_eligible is a computed,
  displayable value only, and a wiring PR cannot inherit this library's review clearance.

Readings settled against the independent oracle (tests/research_oracle.py, written from this
contract by an agent that never saw this file; every disagreement found on random histories was
decided from the contract, the more conservative reading winning where it is silent). Agreement
is not correctness: the internal review of revision 2 found a blind spot both shared (current
availability projected into historical prefixes), fixed in revision 3 by ordered availability; the
review of revision 3 found another (an unblock making a disagreement count without latching it,
R3-S8), fixed in version 4 by the latch rule above and tested by bounded exhaustive small-state
histories (tests/test_research_latch.py) whose expectations come from neither implementation:
  - during the forward pass the "current" roles table is the one in effect at the point judged;
  - an unblock needs a block to lift; a dispute whose subject is not yet on record still applies;
  - one reference published with two different blobs is a conflict, whichever was accepted, and
    the identity's next revision waits for a repair;
  - in_snapshot needs the ADMITTED revision to be current and ready (a new revision needs a new
    steward decision), and replace and remove must name the admitted revision;
  - a redacted, missing or conflicted current revision shows no coverage;
  - a negative verdict that outlived its check's positive effect counts under any policy;
  - holds follow a reference through a check or a dispute to its subject (not through a
    resolution, whose effects stand on their own).

Not wired into any workflow (PR A of the addendum's delivery plan).
"""

import re

SUBJECT_TYPES = ("map-entry", "idea-note")
HEX40 = re.compile(r"^[0-9a-f]{40}$")
ACCOUNT = re.compile(r"^[1-9][0-9]{0,19}$")
ROLE_FIELDS = ("from_seq", "provenance", "owners", "maintainers", "maintainer_owner", "maintainer_operated",
               "qualified", "acting_for", "policy", "policies")


class EnvelopeError(Exception):
    pass


def split_ref(ref):
    """'idea-note/n1.r2' -> ('idea-note', 'n1', 2)"""
    kind, rest = ref.split("/", 1)
    rid, rev = rest.rsplit(".r", 1)
    return kind, rid, int(rev)


def _ref(key, n):
    return f"{key[0]}/{key[1]}.r{n}"


# ------------------------------------------------------------------ the envelope

def _is_int(v):
    return type(v) is int


def _ids(v, what):
    """A list of distinct decimal account ids; anything else is an EnvelopeError (never a substring test)."""
    if not isinstance(v, list) or not all(isinstance(x, str) and ACCOUNT.fullmatch(x) for x in v) \
            or len(set(v)) != len(v):
        raise EnvelopeError(f"a roles table's {what} is not a list of distinct account ids")


def _nonempty(v, what):
    if not isinstance(v, str) or not v:
        raise EnvelopeError(f"a roles table's {what} is not a non-empty string")


def _check_table(t):
    if not isinstance(t, dict) or set(t) != set(ROLE_FIELDS):
        raise EnvelopeError("a roles table has missing or unknown fields")
    if not _is_int(t["from_seq"]):
        raise EnvelopeError("a roles table's from_seq is not an integer")
    for f in ("provenance", "maintainer_owner", "policy"):
        _nonempty(t[f], f)
    if not isinstance(t["owners"], dict) or not all(
            isinstance(k, str) and ACCOUNT.fullmatch(k) and isinstance(v, str) and v for k, v in t["owners"].items()):
        raise EnvelopeError("a roles table's owners is not an object from account id to owner")
    for f in ("maintainers", "maintainer_operated", "qualified"):
        _ids(t[f], f)
    if not isinstance(t["acting_for"], dict) or not all(isinstance(k, str) and ACCOUNT.fullmatch(k)
                                                        for k in t["acting_for"]):
        raise EnvelopeError("a roles table's acting_for is not an object keyed by account id")
    for v in t["acting_for"].values():
        _ids(v, "acting_for")
    if not isinstance(t["policies"], list) or not all(isinstance(x, str) and x for x in t["policies"]) \
            or len(set(t["policies"])) != len(t["policies"]) or t["policy"] not in t["policies"]:
        raise EnvelopeError("a roles table's policies is not a list of distinct names containing its policy")


def _validate(env):
    if not isinstance(env, dict) or env.get("version") != 4 or set(env) != {"version", "events", "availability", "roles", "core"}:
        raise EnvelopeError("not a version 4 envelope")
    events, roles, core, avail = env.get("events"), env.get("roles"), env.get("core"), env.get("availability")
    if not isinstance(events, list) or not isinstance(roles, list) or not isinstance(avail, list):
        raise EnvelopeError("events, availability and roles must be lists")
    seqs, by_id, by_identity, kept = set(), {}, {}, []
    for e in events:
        if not isinstance(e, dict) or set(e) != {"seq", "event_id", "author", "blob", "published", "present", "record"}:
            raise EnvelopeError("an event has missing or unknown fields")
        if not isinstance(e["seq"], int) or isinstance(e["seq"], bool) or e["seq"] < 0:
            raise EnvelopeError("a seq is not a non-negative integer")
        if not isinstance(e["event_id"], str) or not 1 <= len(e["event_id"]) <= 80:
            raise EnvelopeError("an event_id is malformed")
        if not isinstance(e["author"], str) or not ACCOUNT.fullmatch(e["author"]):
            raise EnvelopeError("an author is not a decimal account id")
        if not isinstance(e["blob"], str) or not HEX40.fullmatch(e["blob"]):
            raise EnvelopeError("a blob is not 40 lowercase hex")
        if not isinstance(e["published"], bool) or not isinstance(e["present"], bool):
            raise EnvelopeError("published and present must be booleans")
        if e["present"] and not e["published"]:
            raise EnvelopeError("an event is present but not published")
        r = e["record"]
        if not isinstance(r, dict) or not all(k in r for k in ("type", "id", "revision")):
            raise EnvelopeError("a record lacks its identity")
        old = by_id.get(e["event_id"])
        if old is not None:
            if old != e:
                raise EnvelopeError("an event_id is repeated with different content")
            continue                                   # the same delivery twice: idempotent
        if e["seq"] in seqs:
            raise EnvelopeError("two events share a seq")
        seqs.add(e["seq"])
        by_id[e["event_id"]] = e
        ident = (r["type"], r["id"], r["revision"], e["blob"])
        prev = by_identity.get(ident)
        if prev is not None and prev["author"] != e["author"]:
            raise EnvelopeError("the same record and blob from two authors")
        if prev is None:
            by_identity[ident] = e
        kept.append(e)
    # Availability is a fact about the bytes: a change naming a duplicate delivery applies to the
    # earliest PUBLISHED delivery of the same identity and blob, the one the pass accepts.
    canon = {}
    for e in sorted(kept, key=lambda e: e["seq"]):
        r = e["record"]
        if e["published"]:
            canon.setdefault((r["type"], r["id"], r["revision"], e["blob"]), e)
    changes = {}
    for a in avail:
        if not isinstance(a, dict) or set(a) != {"seq", "event_id", "present"}:
            raise EnvelopeError("an availability change has missing or unknown fields")
        if not _is_int(a["seq"]) or a["seq"] < 0 or type(a["present"]) is not bool:
            raise EnvelopeError("an availability change is malformed")
        if a["seq"] in seqs:
            raise EnvelopeError("an availability change shares a seq")
        seqs.add(a["seq"])
        target = by_id.get(a["event_id"]) if isinstance(a["event_id"], str) else None
        if target is None or not target["published"]:
            raise EnvelopeError("an availability change names no published event")
        if a["seq"] <= target["seq"]:
            raise EnvelopeError("an availability change does not come after its event")
        tr = target["record"]
        owner = canon[(tr["type"], tr["id"], tr["revision"], target["blob"])]
        changes.setdefault(owner["event_id"], []).append((a["seq"], a["present"]))
    if not roles:
        raise EnvelopeError("no roles table")
    for t in roles:
        _check_table(t)
    froms = [t["from_seq"] for t in roles]
    if froms[0] != 0 or froms != sorted(set(froms)):
        raise EnvelopeError("roles tables must start at from_seq 0 and be strictly ordered")
    if core is not None:
        if not isinstance(core, dict) or set(core) != {"entries", "provenance"} \
                or not isinstance(core["provenance"], str) or not core["provenance"] \
                or not isinstance(core["entries"], list) \
                or not all(isinstance(x, str) and x.startswith("map-entry/") and "/" not in x[10:] and ".r" not in x
                           for x in core["entries"]):
            raise EnvelopeError("a malformed core")
    return (sorted(kept, key=lambda e: e["seq"]), roles, core, {k: sorted(v) for k, v in changes.items()},
            sorted(a["seq"] for a in avail))


# ------------------------------------------------------------------ the reducer

class _State:
    def __init__(self, roles, core, changes=None):
        self.roles, self.core = roles, core
        self.changes = changes or {}  # event_id -> [(seq, present)], ordered
        self.idents = {}          # (type, id) -> {"owner", "revs": {n: event}, "current", "withdrawn"}
        self.void = set()         # (type, id, n) of conflicted revisions
        self.conflicts = {}       # conflicted ref -> {"subjects": set, "accounts": set, "repairs": [event]}
        self.redacted = set()     # refs
        self.superseded_by = {}   # subject key -> ref of the superseding revision
        self.disputes = {}        # dispute ref -> {"key", "rev", "claims", "event", "closures": [], "reopens": []}
        self.episodes = {}        # (key, rev, claim) -> [{"opened", "cause", "witness": set, "rulings": [event]}]
        self.covers = {}          # resolution event_id -> the verdict identities it covers (L3)
        self.rulings = {}         # (key, rev, claim) -> [("unsupported", None) | ("confirmed", event)]
        self.blocks = {}          # account -> [("block", event) | ("unblock", event)]
        self.members = {}         # map-entry key -> admitting event
        self.replaced = {}        # map-entry key -> ref that replaced it (persists until restore)
        self.removed = set()
        self.decisions, self.reports = [], []
        self.cursor = None        # the seq being judged, during the forward pass
        self.versions = {}        # (type, id, n) -> every published event at that reference, accepted or not

    # ---- roles
    def table(self, seq):
        t = self.roles[0]
        for x in self.roles:
            if x["from_seq"] <= seq:
                t = x
        return t

    @property
    def now(self):
        """The current table: during the forward pass, the one in effect at the event being judged
        (P3: a later roles change is a later event); for the output, the last table."""
        return self.roles[-1] if self.cursor is None else self.table(self.cursor)

    # ---- effects
    def available(self, e):
        """Whether e's bytes are available at the prefix being judged (now, for the output): its last
        availability change at or before that seq, else its own `present` (P3: never a later fact)."""
        state = e["present"]
        at = self.cursor
        for seq, present in self.changes.get(e["event_id"], ()):
            if at is None or seq <= at:
                state = present
        return state

    def ever_lost(self, e):
        """Whether e's bytes were unavailable at any time up to the prefix being judged."""
        if not e["present"]:
            return True
        return any(not present and (self.cursor is None or seq <= self.cursor)
                   for seq, present in self.changes.get(e["event_id"], ()))

    def clears(self, e):
        """A resolution clears a dispute or a latch only while it keeps its positive effect AND its
        bytes were never lost: one that lost them never clears again, even when they come back."""
        return self.positive(e) and not (e["record"]["type"] == "resolution" and self.ever_lost(e))

    def ident_of(self, ref):
        k, rid, n = split_ref(ref)
        return (k, rid), n

    def accepted(self, ref):
        key, n = self.ident_of(ref)
        i = self.idents.get(key)
        return i is not None and n in i["revs"]

    def positive(self, e):
        """Whether an accepted event keeps its positive effect now."""
        r = e["record"]
        key = (r["type"], r["id"])
        i = self.idents.get(key)
        return (self.available(e) and _ref(key, r["revision"]) not in self.redacted and i is not None
                and not i["withdrawn"] and (key[0], key[1], r["revision"]) not in self.void
                and i["revs"].get(r["revision"]) is e)

    def held(self, key):
        return any(key in c["subjects"] and not any(self.positive(x) for x in c["repairs"])
                   for c in self.conflicts.values())

    def blocked(self, account):
        if any(account in c["accounts"] and not any(self.positive(x) for x in c["repairs"])
               for c in self.conflicts.values()):
            return True
        state = False
        for kind, e in self.blocks.get(account, ()):
            if kind == "block":
                state = True                      # restrictive: stays whatever happens to its record
            elif self.positive(e):
                state = False
        return state

    def dispute_open(self, d):
        last_reopen = max((x["seq"] for x in d["reopens"] if self.positive(x)), default=-1)
        return not any(self.clears(x) and x["seq"] > last_reopen for _, x in d["closures"])

    def closed_admin_only(self, d):
        last_reopen = max((x["seq"] for x in d["reopens"] if self.positive(x)), default=-1)
        live = [kind for kind, x in d["closures"] if self.clears(x) and x["seq"] > last_reopen]
        return bool(live) and "resolution" not in live

    # ---- subjects
    def current(self, key):
        i = self.idents.get(key)
        return (i["current"], i["revs"][i["current"]]) if i else (None, None)

    def lifecycle(self, key):
        n, e = self.current(key)
        ref = _ref(key, n)
        if ref in self.redacted:
            return "redacted"
        if not self.available(e):
            return "missing"
        if (key[0], key[1], n) in self.void:
            return "conflict"
        if self.idents[key]["withdrawn"]:
            return "withdrawn"
        if self.superseder(key) or key in self.replaced:
            return "superseded"
        return "active"

    def superseder(self, key):
        """A `supersedes` is restrictive (P2): honoured whenever the declaring identity and the
        superseded one share an owner, whichever was recorded first."""
        if key in self.superseded_by:
            return self.superseded_by[key]
        owner = self.idents[key]["owner"]
        for (t, rid), i in self.idents.items():
            if t != key[0] or (t, rid) == key or i["owner"] != owner:
                continue
            for n, e in sorted(i["revs"].items()):
                sup = e["record"].get("supersedes")
                if sup and self.ident_of(sup)[0] == key:
                    return _ref((t, rid), n)
        return None

    def eligible(self, t, checker, subj_key):
        i = self.idents[subj_key]
        owner = i["owner"]
        subj = i["revs"][i["current"]]["record"]
        coauthors = list(subj.get("coauthors", ()))
        # Adopted qpcp-check/0-calibration (#161): an agent the maintainer operates is internal
        # review and never counts as a check of ANY record, whoever owns the subject.
        if checker in t["maintainer_operated"]:
            return False
        if checker == owner or checker in coauthors:
            return False
        oc, os_ = t["owners"].get(checker), t["owners"].get(owner)
        if oc is None or os_ is None or oc == os_:
            return False
        # A co-author through another account of the same owner; an unknown co-author owner makes the
        # check uncountable (independence is never assumed).
        for ca in coauthors:
            oca = t["owners"].get(ca)
            if oca is None or oca == oc:
                return False
        acting = t["acting_for"].get(checker, [])
        if owner in acting or any(ca in acting for ca in coauthors):
            return False
        return True

    def usable_checks(self, key, restrictive=False):
        """The checks that count for the subject now. With restrictive=True, also those that lost
        their positive effect (withdrawn, redacted, missing, void): their negative verdicts still
        count (P2), their confirmations do not."""
        n, se = self.current(key)
        subj = se["record"]
        need_sources = {(s["ref"], s["sha256"]) for s in subj["sources"]}
        out = []
        for ck, ci in self.idents.items():
            if ck[0] != "check":
                continue
            ce = ci["revs"][ci["current"]]
            c = ce["record"]
            if (not restrictive and not self.positive(ce)) or c["subject"]["ref"] != _ref(key, n) \
                    or c["subject"]["blob"] != se["blob"]:
                continue
            who = ce["author"]
            if not (self.eligible(self.table(ce["seq"]), who, key) and self.eligible(self.now, who, key)):
                continue
            if self.blocked(who) or c["policy"] not in self.now["policies"]:
                continue
            if not need_sources <= {(s["ref"], s["sha256"]) for s in c["sources"]}:
                continue
            if set(c["map_entries"]) != set(subj.get("map_entries", ())):
                continue
            out.append(ce)
        return out

    def counted_ids(self, key):
        """V(key, current revision, claim) for every required claim: {claim: set of verdict
        identities (check id, check revision, blob, outcome)}, and the claims counted only from
        older policies."""
        n, se = self.current(key)
        required = [c["id"] for c in se["record"]["claims"]]
        by_policy, persistent = {}, {}
        for ce in self.usable_checks(key, restrictive=True):
            c = ce["record"]
            pos = self.positive(ce)
            cov = {x["claim"]: x["state"] for x in c["coverage"]}
            for v in c["verdicts"]:
                if not pos and v["outcome"] == "confirmed":
                    continue                     # a confirmation needs the check's positive effect
                if v["claim"] in required and cov.get(v["claim"]) in ("done", "unknown"):
                    vid = (c["id"], c["revision"], ce["blob"], v["outcome"])
                    if pos:
                        by_policy.setdefault(v["claim"], {}).setdefault(c["policy"], set()).add(vid)
                    else:
                        # a negative verdict that outlived its check's positive effect (P2): it counts
                        # under any policy, and is not a stale confirmation to reassess
                        persistent.setdefault(v["claim"], set()).add(vid)
        counted, old_policy = {}, []
        for claim in required:
            pol = by_policy.get(claim)
            if pol:
                if self.now["policy"] in pol:
                    counted[claim] = set(pol[self.now["policy"]])
                else:
                    counted[claim] = set().union(*pol.values())
                    old_policy.append(claim)
            if claim in persistent:
                counted.setdefault(claim, set()).update(persistent[claim])
        return counted, old_policy

    def counted(self, key):
        """{claim: set of outcomes}, and the claims counted only from older policies."""
        ids, old_policy = self.counted_ids(key)
        return {claim: {v[3] for v in vs} for claim, vs in ids.items()}, old_policy

    # ---- the latch rule (contract: "Transitions and the latch rule")
    def open_episodes(self, lk):
        return [ep for ep in self.episodes.get(lk, ()) if not any(self.clears(x) for x in ep["rulings"])]

    def latch_rule(self, cause):
        """Applied after EVERY timeline point, whatever happened there (L1 to L3)."""
        for key in [k for k in self.idents if k[0] in SUBJECT_TYPES]:
            n, _ = self.current(key)
            ids, _ = self.counted_ids(key)
            for claim, V in ids.items():
                if len({v[3] for v in V}) < 2:
                    continue                                  # no conflict now
                lk = (key, n, claim)
                eps = self.episodes.setdefault(lk, [])
                opened = self.open_episodes(lk)
                if opened:                                    # L1: the open episode's witness grows
                    for ep in opened:
                        ep["witness"] |= V
                    continue
                if eps:                                       # L3: every episode is cleared now
                    live = [x for ep in eps for x in ep["rulings"] if self.clears(x)]
                    covered = set().union(*(self.covers[x["event_id"]] for x in live))
                    latest = max(live, key=lambda x: x["seq"])
                    want = "confirmed" if latest["record"]["decision"] == "claim-supported" else "unsupported"
                    if not any(v not in covered and v[3] != want for v in V):
                        continue
                eps.append({"opened": self.cursor, "cause": cause, "witness": set(V), "rulings": []})   # L2, L3

    def assess(self, key):
        n, se = self.current(key)
        required = [c["id"] for c in se["record"]["claims"]]
        counted, old_policy = self.counted(key)
        bad = self.lifecycle(key) in ("redacted", "missing", "conflict")
        if bad:
            counted = {}                          # nothing current to cover: no coverage is shown
        for claim in ([] if bad else required):
            rulings = self.rulings.get((key, n, claim), [])
            if any(kind == "unsupported" for kind, _ in rulings):
                counted[claim] = {"unsupported"}
            elif any(kind == "confirmed" and self.clears(e) for kind, e in rulings):
                counted[claim] = {"confirmed"}
        open_claims = [c for c in required if c not in counted]
        coverage = "none" if len(open_claims) == len(required) else ("partial" if open_claims else "complete")
        if coverage != "complete":
            outcome = "none"
        else:
            outs = set().union(*counted.values())
            outcome = "unsupported" if "unsupported" in outs else ("unknown" if "unknown" in outs else "confirmed")
        disputes = [d for d in self.disputes.values() if d["key"] == key]
        latched = [lk for lk in self.episodes if lk[0] == key and lk[1] == n and self.open_episodes(lk)]
        disputed = any(self.dispute_open(d) for d in disputes) or bool(latched)
        closed_admin = any(not self.dispute_open(d) and self.closed_admin_only(d) for d in disputes)
        reasons = [f"claim {c} checked only under an older policy" for c in old_policy]
        return {"revision": n, "ref": _ref(key, n), "coverage": coverage, "open_claims": open_claims,
                "outcome": outcome, "disputed": disputed, "closed_administratively": closed_admin,
                "reasons": reasons}

    def ready(self, ref, restoring=False):
        """Ready for the snapshot. A restore ignores only the replacement's own supersession."""
        key, n = self.ident_of(ref)
        if key[0] != "map-entry" or key not in self.idents or self.idents[key]["current"] != n:
            return False
        life = self.lifecycle(key)
        if restoring and life == "superseded" and key in self.replaced and not self.superseder(key):
            life = "active"
        if life != "active" or self.held(key):
            return False
        a = self.assess(key)
        return (a["coverage"] == "complete" and a["outcome"] == "confirmed" and not a["disputed"]
                and not a["closed_administratively"] and not a["reasons"])

    def member(self, key):
        e = self.members.get(key)
        return e is not None and self.positive(e)

    def in_snapshot(self, key):
        """A member whose admitted revision is still current and ready: a new revision needs a new
        steward decision."""
        e = self.members.get(key)
        return self.member(key) and self.ready(e["record"]["entry"]) and not self.held(key)

    # ---- the forward pass
    def decide(self, e, accepted, reason):
        r = e["record"]
        if r["type"] in ("snapshot", "admin", "resolution"):
            action = r.get("action", r.get("decision"))
            self.decisions.append({"seq": e["seq"], "type": r["type"], "id": r["id"], "action": action,
                                   "accepted": accepted, "reason": reason})
        if not accepted:
            self.reports.append(f"{r['type']}/{r['id']}.r{r['revision']} (seq {e['seq']}): {reason}")

    def named_subjects(self, e):
        """Every subject identity, and every account, that a record names (for holds)."""
        r, subjects, accounts = e["record"], set(), set()

        def add_ref(ref, depth=0):
            """Follow a reference through to the subjects it bears on (a check, dispute or resolution)."""
            key, n = self.ident_of(ref)
            if key[0] in SUBJECT_TYPES:
                subjects.add(key)
                return
            if depth > 3:
                return
            i = self.idents.get(key)
            for v in ([] if i is None else list(i["revs"].values())) + list(self.versions.get((key[0], key[1], n), [])):
                vr = v["record"]
                if vr["type"] in ("check", "dispute"):      # not through a resolution: its effects stand
                    add_ref(vr["subject"]["ref"], depth + 1)
        t = r["type"]
        if t in SUBJECT_TYPES:
            subjects.add((t, r["id"]))
        if t in ("check", "dispute"):
            add_ref(r["subject"]["ref"])
        if t == "resolution":
            add_ref(r["dispute"]) if "dispute" in r else add_ref(r["disagreement"]["subject"]["ref"])
        if t == "withdrawal" or (t == "admin" and "subject" in r):
            add_ref(r["subject"])
        if t == "admin" and "account" in r:
            accounts.add(r["account"])
        if t == "snapshot":
            add_ref(r["entry"])
            if "replaces" in r:
                add_ref(r["replaces"])
        return subjects, accounts

    def conflict(self, ref, versions):
        key, n = self.ident_of(ref)
        self.void.add((key[0], key[1], n))
        c = self.conflicts.setdefault(ref, {"subjects": set(), "accounts": set(), "repairs": [], "blobs": set()})
        new = {v["blob"] for v in versions} - c["blobs"]
        if new and c["blobs"] and any(self.positive(x) for x in c["repairs"]):
            # A repair covers only the versions on record when it was made: a version with other bytes
            # published after it is a new conflict, held until a new repair.
            c["repairs"] = []
        c["blobs"] |= {v["blob"] for v in versions}
        for v in versions:
            s, a = self.named_subjects(v)
            c["subjects"] |= s
            c["accounts"] |= a

    def unrepaired(self, ref):
        c = self.conflicts.get(ref)
        return c is not None and not any(self.positive(x) for x in c["repairs"])

    def step(self, e):
        r = e["record"]
        key, n = (r["type"], r["id"]), r["revision"]
        ref = _ref(key, n)
        i = self.idents.get(key)
        earlier = self.versions.setdefault((key[0], key[1], n), [])
        earlier.append(e)
        # -- identity, revisions and conflicts (sections 2 and 8). One reference with two different
        # published blobs is an integrity break, whichever of them was accepted.
        if i is not None and n in i["revs"]:
            old = i["revs"][n]
            if old["blob"] == e["blob"]:
                self.reports.append(f"{ref} (seq {e['seq']}): a duplicate delivery, ignored")
                return
            self.conflict(ref, [old, e])
            self.decide(e, False, f"conflicts with the accepted blob of {ref}; both versions are void, and held")
            return
        if i is None:
            if n != 1:
                return self.decide(e, False, "the first published revision of an identity must be r1")
            i = self.idents[key] = {"owner": e["author"], "revs": {}, "current": 0, "withdrawn": None}
        elif e["author"] != i["owner"]:
            return self.decide(e, False, "a revision by an account that is not the owner")
        elif i["withdrawn"]:
            return self.decide(e, False, "a revision after withdrawal")
        elif n != i["current"] + 1:
            return self.decide(e, False, f"revision {n} does not follow r{i['current']}")
        elif self.unrepaired(_ref(key, i["current"])):
            return self.decide(e, False, f"r{i['current']} is conflicted and not repaired")
        i["revs"][n] = e
        i["current"] = n
        others = [v for v in earlier if v is not e and v["blob"] != e["blob"]]
        if others:
            # an earlier, refused version at the same reference had other bytes: accepted, and void
            self.conflict(ref, others + [e])
            self.decide(e, False, f"{ref} was published earlier with other bytes; both versions are void, and held")
            return
        handler = getattr(self, "on_" + r["type"].replace("-", "_"), None)
        if handler is not None:
            handler(e)
        elif r["type"] in ("snapshot", "admin", "resolution"):
            self.decide(e, True, "accepted")

    def on_map_entry(self, e):
        self._supersedes(e)

    def on_idea_note(self, e):
        self._supersedes(e)

    def _supersedes(self, e):
        r = e["record"]
        if "supersedes" not in r:
            return
        tkey, _ = self.ident_of(r["supersedes"])
        t = self.idents.get(tkey)
        if t is not None and t["owner"] == e["author"] and tkey != (r["type"], r["id"]):
            self.superseded_by[tkey] = _ref((r["type"], r["id"]), r["revision"])
        else:
            self.reports.append(f"{r['type']}/{r['id']}.r{r['revision']}: `supersedes` ignored, not the owner's")

    def on_check(self, e):
        r = e["record"]
        skey, _ = self.ident_of(r["subject"]["ref"])
        if skey not in self.idents or skey[0] not in SUBJECT_TYPES:
            self.reports.append(f"check/{r['id']}.r{r['revision']}: an orphan; its subject is not on record (yet)")

    def on_dispute(self, e):
        r = e["record"]
        skey, sn = self.ident_of(r["subject"]["ref"])
        if skey not in self.idents:
            # restrictive: it stays on record, and applies if its subject is published later
            self.reports.append(f"dispute/{r['id']}.r{r['revision']}: its subject is not on record (yet)")
        self.disputes[_ref(("dispute", r["id"]), r["revision"])] = {
            "key": skey, "rev": sn, "claims": list(r["claims"]), "event": e, "closures": [], "reopens": []}

    def on_resolution(self, e):
        r = e["record"]
        if e["author"] not in self.table(e["seq"])["qualified"]:
            return self.decide(e, False, "not from an identified qualified person")
        if not self.available(e):
            return self.decide(e, False, "its bytes are not present")
        if "dispute" in r:
            d = self.disputes.get(r["dispute"])
            if d is None or not self.dispute_open(d):
                return self.decide(e, False, f"{r['dispute']} is not an open dispute")
            d["closures"].append(("resolution", e))
            if r["decision"] == "objection-upheld":
                for claim in d["claims"]:
                    self.rulings.setdefault((d["key"], d["rev"], claim), []).append(("unsupported", None))
            return self.decide(e, True, "accepted")
        dis = r["disagreement"]
        skey, sn = self.ident_of(dis["subject"]["ref"])
        lk = (skey, sn, dis["claim"])
        opened = self.open_episodes(lk)
        if not opened or self.idents[skey]["revs"].get(sn, {}).get("blob") != dis["subject"]["blob"]:
            return self.decide(e, False, "no open conflict episode for that claim and blob")
        # Causality: it clears the episodes open at its seq, and covers their witnesses and every
        # verdict counted for the claim now (L3).
        cover = set()
        for ep in opened:
            ep["rulings"].append(e)
            cover |= ep["witness"]
        if self.idents[skey]["current"] == sn:
            cover |= self.counted_ids(skey)[0].get(dis["claim"], set())
        self.covers[e["event_id"]] = cover
        ruling = ("unsupported", None) if r["decision"] == "claim-unsupported" else ("confirmed", e)
        self.rulings.setdefault(lk, []).append(ruling)
        return self.decide(e, True, "accepted")

    def on_withdrawal(self, e):
        r = e["record"]
        tkey, _ = self.ident_of(r["subject"])
        t = self.idents.get(tkey)
        if t is None or t["owner"] != e["author"]:
            self.reports.append(f"withdrawal/{r['id']}.r{r['revision']}: refused, not from the owner of {r['subject']}")
            return
        t["withdrawn"] = t["withdrawn"] or "author"

    def on_admin(self, e):
        r = e["record"]
        a = r["action"]
        if e["author"] not in self.table(e["seq"])["maintainers"]:
            return self.decide(e, False, "not from a maintainer")
        if a in ("block-reviewer", "unblock-reviewer"):
            if a == "unblock-reviewer" and not self.blocked(r["account"]):
                return self.decide(e, False, f"{r['account']} is not blocked")
            self.blocks.setdefault(r["account"], []).append(("block" if a == "block-reviewer" else "unblock", e))
            return self.decide(e, True, "accepted")
        ref = r["subject"]
        if a == "repair-conflict":
            c = self.conflicts.get(ref)
            if c is None or any(self.positive(x) for x in c["repairs"]):
                return self.decide(e, False, f"{ref} is not a conflict under hold")
            c["repairs"].append(e)
            return self.decide(e, True, "accepted; neither conflicting version becomes effective")
        if a in ("close-dispute", "reopen-dispute"):
            d = self.disputes.get(ref)
            if d is None:
                return self.decide(e, False, f"{ref} is not a dispute on record")
            if a == "close-dispute":
                if not self.dispute_open(d):
                    return self.decide(e, False, f"{ref} is not open")
                d["closures"].append(("admin", e))
            else:
                if self.dispute_open(d):
                    return self.decide(e, False, f"{ref} is not closed")
                d["reopens"].append(e)
            return self.decide(e, True, "accepted")
        if not self.accepted(ref):
            return self.decide(e, False, f"{ref} is not on record")
        if a == "redact":
            self.redacted.add(ref)
        elif a == "withdraw":
            tkey, _ = self.ident_of(ref)
            self.idents[tkey]["withdrawn"] = self.idents[tkey]["withdrawn"] or "administrative"
        return self.decide(e, True, "accepted")

    def on_snapshot(self, e):
        r = e["record"]
        if e["author"] not in self.table(e["seq"])["maintainers"]:
            return self.decide(e, False, "not from the steward")
        ekey, _ = self.ident_of(r["entry"])
        a = r["action"]
        if a == "remove":
            if not self.member(ekey) or self.members[ekey]["record"]["entry"] != r["entry"]:
                return self.decide(e, False, f"{r['entry']} is not a member")
            del self.members[ekey]
            self.removed.add(ekey)
            return self.decide(e, True, "accepted")
        if self.member(ekey):
            return self.decide(e, False, f"{r['entry']} is already a member")
        if not self.ready(r["entry"], restoring=(a == "restore")):
            return self.decide(e, False, f"{r['entry']} is not ready (current, active, unheld, confirmed, undisputed)")
        if a == "add":
            if ekey in self.replaced:
                return self.decide(e, False, f"{r['entry']} was replaced; only a restore re-admits it")
        elif a == "replace":
            okey, _ = self.ident_of(r["replaces"])
            if not self.member(okey) or self.members[okey]["record"]["entry"] != r["replaces"]:
                return self.decide(e, False, f"{r['replaces']} is not a member")
            del self.members[okey]
            self.replaced[okey] = r["entry"]
        elif a == "restore":
            if ekey not in self.replaced and ekey not in self.removed:
                return self.decide(e, False, f"{r['entry']} was neither replaced nor removed")
            self.replaced.pop(ekey, None)
            self.removed.discard(ekey)
        self.members[ekey] = e
        return self.decide(e, True, "accepted")

    # ---- the output
    def output(self):
        states = {}
        for key in sorted(k for k in self.idents if k[0] == "map-entry"):
            states[f"{key[0]}/{key[1]}"] = self.subject_state(key)
        core_ok = (self.core is not None and bool(self.core["entries"])
                   and all(tuple(x.split("/", 1)) in self.idents and self.in_snapshot(tuple(x.split("/", 1)))
                           for x in self.core["entries"]))
        for key in sorted(k for k in self.idents if k[0] == "idea-note"):
            states[f"{key[0]}/{key[1]}"] = self.subject_state(key)
        for sid, st in states.items():
            blocking = []
            if st["type"] != "idea-note":
                blocking.append("not an idea note")
            if st["lifecycle"] != "active":
                blocking.append(f"lifecycle {st['lifecycle']}")
            if st["hold"]:
                blocking.append("held after a conflict")
            if st["coverage"] != "complete":
                blocking.append(f"coverage {st['coverage']}")
            if st["outcome"] != "confirmed":
                blocking.append(f"outcome {st['outcome']}")
            if st["disputed"]:
                blocking.append("disputed")
            if st["closed_administratively"]:
                blocking.append("a dispute was closed administratively")
            if st["needs_reassessment"]:
                blocking.append("needs reassessment")
            if not core_ok:
                blocking.append("the stage 0 core is not accepted")
            st["builder_eligible"] = not blocking
            st["blocking_reasons"] = blocking
        held = set()
        for c in self.conflicts.values():
            if not any(self.positive(x) for x in c["repairs"]):
                held |= c["subjects"]
        holds = sorted(f"{k[0]}/{k[1]}" for k in held)
        return {"states": states, "decisions": self.decisions, "holds": holds, "reports": self.reports}

    def subject_state(self, key):
        a = self.assess(key)
        reasons = list(a["reasons"])
        if key[0] == "idea-note":
            n, se = self.current(key)
            for m in se["record"].get("map_entries", ()):
                mkey, mn = self.ident_of(m)
                if mkey not in self.idents:
                    reasons.append(f"{m}: missing")
                elif self.idents[mkey]["current"] != mn:
                    reasons.append(f"{m}: now at r{self.idents[mkey]['current']}")
                elif self.lifecycle(mkey) != "active":
                    reasons.append(f"{m}: {self.lifecycle(mkey)}")
                elif not self.in_snapshot(mkey):
                    reasons.append(f"{m}: not in the current map snapshot")
        life = self.lifecycle(key)
        return {"type": key[0], "id": key[1], "revision": a["revision"], "ref": a["ref"], "lifecycle": life,
                "publication": "tombstone" if life == "redacted" else "published",
                "coverage": a["coverage"], "open_claims": a["open_claims"], "outcome": a["outcome"],
                "disputed": a["disputed"], "closed_administratively": a["closed_administratively"],
                "needs_reassessment": bool(reasons), "reassessment_reasons": reasons, "hold": self.held(key),
                "snapshot_member": key[0] == "map-entry" and self.member(key),
                "in_snapshot": key[0] == "map-entry" and self.in_snapshot(key)}


def reduce(envelope):
    events, roles, core, changes, change_seqs = _validate(envelope)
    s = _State(roles, core, changes)
    # Timeline points: every event, every availability change, and every roles table's from_seq
    # (a table may take effect between events, after the last, or just before an event).
    # A table's own point comes just before an event at the same seq (the contract's timeline).
    points = [(t["from_seq"], 2, None) for t in roles if t["from_seq"] not in set(change_seqs)] \
        + [(e["seq"], 0, e) for e in events] + [(c, 1, None) for c in change_seqs]
    timeline = sorted(points, key=lambda x: (x[0], x[1] != 2))
    for seq, kind, e in timeline:
        s.cursor = seq
        if kind == 0:
            if not e["published"]:
                s.reports.append(f"seq {e['seq']}: unpublished, no effect")
            else:
                s.step(e)
        s.latch_rule(("event", e["event_id"]) if kind == 0 else ("availability", seq) if kind == 1 else ("roles", seq))
    s.cursor = None
    return s.output()
