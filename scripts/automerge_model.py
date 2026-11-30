#!/usr/bin/env python3
"""The automatic-merge DECISION MODEL: read-only, pure, NOT a merger (automerge plan revision 2,
sequence items 1 and 2). Nothing here merges, dispatches, comments, labels or writes anything.

    automerge_model.decide(snapshot) -> {"pr", "decision", "eligible_if_enabled", "case_reasons",
                                         "activation_reasons", "evidence_basis", "tuple"}

`snapshot` is everything the decision may use, captured once (scripts/automerge_shadow.py builds
it read-only from the GitHub API; tests/automerge_cases/ holds recorded ones). The model never
reads anything else, so the same snapshot always gives the same decision.

DECISIONS
  refuse    outside this automerger's scope for good (not exactly one added proof or refutation
            file against main, a lemma statement, a draft, a maintainer's pull request)
  manual    a person must look: a human hold (changes requested, a disputed or needs-maintainer
            label, a disputed step), a settled step (a proof of a proved or refuted step, a
            refutation of a proved one, a proof and a refutation both verified), a retired or
            missing statement, or an issue side effect that is not exactly the step's own issue
  wait      not yet decidable: no trusted evidence, evidence not bound to this exact pull request
            generation, head, base and tested merge, an incomplete or mixed execution, a stale
            base (a rerun never refreshes it: a new pull request event must produce new-base
            evidence), an incomplete claims replay, or another account's live claim
  eligible  every case condition holds. It is "would-merge" only if every ACTIVATION condition
            holds too (below); otherwise the shadow report logs "eligible if enabled".

ACTIVATION CONDITIONS (system-wide; none holds today, so nothing is ever "would-merge" now):
  enabled         the maintainer's activation flag (automerge.yml is a forced dry run)
  kill switch     off, rechecked before every send
  evidence        produced by the trusted evidence producer in the unchanged check workflow
                  (none exists yet: historical evidence is reconstructed and marked synthetic)
  server gate     a server-enforced current-base gate (strict required checks or a merge queue);
                  protect-main has strict_required_status_checks_policy=false today
  health          a durable, main-controlled health record in state "ok" whose last refresh
                  succeeded; a missing or unreadable record is not ok (no bootstrap by default)
  issue mapping   a main-controlled mapping from canonical step id to issue (none exists yet)

THE BINDING (review item 1). Evidence counts only if it names this repository id, this pull
request NUMBER and lifecycle GENERATION (the opened/reopened event it was made for), this head,
the captured main M as base, a tested merge commit whose parents are exactly [M, head] and whose
tree is recorded, the workflow path .github/workflows/check.yml at an unchanged blob, a run id and
attempt, and every expected job succeeding IN THAT ATTEMPT (a complete execution; a partial rerun
reusing another attempt's job is not one). A branch name or a head sha alone never identifies a
pull request.

SIDE EFFECTS (review item 5). The step's issue comes from the main-controlled mapping at M, never
from a title or the contributor's closing line. The effective closing issues (body and manual
links) must be exactly that issue; no commit brought in may carry a closing keyword. Anything else
is manual. The body can still be edited after the last read: that window is a stated residual.

UNKNOWN WAITS (review 195, M1). The snapshot is validated against a CLOSED schema before any
decision (SNAPSHOT_SCHEMA below: every required key present, no unknown key, every value of its
exact type). A schema failure is "wait", with the failing paths as its reasons; nothing is ever
guessed from a partial snapshot. Beyond the schema, a positive decision requires every one of
these to be POSITIVELY KNOWN, and an unknown, missing or contradictory one is "wait":
  identity        the pull request's lifecycle generation (null is unknown); its head is the last
                  commit listed; the evidence names the same repository, number, generation, head
  listings        files, commits and reviews read completely (pr.listing_complete is true)
  claims          a complete replay with a named watermark and provenance, observed at or before
                  the snapshot's captured_at and expiring after it (an expired replay is stale).
                  Times are real UTC instants, parsed and compared as instants; an impossible
                  date or time fails the schema (M5). The replay's invariants hold everywhere in
                  it: a step has at most one holder, listed once, and an account holds at most
                  one step; any break is contradictory. The step itself has no holder, or exactly
                  the author (M3)
  settled steps   every combination of a proved or refuted step with a proof or refutation is
                  manual, including a second refutation of a refuted step (M4)
  JSON            a serialized snapshot is read only by loads_strict / decide_json: a duplicate
                  key at any depth, NaN, Infinity or a number overflowing to infinity waits
  step status     "open" (a proved or refuted step is manual, as above); "pending" or "unknown"
                  waits; a proved or refuted step with no statement at M is contradictory
  issue           the step's issue from the main-controlled mapping (null is unknown)
  closing issues  closing_issues_complete is true, and every closing keyword in the body for this
                  repository is among closing_issues (a "complete" list missing one contradicts it)

STRICT TYPES (review 195, M2). Every flag is a real boolean (true or false: never 0, 1, "true",
"false" or null where a boolean is required), and every integer is a real integer, not a boolean,
inside a stated range. An activation flag counts only if it `is True` (kill_switch only if it
`is False`); the system block is validated by the same closed schema, and a malformed system block
is an activation reason, so it can never be "would-merge".
"""

