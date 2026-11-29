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
"""

import re

SCHEMA = "qpcp-automerge-snapshot/1"
STEP = re.compile(r"^S\d{3,6}$")
PATH = re.compile(r"^QPCP/(Proofs|Refutations)/(S\d{3,6})\.lean$")
LEMMA = re.compile(r"^QPCP/Lemmas/L\d{1,9}\.lean$")
HEX40 = re.compile(r"^[0-9a-f]{40}$")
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


def decide(s):
    """One pull request's decision from one snapshot. Pure; never raises for a decision."""
    case, activation = [], []
    out = {"pr": None, "decision": "wait", "eligible_if_enabled": False, "case_reasons": case,
           "activation_reasons": activation, "evidence_basis": "none", "tuple": {}}
    try:
        _decide(s, out, case, activation)
    except (KeyError, TypeError, ValueError, AttributeError) as e:
        out.update(decision="wait", eligible_if_enabled=False)
        case.append(f"the snapshot is malformed ({e.__class__.__name__}): never guessed")
    try:
        _activation(s, out, activation)
    except (KeyError, TypeError, ValueError, AttributeError) as e:
        activation.append(f"the system state is malformed ({e.__class__.__name__})")
    if out["decision"] == "eligible" and not activation:
        out["decision"] = "would-merge"
    return out


def _decide(s, out, case, activation):
    if s.get("schema") != SCHEMA:
        case.append("not a qpcp-automerge-snapshot/1")
        return out
    pr, main, ev = s["pr"], s["main"], s.get("evidence")
    out["pr"] = pr["number"]
    M = main["sha"]
    out["tuple"] = {"repository_id": s["repository"]["id"], "pr": pr["number"], "generation": pr["generation"],
                    "head": pr["head_sha"], "base": M}
    refuse, manual, wait = [], [], []

    # -- scope
    files = pr["files"]
    if pr["base_ref"] != "main" or pr["state"] != "open" or pr["draft"]:
        refuse.append("not an open, non-draft pull request against main")
    if pr.get("author_is_maintainer"):
        refuse.append("a maintainer's pull request: merged by hand")
    if len(files) != 1 or pr["changed_files"] != 1:
        refuse.append(f"not exactly one file ({len(files)} listed, {pr['changed_files']} counted)")
    f = files[0] if files else {"filename": "", "status": ""}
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

    # -- the step, at the captured main M (main-controlled mapping; never a title)
    st = s["steps"].get(sid)
    if st is None or not st.get("statement_at_M"):
        manual.append(f"{sid} has no statement at {M[:7]}")
    elif st.get("retired"):
        manual.append(f"{sid} is retired")
    else:
        if st["status"] == "proved" and kind == "proof":
            manual.append(f"{sid} is already proved: a duplicate proof is closed by a person")
        if st["status"] == "refuted" and kind == "proof":
            manual.append(f"{sid} is refuted, and this is a proof: a dispute (triage holds both)")
        if st["status"] == "proved" and kind == "refutation":
            manual.append(f"{sid} is proved, and this is a refutation: a dispute (triage holds both)")
        if st.get("disputed"):
            manual.append(f"{sid} is disputed")
        others = [o for o in s.get("other_results", []) if o["step"] == sid and o["kind"] != kind and o["verified"]]
        if others:
            manual.append(f"a {others[0]['kind']} of {sid} is verified too (#{others[0]['pr']}): investigate, never a race")
    # -- human holds
    if any(r["state"] == "CHANGES_REQUESTED" for r in pr["effective_reviews"]):
        manual.append("a review requests changes")
    held = sorted(set(pr["labels"]) & set(HOLD_LABELS))
    if held:
        manual.append(f"held by label: {', '.join(held)}")
    # -- side effects
    issue = st.get("issue") if st else None
    if pr.get("closing_issues_complete") is False:
        wait.append("the effective closing issues (manual links included) could not be read")
    repo = s["repository"]["full_name"]
    closes = {("here", n) for n in pr["closing_issues"]} | _closing(pr["body"], repo)
    if issue is None or closes != {("here", issue)}:
        manual.append(f"the issues it would close are {sorted(map(str, closes))}, not exactly {sid}'s issue #{issue}")
    keyed = [c["sha"][:7] for c in pr["commits"] if _closing(c["message"], repo)]
    if keyed:
        manual.append(f"a commit message carries a closing keyword ({', '.join(keyed)})")

    # -- claims: a complete replay, at a named watermark
    cl = s["claims"]
    if not cl.get("complete"):
        wait.append("the claims replay is not known to be complete at its watermark")
    elif cl.get("holders", {}).get(sid) and pr["author_id"] not in cl["holders"][sid]:
        wait.append(f"{sid} is claimed by another account")

    # -- evidence and its binding
    if ev is None:
        wait.append("no evidence record for this pull request")
    else:
        out["evidence_basis"] = "synthetic" if ev.get("synthetic") else ev.get("producer", "unknown")
        want = {"repository_id": s["repository"]["id"], "pr_number": pr["number"], "pr_generation": pr["generation"],
                "head_sha": pr["head_sha"], "workflow_path": WORKFLOW}
        bad = [k for k, v in want.items() if ev.get(k) != v]
        if bad:
            wait.append(f"the evidence is not bound to this pull request ({', '.join(bad)} differ)")
        if not (HEX40.match(str(ev.get("merge_sha"))) and ev.get("merge_parents") == [ev.get("base_sha"), pr["head_sha"]]
                and HEX40.match(str(ev.get("merge_tree")))):
            wait.append("the evidence does not name a tested merge of the base and this head")
        if ev.get("workflow_blob") != main["workflow_blob"]:
            wait.append("the tested workflow is not main's check.yml")
        if ev.get("proof_blob") != f["sha"]:
            wait.append("the evidence tested other bytes of the file")
        jobs = ev.get("jobs", {})
        attempt = ev.get("run_attempt")
        if not (isinstance(attempt, int) and attempt >= 1 and isinstance(ev.get("run_id"), int)):
            wait.append("the evidence names no run and attempt")
        elif not all(jobs.get(j, {}).get("conclusion") == "success" and jobs[j].get("attempt") == attempt
                     for j in EXPECTED_JOBS):
            wait.append("not every expected job succeeded in that one attempt (a partial or mixed rerun)")
        if ev.get("base_sha") != M:
            wait.append(f"the evidence tested base {str(ev.get('base_sha'))[:7]}, but main is {M[:7]}: new-base "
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
    """The system-wide conditions, reported for EVERY pull request, whatever its own decision."""
    sysd = s["system"]
    if not sysd.get("enabled"):
        activation.append("automatic merging is not enabled (automerge.yml is a forced dry run)")
    if sysd.get("kill_switch") is not False:
        activation.append("the kill switch is on, or unknown")
    if out["evidence_basis"] != "trusted-producer":
        activation.append(f"the evidence is {out['evidence_basis']}, not from the trusted evidence producer")
    if not sysd.get("server_gate"):
        activation.append("no server-enforced current-base gate (protect-main: strict checks off)")
    if sysd.get("issue_mapping") != "main-controlled":
        activation.append("no main-controlled mapping from step id to issue (titles are never used)")
    h = sysd.get("health")
    if not (isinstance(h, dict) and h.get("state") == "ok" and h.get("last_refresh") == "succeeded"):
        activation.append("no health record in state ok with a succeeded last refresh")
