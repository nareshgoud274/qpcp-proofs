#!/usr/bin/env python3
"""The state reducer for research records (lanes addendum, section 1, R1; #176).

    research_state.reduce(events, roles, core_accepted=False) -> {record_id: state}

Pure: no I/O, no clock, no randomness; the same input always gives the same output.
It is the only place a record's current state is computed. Nothing in a record file sets
a status, and nothing here trusts a file's own claims about who wrote it.

Input
  events: admitted records, each a dict
      {"seq": int (ledger order), "author": account id (from the API, never the file),
       "blob": 40-hex Git blob, "record": the validated record (scripts/research_form.py)}
  roles: {"owners": {account id: owner id} (declared; an account with no entry is its own owner),
          "maintainer_owner": owner id of the maintainer,
          "maintainer_operated": [account ids the maintainer operates],
          "maintainers": [account ids that may act administratively],
          "qualified": [account ids of identified qualified persons],
          "policy": the current checking-policy version}
  core_accepted: whether the stage 0 core has been accepted into the map snapshot.

Output, per record id (its current revision):
  lifecycle (active | withdrawn | superseded | redacted | conflict), publication,
  coverage (none | partial | complete) and open_claims, outcome (none | confirmed |
  unsupported | unknown), disputed and closed_administratively, needs_reassessment and
  its reasons, builder_eligible and blocking_reasons, in_snapshot, history, reports.

Not wired into any workflow (PR A of the addendum's delivery plan).
"""

LIFECYCLE_ORDER = ("redacted", "conflict", "withdrawn", "superseded", "active")
SUBJECT_TYPES = ("map-entry", "idea-note")


def split_ref(ref):
    """'idea-note/n1.r2' -> ('idea-note', 'n1', 2)"""
    kind, rest = ref.split("/", 1)
    rid, rev = rest.rsplit(".r", 1)
    return kind, rid, int(rev)


def _owner(roles, account):
    return roles.get("owners", {}).get(account, f"self:{account}")