import datetime
import json
import math
import re

SCHEMA = "qpcp-automerge-snapshot/2"
STEP = re.compile(r"^S\d{3,6}$")
PATH = re.compile(r"^QPCP/(Proofs|Refutations)/(S\d{3,6})\.lean$")
LEMMA = re.compile(r"^QPCP/Lemmas/L\d{1,9}\.lean$")
HEX40 = re.compile(r"^[0-9a-f]{40}$")
TIME = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")      # UTC; parsed as a real instant (M5)
GENERATION = re.compile(r"^(opened|reopened):\S{1,200}$")

# A closing keyword, then an issue reference in any form GitHub links: #n, owner/repo#n, or an issue URL.
CLOSING = re.compile(r"\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)\b\s*:?\s+"
                     r"(?:https?://github\.com/([\w.-]+/[\w.-]+)/issues/(\d+)|(?:([\w.-]+/[\w.-]+))?#(\d+))", re.I)
HOLD_LABELS = ("disputed", "needs-maintainer")
EXPECTED_JOBS = ("pull request", "check")
WORKFLOW = ".github/workflows/check.yml"


def _closing(text, repo):
    """Every issue a closing keyword in `text` names: ("here", n) for this repository, ("other", ref)
    for another repository's issue (which a merge here may still close: always manual)."""
    out = set()
    for url_repo, url_n, ref_repo, ref_n in CLOSING.findall(text or ""):
        where, n = (url_repo, url_n) if url_n else (ref_repo, ref_n)
        out.add(("here", int(n)) if not where or where.lower() == repo.lower() else ("other", f"{where}#{n}"))
    return out


class StrictJSONError(ValueError):
    pass


def _no_duplicates(pairs):
    out = {}
    for k, v in pairs:
        if k in out:
            raise StrictJSONError(f"duplicate key {k!r}")
        out[k] = v
    return out


def _no_constant(name):
    raise StrictJSONError(f"non-JSON constant {name}")


def _finite_float(text):
    v = float(text)
    if not math.isfinite(v):
        raise StrictJSONError(f"non-finite number {text}")
    return v


def loads_strict(data):
    """The only JSON parser for authority-bearing input (review 195-R2): a duplicate key at any depth,
    NaN/Infinity, or a number that overflows to infinity is an error, never a last-value-wins dict."""
    if isinstance(data, (bytes, bytearray)):
        data = data.decode("utf-8")
    return json.loads(data, object_pairs_hook=_no_duplicates, parse_constant=_no_constant,
                      parse_float=_finite_float)


def decide_json(data):
    """decide() on a serialized snapshot: an input the strict parser refuses WAITS, never guessed."""
    try:
        s = loads_strict(data)
    except (StrictJSONError, ValueError, UnicodeDecodeError) as e:
        return {"pr": None, "decision": "wait", "eligible_if_enabled": False,
                "case_reasons": [f"the snapshot is not strict JSON ({e}): never guessed"],
                "activation_reasons": ["the snapshot is not strict JSON: no activation condition is read from it"],
                "evidence_basis": "none", "tuple": {}}
    return decide(s)


# ---------------------------------------------------------------- the closed schema (M1, M2)
# A spec is a predicate (a function with a `what` description), or one of:
#   ("obj", {key: spec}, {optional keys})   a dict with exactly these keys (optional ones may be absent)
#   ("list", spec, max)                     a list of at most `max` items, each matching spec
#   ("map", key-regex, spec, max)           a dict whose keys match the regex, values the spec
#   ("null", spec)                          null, or spec


def _p(what, f):
    f.what = what
    return f


def _int(lo, hi):
    return _p(f"an integer in [{lo}, {hi}]", lambda x: type(x) is int and lo <= x <= hi)


def _text(n):
    return _p(f"a string of at most {n} characters", lambda x: type(x) is str and len(x) <= n)


def _match(rx, what):
    return _p(what, lambda x: type(x) is str and rx.fullmatch(x) is not None)


def _one(*vals):
    return _p(f"one of {', '.join(map(repr, vals))}", lambda x: type(x) is str and x in vals)


BOOL = _p("a boolean (true or false)", lambda x: x is True or x is False)
SHA = _match(HEX40, "a 40-hex sha")
def instant(x):
    """A real UTC instant from "YYYY-MM-DDTHH:MM:SSZ", or None (M5: never compared as text, so an
    impossible date such as 9999-99-99T99:99:99Z is unknown evidence, not a lasting permission)."""
    if type(x) is not str or TIME.fullmatch(x) is None:
        return None
    try:
        return datetime.datetime.strptime(x, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.timezone.utc)
    except ValueError:
        return None


WHEN = _p("a real UTC time YYYY-MM-DDTHH:MM:SSZ", lambda x: instant(x) is not None)
POS = _int(1, 2 ** 53)
ISSUE = _int(1, 10 ** 9)
ATTEMPT = _int(1, 1000)
DIGITS = _match(re.compile(r"[1-9][0-9]{0,19}"), "a numeric account id as a string")
STEPID = _match(STEP, "a step id")

FILE = ("obj", {"filename": _text(500), "status": _text(40), "sha": SHA}, set())
EVIDENCE = ("obj", {
    "synthetic": BOOL, "producer": _text(100), "repository_id": POS, "pr_number": ISSUE,
    "pr_generation": _match(GENERATION, "a generation opened:… or reopened:…"),
    "head_sha": SHA, "base_sha": SHA, "merge_sha": SHA, "merge_parents": ("list", SHA, 2), "merge_tree": SHA,
    "workflow_path": _text(200), "workflow_blob": SHA, "proof_blob": SHA, "run_id": POS, "run_attempt": ATTEMPT,
    "jobs": ("map", re.compile(r"[\w .()-]{1,100}"),
             ("obj", {"attempt": ATTEMPT, "conclusion": _text(40)}, set()), 50),
}, {"producer"})
SYSTEM = ("obj", {
    "enabled": BOOL, "kill_switch": ("null", BOOL), "server_gate": BOOL, "issue_mapping": ("null", _text(100)),
    "health": ("null", ("obj", {"state": _text(40), "last_refresh": _text(40)}, set())),
}, set())
SNAPSHOT_SCHEMA = ("obj", {
    "schema": _one(SCHEMA),
    "captured_at": WHEN,
    "repository": ("obj", {"id": POS, "full_name": _match(re.compile(r"[\w.-]{1,100}/[\w.-]{1,100}"), "owner/repo")}, set()),
    "main": ("obj", {"sha": SHA, "workflow_blob": SHA}, set()),
    "pr": ("obj", {
        "number": ISSUE, "state": _one("open", "closed"), "draft": BOOL, "base_ref": _text(255), "base_sha": SHA,
        "head_sha": SHA, "head_ref": _text(255), "head_repo": ("null", _text(201)), "author_id": DIGITS,
        "author_is_maintainer": BOOL,
        "generation": ("null", _match(GENERATION, "a generation opened:… or reopened:…")),
        "changed_files": _int(0, 3000), "files": ("list", FILE, 3000), "listing_complete": BOOL,
        "body": _text(65536), "labels": ("list", _text(100), 100),
        "closing_issues": ("list", ISSUE, 100), "closing_issues_complete": BOOL,
        "effective_reviews": ("list", ("obj", {"user": _text(100),
                                               "state": _one("APPROVED", "CHANGES_REQUESTED", "DISMISSED")}, set()), 1000),
        "commits": ("list", ("obj", {"sha": SHA, "message": _text(65536)}, set()), 250),
    }, set()),
    "steps": ("map", STEP, ("obj", {
        "statement_at_M": BOOL, "retired": BOOL, "disputed": BOOL, "issue": ("null", ISSUE),
        "status": _one("open", "pending", "proved", "refuted", "unknown"),
    }, set()), 1000),
    "claims": ("obj", {
        "complete": BOOL, "watermark": ("null", _text(200)), "provenance": ("null", _text(200)),
        "observed_at": ("null", WHEN), "expires_at": ("null", WHEN),
        "holders": ("map", STEP, ("list", DIGITS, 100), 1000),
    }, set()),
    "other_results": ("list", ("obj", {"pr": ISSUE, "step": STEPID, "kind": _one("proof", "refutation"),
                                       "verified": BOOL}, set()), 1000),
    "evidence": ("null", EVIDENCE),
    "system": SYSTEM,
}, set())