def reduce(events, roles, core_accepted=False):
    events = sorted(events, key=lambda e: e["seq"])
    maintainers = set(roles.get("maintainers", ()))
    qualified = set(roles.get("qualified", ()))
    operated = set(roles.get("maintainer_operated", ()))
    policy = roles.get("policy")

    # ---- records and their revisions (subjects: map entries and idea notes)
    revisions = {}      # id -> {rev: event}
    conflicts = set()
    reports = []
    for e in events:
        r = e["record"]
        key = (r["type"], r["id"])
        revs = revisions.setdefault(key, {})
        old = revs.get(r["revision"])
        if old is not None and old["blob"] != e["blob"]:
            conflicts.add(key)
            reports.append(f"{r['type']}/{r['id']}.r{r['revision']}: two different blobs at one revision")
        revs.setdefault(r["revision"], e)

    subjects = {k: v for k, v in revisions.items() if k[0] in SUBJECT_TYPES}

    def current(key):
        revs = subjects.get(key)
        return (max(revs), revs[max(revs)]) if revs else (None, None)

    def ref_of(key, rev):
        return f"{key[0]}/{key[1]}.r{rev}"

    # ---- administrative and author actions
    blocked = set()
    redacted, withdrawn_by, closed_admin = {}, {}, set()
    superseded_by = {}
    for e in events:
        r, who = e["record"], e["author"]
        t = r["type"]
        if t == "admin":
            if who not in maintainers:
                reports.append(f"admin/{r['id']}: ignored, not from a maintainer")
                continue
            a = r["action"]
            if a == "block-reviewer":
                blocked.add(r["account"])
            elif a == "unblock-reviewer":
                blocked.discard(r["account"])
            else:
                k, rid, rev = split_ref(r["subject"])
                if a == "redact":
                    redacted[(k, rid)] = rev
                elif a == "withdraw":
                    withdrawn_by[(k, rid)] = "administrative"
                elif a == "close-dispute":
                    closed_admin.add(r["subject"])
        elif t == "withdrawal":
            k, rid, rev = split_ref(r["subject"])
            _, cur = current((k, rid))
            if cur is not None and cur["author"] == who:
                withdrawn_by[(k, rid)] = "author"
            else:
                reports.append(f"withdrawal/{r['id']}: ignored, not from the subject's author")
        elif t in SUBJECT_TYPES and "supersedes" in r:
            k, rid, rev = split_ref(r["supersedes"])
            _, cur = current((k, rid))
            if cur is not None and cur["author"] == who and (k, rid) != (t, r["id"]):
                superseded_by[(k, rid)] = ref_of((t, r["id"]), r["revision"])
            else:
                reports.append(f"{t}/{r['id']}: `supersedes` ignored, not the superseded record's author")

    # ---- checks, disputes, resolutions
    def coauthors(ev):
        return set(ev["record"].get("coauthors", ()))

    def eligible_check(e, subj_ev):
        who = e["author"]
        author = subj_ev["author"]
        if who == author or who in coauthors(subj_ev) or who in blocked:
            return False
        if _owner(roles, who) == _owner(roles, author):
            return False
        if _owner(roles, author) == roles.get("maintainer_owner") and who in operated:
            return False
        return True

    checks = {}          # subject ref -> [(event, eligible)]
    disputes = {}        # dispute ref -> (subject ref, event)
    resolved = set()
    for e in events:
        r = e["record"]
        if r["type"] == "check":
            sref = r["subject"]["ref"]
            k, rid, rev = split_ref(sref)
            subj_ev = subjects.get((k, rid), {}).get(rev)
            if subj_ev is None or subj_ev["blob"] != r["subject"]["blob"]:
                reports.append(f"check/{r['id']}: orphan (its subject or blob is not on record)")
                continue
            checks.setdefault(sref, []).append((e, eligible_check(e, subj_ev)))
        elif r["type"] == "dispute":
            disputes[f"dispute/{r['id']}.r{r['revision']}"] = (r["subject"]["ref"], e)
        elif r["type"] == "resolution":
            if e["author"] in qualified:
                resolved.add(r["dispute"])
            else:
                reports.append(f"resolution/{r['id']}: ignored, not from an identified qualified person")

    # ---- per subject
    states = {}

    def lifecycle_of(key):
        rev, ev = current(key)
        if key in redacted and redacted[key] == rev:
            return "redacted"
        if key in conflicts:
            return "conflict"
        if key in withdrawn_by:
            return "withdrawn"
        if key in superseded_by:
            return "superseded"
        return "active"

    def assess(key):
        rev, ev = current(key)
        r = ev["record"]
        sref = ref_of(key, rev)
        required = [c["id"] for c in r["claims"]]
        verdicts = {}
        confirming_policies = set()
        for ce, ok in checks.get(sref, []):
            if not ok:
                continue
            states_cov = {c["claim"]: c["state"] for c in ce["record"]["coverage"]}
            for v in ce["record"]["verdicts"]:
                if states_cov.get(v["claim"]) in ("done", "unknown"):
                    verdicts.setdefault(v["claim"], set()).add(v["outcome"])
                    confirming_policies.add(ce["record"]["policy"])
        open_claims = [c for c in required if c not in verdicts]
        coverage = "none" if len(open_claims) == len(required) else ("partial" if open_claims else "complete")
        conflicting = sorted(c for c, outs in verdicts.items() if len(outs) > 1)
        if coverage != "complete":
            outcome = "none"
        else:
            outs = set().union(*verdicts.values())
            outcome = "unsupported" if "unsupported" in outs else ("unknown" if "unknown" in outs else "confirmed")
        open_disputes = [d for d, (s, _) in disputes.items() if s == sref and d not in resolved and d not in closed_admin]
        admin_closed = [d for d, (s, _) in disputes.items() if s == sref and d in closed_admin and d not in resolved]
        disputed = bool(open_disputes or conflicting)
        reasons = []
        for m in r.get("map_entries", ()):
            mk, mid, mrev = split_ref(m)
            crev, cev = current((mk, mid))
            if cev is None:
                reasons.append(f"{m}: missing")
            elif crev != mrev:
                reasons.append(f"{m}: now at r{crev}")
            elif lifecycle_of((mk, mid)) != "active":
                reasons.append(f"{m}: {lifecycle_of((mk, mid))}")
        if policy is not None and any(p != policy for p in confirming_policies):
            reasons.append(f"checked under {sorted(p for p in confirming_policies if p != policy)}, now {policy}")
        return {"revision": rev, "ref": sref, "coverage": coverage, "open_claims": open_claims, "outcome": outcome,
                "disputed": disputed, "conflicting_claims": conflicting, "open_disputes": open_disputes,
                "closed_administratively": bool(admin_closed), "needs_reassessment": bool(reasons),
                "reassessment_reasons": reasons}

    for key in subjects:
        rev, ev = current(key)
        st = {"type": key[0], "id": key[1], "lifecycle": lifecycle_of(key),
              "publication": "tombstone" if lifecycle_of(key) == "redacted" else "published",
              "withdrawn_by": withdrawn_by.get(key), "superseded_by": superseded_by.get(key)}
        st.update(assess(key))
        st["history"] = {f"r{rv}": {"blob": e["blob"], "seq": e["seq"]} for rv, e in sorted(subjects[key].items())}
        states[f"{key[0]}/{key[1]}"] = st

    # ---- the map snapshot: decisions in ledger order, against the conditions now
    def snapshot_ready(ref):
        k, rid, rev = split_ref(ref)
        st = states.get(f"{k}/{rid}")
        return (st is not None and st["revision"] == rev and st["lifecycle"] == "active"
                and st["coverage"] == "complete" and st["outcome"] == "confirmed" and not st["disputed"]
                and not st["closed_administratively"] and not st["needs_reassessment"])

    in_snapshot = {}
    for e in events:
        r = e["record"]
        if r["type"] != "snapshot":
            continue
        if e["author"] not in maintainers:
            reports.append(f"snapshot/{r['id']}: ignored, not from the steward")
            continue
        entry = r["entry"]
        k, rid, _ = split_ref(entry)
        if r["action"] == "remove":
            in_snapshot.pop(f"{k}/{rid}", None)
            continue
        if not snapshot_ready(entry):
            reports.append(f"snapshot/{r['id']}: refused, {entry} is not confirmed, undisputed and current")
            continue
        if r["action"] == "replace":
            ok_, oid, _ = split_ref(r["replaces"])
            if f"{ok_}/{oid}" not in in_snapshot:
                reports.append(f"snapshot/{r['id']}: refused, {r['replaces']} is not in the snapshot")
                continue
            in_snapshot.pop(f"{ok_}/{oid}")
            old = states.get(f"{ok_}/{oid}")
            if old is not None and old["lifecycle"] == "active":
                old["lifecycle"] = "superseded"
                old["superseded_by"] = entry
        in_snapshot[f"{k}/{rid}"] = entry
    for sid, st in states.items():
        # An entry drops out of the current snapshot once its conditions stop holding.
        st["in_snapshot"] = sid in in_snapshot and snapshot_ready(in_snapshot[sid]) and st["lifecycle"] == "active"

    # ---- builder eligibility (#161 clarifications, plus the core gate)
    for sid, st in states.items():
        blocking = []
        if st["type"] != "idea-note":
            blocking.append("not an idea note")
        if st["lifecycle"] != "active":
            blocking.append(f"lifecycle {st['lifecycle']}")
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
        if not core_accepted:
            blocking.append("the stage 0 core is not accepted")
        st["builder_eligible"] = not blocking
        st["blocking_reasons"] = blocking

    return {"states": states, "reports": reports}