def schema_errors(x, spec=SNAPSHOT_SCHEMA, path="snapshot"):
    """Every place `x` departs from `spec`, as "path: problem" strings (empty if it conforms)."""
    errs = []
    if callable(spec):
        if not spec(x):
            errs.append(f"{path}: not {spec.what}")
        return errs
    kind = spec[0]
    if kind == "null":
        return [] if x is None else schema_errors(x, spec[1], path)
    if kind == "obj":
        _, fields, optional = spec
        if type(x) is not dict:
            return [f"{path}: not an object"]
        for k in sorted(set(x) - set(fields), key=str):
            errs.append(f"{path}.{k}: an unknown key (the schema is closed)")
        for k, sub in fields.items():
            if k not in x:
                if k not in optional:
                    errs.append(f"{path}.{k}: missing")
            else:
                errs.extend(schema_errors(x[k], sub, f"{path}.{k}"))
        return errs
    if kind == "list":
        _, sub, most = spec
        if type(x) is not list:
            return [f"{path}: not a list"]
        if len(x) > most:
            return [f"{path}: more than {most} items"]
        for i, v in enumerate(x):
            errs.extend(schema_errors(v, sub, f"{path}[{i}]"))
        return errs
    if kind == "map":
        _, rx, sub, most = spec
        if type(x) is not dict:
            return [f"{path}: not an object"]
        if len(x) > most:
            return [f"{path}: more than {most} entries"]
        for k, v in x.items():
            if type(k) is not str or not rx.fullmatch(k):
                errs.append(f"{path}: the key {k!r} is not allowed")
            else:
                errs.extend(schema_errors(v, sub, f"{path}.{k}"))
        return errs
    raise ValueError(f"bad spec at {path}")


def decide(s):
    """One pull request's decision from one snapshot. Pure; never raises for a decision."""
    case, activation = [], []
    out = {"pr": None, "decision": "wait", "eligible_if_enabled": False, "case_reasons": case,
           "activation_reasons": activation, "evidence_basis": "none", "tuple": {}}
    errs = schema_errors(s)
    if errs:
        case.append(f"the snapshot fails its schema ({len(errs)} problem(s)): never guessed")
        case.extend(errs[:20])
        if isinstance(s, dict) and isinstance(s.get("pr"), dict) and type(s["pr"].get("number")) is int:
            out["pr"] = s["pr"]["number"]
        sys_errs = schema_errors(s.get("system") if isinstance(s, dict) else None, SYSTEM, "snapshot.system")
        activation.append("the snapshot fails its schema: no activation condition is read from it")
        if not sys_errs:
            _activation(s, out, activation)
        return out
    try:
        _decide(s, out, case)
    except (KeyError, TypeError, ValueError, AttributeError, IndexError) as e:
        out.update(decision="wait", eligible_if_enabled=False)
        case.append(f"the snapshot is malformed ({e.__class__.__name__}): never guessed")
    _activation(s, out, activation)
    if out["decision"] == "eligible" and not activation:
        out["decision"] = "would-merge"
    return out


def _decide(s, out, case):
    pr, main, ev = s["pr"], s["main"], s["evidence"]
    out["pr"] = pr["number"]
    M = main["sha"]
    out["tuple"] = {"repository_id": s["repository"]["id"], "pr": pr["number"], "generation": pr["generation"],
                    "head": pr["head_sha"], "base": M}
    refuse, manual, wait = [], [], []

    # -- scope
    files = pr["files"]
    if pr["base_ref"] != "main" or pr["state"] != "open" or pr["draft"] is not False:
        refuse.append("not an open, non-draft pull request against main")
    if pr["author_is_maintainer"] is not False:
        refuse.append("a maintainer's pull request: merged by hand")
    if len(files) != 1 or pr["changed_files"] != 1:
        refuse.append(f"not exactly one file ({len(files)} listed, {pr['changed_files']} counted)")
    f = files[0] if files else {"filename": "", "status": "", "sha": ""}
    m = PATH.match(f["filename"])
    if LEMMA.match(f["filename"]):
        refuse.append("a lemma statement: statements are merged by the maintainer (#160)")
    elif not m:
        refuse.append(f"not a proof or refutation file: {f['filename']!r}")
    elif f["status"] != "added":
        refuse.append(f"the file is {f['status']}, not added")
    if refuse:
        case.extend(refuse)
        out["decision"] = "refuse"
        return out
    kind, sid = ("proof" if m.group(1) == "Proofs" else "refutation"), m.group(2)
    out["tuple"].update(kind=kind, step=sid, path=f["filename"], blob=f["sha"])

    # -- identity and listings: positively known, or wait
    if pr["generation"] is None:
        wait.append("the pull request's lifecycle generation is unknown (no opened/reopened event was captured)")
    if pr["listing_complete"] is not True:
        wait.append("the files, commits or reviews were not read completely (a first page only)")
    if not pr["commits"] or pr["commits"][-1]["sha"] != pr["head_sha"]:
        wait.append("the head is not the last commit listed: the identity is contradictory")

    # -- the step, at the captured main M (main-controlled mapping; never a title)
    st = s["steps"].get(sid)
    if st is None:
        wait.append(f"{sid}'s state at {M[:7]} is unknown (not in the snapshot)")
    elif st["status"] in ("proved", "refuted") and st["statement_at_M"] is False:
        wait.append(f"{sid} is {st['status']} but has no statement at {M[:7]}: contradictory")
    elif st["statement_at_M"] is False:
        manual.append(f"{sid} has no statement at {M[:7]}")
    elif st["retired"] is True:
        manual.append(f"{sid} is retired")
    else:
        if st["status"] == "proved" and kind == "proof":
            manual.append(f"{sid} is already proved: a duplicate proof is closed by a person")
        if st["status"] == "refuted" and kind == "proof":
            manual.append(f"{sid} is refuted, and this is a proof: a dispute (triage holds both)")
        if st["status"] == "proved" and kind == "refutation":
            manual.append(f"{sid} is proved, and this is a refutation: a dispute (triage holds both)")
        if st["status"] == "refuted" and kind == "refutation":
            manual.append(f"{sid} is already refuted: a duplicate refutation is closed by a person")
        if st["status"] in ("pending", "unknown"):
            wait.append(f"{sid}'s status is {st['status']}: only a positively open step can qualify")
        if st["disputed"] is True:
            manual.append(f"{sid} is disputed")
        others = [o for o in s["other_results"] if o["step"] == sid and o["kind"] != kind and o["verified"] is True]
        if others:
            manual.append(f"a {others[0]['kind']} of {sid} is verified too (#{others[0]['pr']}): investigate, never a race")
    # -- human holds
    if any(r["state"] == "CHANGES_REQUESTED" for r in pr["effective_reviews"]):
        manual.append("a review requests changes")
    held = sorted(set(pr["labels"]) & set(HOLD_LABELS))
    if held:
        manual.append(f"held by label: {', '.join(held)}")
    # -- side effects
    issue = st["issue"] if st else None
    repo = s["repository"]["full_name"]
    body_closes = _closing(pr["body"], repo)
    if pr["closing_issues_complete"] is not True:
        wait.append("the effective closing issues (manual links included) could not be read completely")
    elif not {n for w, n in body_closes if w == "here"} <= set(pr["closing_issues"]):
        wait.append("the body closes an issue missing from the 'complete' closing list: contradictory")
    closes = {("here", n) for n in pr["closing_issues"]} | body_closes
    if issue is None:
        wait.append(f"{sid}'s issue is unknown (no main-controlled mapping)")
    elif closes != {("here", issue)}:
        manual.append(f"the issues it would close are {sorted(map(str, closes))}, not exactly {sid}'s issue #{issue}")
    keyed = [c["sha"][:7] for c in pr["commits"] if _closing(c["message"], repo)]
    if keyed:
        manual.append(f"a commit message carries a closing keyword ({', '.join(keyed)})")

    # -- claims: a complete replay, at a named watermark, observed and unexpired at captured_at
    cl, now = s["claims"], instant(s["captured_at"])
    seen, invariant = {}, []
    for step, hs in sorted(cl["holders"].items()):
        if len(hs) != len(set(hs)):
            invariant.append(f"{step} lists one holder twice")
        if len(hs) > 1:
            invariant.append(f"{step} has {len(hs)} holders (one step has at most one holder)")
        for h in set(hs):
            seen.setdefault(h, []).append(step)
    invariant += [f"account {h} holds {len(st_)} steps ({', '.join(st_)}; one account holds at most one)"
                  for h, st_ in sorted(seen.items()) if len(st_) > 1]
    if cl["complete"] is not True:
        wait.append("the claims replay is not known to be complete at its watermark")
    elif not cl["watermark"] or not cl["provenance"]:
        wait.append("the claims replay names no watermark or no provenance")
    elif cl["observed_at"] is None or cl["expires_at"] is None:
        wait.append("the claims replay has no observation time or expiry")
    elif invariant:
        wait.append("the claims replay breaks its invariants: contradictory (" + "; ".join(invariant[:5]) + ")")
    elif not instant(cl["observed_at"]) <= now:
        wait.append("the claims replay was observed after the snapshot was captured: contradictory")
    elif not now < instant(cl["expires_at"]) or not instant(cl["observed_at"]) < instant(cl["expires_at"]):
        wait.append(f"the claims replay expired at {cl['expires_at']}: stale")
    elif cl["holders"].get(sid) and cl["holders"][sid] != [pr["author_id"]]:
        wait.append(f"{sid} is claimed by another account")

    # -- evidence and its binding
    if ev is None:
        wait.append("no evidence record for this pull request")
    else:
        out["evidence_basis"] = ("synthetic" if ev["synthetic"] is True
                                 else ev.get("producer", "unknown"))
        want = {"repository_id": s["repository"]["id"], "pr_number": pr["number"], "pr_generation": pr["generation"],
                "head_sha": pr["head_sha"], "workflow_path": WORKFLOW}
        bad = [k for k, v in want.items() if ev[k] != v]
        if bad:
            wait.append(f"the evidence is not bound to this pull request ({', '.join(bad)} differ)")
        if ev["merge_parents"] != [ev["base_sha"], pr["head_sha"]]:
            wait.append("the evidence does not name a tested merge of the base and this head")
        if ev["workflow_blob"] != main["workflow_blob"]:
            wait.append("the tested workflow is not main's check.yml")
        if ev["proof_blob"] != f["sha"]:
            wait.append("the evidence tested other bytes of the file")
        jobs, attempt = ev["jobs"], ev["run_attempt"]
        if not all(j in jobs and jobs[j]["conclusion"] == "success" and jobs[j]["attempt"] == attempt
                   for j in EXPECTED_JOBS):
            wait.append("not every expected job succeeded in that one attempt (a partial or mixed rerun)")
        if ev["base_sha"] != M:
            wait.append(f"the evidence tested base {ev['base_sha'][:7]}, but main is {M[:7]}: new-base "
                        "evidence needs a new pull request event (a rerun keeps the old base)")

    case.extend(manual + wait)
    if manual:
        out["decision"] = "manual"
    elif wait:
        out["decision"] = "wait"
    else:
        out["decision"] = "eligible"
        out["eligible_if_enabled"] = True

    return out


def _activation(s, out, activation):
    """The system-wide conditions, reported for EVERY pull request, whatever its own decision.
    Called only on a system block that conforms to SYSTEM; every flag is compared by identity."""
    sysd = s["system"]
    if sysd["enabled"] is not True:
        activation.append("automatic merging is not enabled (automerge.yml is a forced dry run)")
    if sysd["kill_switch"] is not False:
        activation.append("the kill switch is on, or unknown")
    ev = s.get("evidence")
    trusted = (out["evidence_basis"] == "trusted-producer" and isinstance(ev, dict) and ev.get("synthetic") is False)
    if not trusted:
        activation.append(f"the evidence is {out['evidence_basis']}, not from the trusted evidence producer")
    if sysd["server_gate"] is not True:
        activation.append("no server-enforced current-base gate (protect-main: strict checks off)")
    if sysd["issue_mapping"] != "main-controlled":
        activation.append("no main-controlled mapping from step id to issue (titles are never used)")
    h = sysd["health"]
    if not (h is not None and h["state"] == "ok" and h["last_refresh"] == "succeeded"):
        activation.append("no health record in state ok with a succeeded last refresh")
