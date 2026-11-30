#!/usr/bin/env python3
"""The automatic-merge decision model (scripts/automerge_model.py): read-only, never a merger.

    python3 -I tests/test_automerge_model.py

  1. Known cases (tests/automerge_cases/): #156, #187, #189 and #190, recorded read-only from the
     GitHub API, with every reconstructed field listed as synthetic. Each fixture states its
     expected decision and why, written from the recorded facts, not from the model's output.
  2. Adversarial cases (REVIEW-AUTOMERGE-PLAN item 8), each a change to #187's recorded snapshot
     with its own expected decision: the same head under another pull request number or
     generation, main moving after the evidence, holds, body and commit side effects, a partial
     or mixed rerun, a proof and a refutation of one step in both orders, settled steps,
     incomplete claims, out-of-scope files, a malformed snapshot.
  3. Not vacuous: some cases are eligible and many are not; every non-eligible case gives a
     reason; and NOTHING is "would-merge" today, because every activation condition fails
     (merging not enabled, no trusted evidence producer, no server-enforced current-base gate,
     no health record, no main-controlled issue mapping). Turning one on alone changes nothing.
  4. Statically: the model reads nothing and writes nothing (no network, file, process or
     GitHub call), and automerge.yml is still a forced dry run with read-only permissions.
  5. Review 195's probes (M1, M2): each reproduced counterexample now waits, or is never
     would-merge.
  6. Directed malformed and unknown-state cases (M1, M2), one field at a time, each MISSING,
     WRONG-TYPED and CONTRADICTORY where that form exists, applied to a hypothetical
     everything-on snapshot that is would-merge: identity, generation, listings, the claims
     watermark, observation time and expiry (stale cases included), step status and issue,
     closing-issue completeness, and every activation and evidence flag and integer. A case
     field must make it "wait"; an activation or evidence field must stop "would-merge". Each case
     is kept as a permanent fixture in tests/automerge_cases/malformed/ (written once with
     --write-fixtures, never rewritten): every fixture file is checked, and every table entry
     must have its fixture, byte-identical to the mutation.
  7. The shadow's snapshot conforms to the schema, waits, and its output says it reads first
     pages only and is not a complete view.
"""

import copy
import importlib.util
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
fails = 0


def check(desc, okay, detail=""):
    global fails
    fails += not okay
    print(f"  {'ok  ' if okay else 'FAIL'}  {desc}" + ("" if okay else f": {str(detail)[:600]}"))


spec = importlib.util.spec_from_file_location("automerge_model", ROOT / "scripts" / "automerge_model.py")
model = importlib.util.module_from_spec(spec)
spec.loader.exec_module(model)
CASES = {p.stem: model.loads_strict(p.read_text()) for p in sorted((ROOT / "tests" / "automerge_cases").glob("*.json"))}


def test_known():
    check("1. the four known cases are recorded", sorted(CASES) == ["156", "187", "189", "190"], sorted(CASES))
    for n, c in CASES.items():
        d = model.decide(c["snapshot"])
        check(f"1. #{n}: {c['expect']['decision']} ({c['expect']['why'][:90]}...)",
              d["decision"] == c["expect"]["decision"] and (d["decision"] == "eligible") == d["eligible_if_enabled"],
              (d["decision"], d["case_reasons"]))
        check(f"1. #{n}: synthetic fields are listed, and the evidence basis says so",
              c["synthetic"] and d["evidence_basis"] == "synthetic", d["evidence_basis"])
    d = model.decide(CASES["190"]["snapshot"])
    check("1. #190 waits for the stale base, a known disagreement with the hand merge, with its reason",
          any("new pull request event" in r for r in d["case_reasons"]), d["case_reasons"])


def mutate(f):
    s = copy.deepcopy(CASES["187"]["snapshot"])
    f(s)
    return s


def other_head(s):
    s["pr"]["number"] = 999


def reopened(s):
    s["pr"]["generation"] = "reopened:2026-11-29T09:00:00Z"


def main_moves(s):
    s["main"]["sha"] = "1" * 40


def changes_requested(s):
    s["pr"]["effective_reviews"] = [{"user": "reviewer", "state": "CHANGES_REQUESTED"}]


def label(name):
    return lambda s: s["pr"]["labels"].append(name)


def body(text):
    def f(s):
        s["pr"]["body"] = text
    return f


def linked(nums):
    def f(s):
        s["pr"]["closing_issues"] = nums
    return f


def commit_keyword(s):
    s["pr"]["commits"].append({"sha": "2" * 40, "message": "Prove S031\n\nFixes #5"})


def partial_rerun(s):
    s["evidence"]["run_attempt"] = 2
    s["evidence"]["jobs"]["check"]["attempt"] = 2          # the aggregate rerun; "pull request" from attempt 1


def failed_job(s):
    s["evidence"]["jobs"]["pull request"]["conclusion"] = "failure"


def refutation_verified_too(s):
    s["other_results"] = [{"pr": 998, "step": "S031", "kind": "refutation", "verified": True}]


def as_refutation_with_proof(s):
    s["pr"]["files"][0]["filename"] = "QPCP/Refutations/S031.lean"
    s["other_results"] = [{"pr": 997, "step": "S031", "kind": "proof", "verified": True}]


def status(v):
    def f(s):
        s["steps"]["S031"]["status"] = v
    return f


def refutation_of(v):
    def f(s):
        s["pr"]["files"][0]["filename"] = "QPCP/Refutations/S031.lean"
        s["steps"]["S031"]["status"] = v
    return f


def claims_incomplete(s):
    s["claims"]["complete"] = False


def claimed_by_other(s):
    s["claims"]["holders"] = {"S031": ["12345"]}


def claimed_by_author(s):
    s["claims"]["holders"] = {"S031": [s["pr"]["author_id"]]}


def two_files(s):
    s["pr"]["files"].append({"filename": "README.md", "status": "modified", "sha": "3" * 40})
    s["pr"]["changed_files"] = 2


def lemma(s):
    s["pr"]["files"][0]["filename"] = "QPCP/Lemmas/L5.lean"


def modified(s):
    s["pr"]["files"][0]["status"] = "modified"


def maintainer(s):
    s["pr"]["author_is_maintainer"] = True


def workflow_changed(s):
    s["evidence"]["workflow_blob"] = "4" * 40


def other_bytes(s):
    s["evidence"]["proof_blob"] = "5" * 40


def no_evidence(s):
    s["evidence"] = None


def bad_merge(s):
    s["evidence"]["merge_parents"] = [s["evidence"]["base_sha"]]


def retired(s):
    s["steps"]["S031"]["retired"] = True


def no_statement(s):
    s["steps"]["S031"]["statement_at_M"] = False


def disputed_step(s):
    s["steps"]["S031"]["disputed"] = True


def draft(s):
    s["pr"]["draft"] = True


def malformed(s):
    del s["pr"]["files"]


ADVERSARIAL = [
    ("the same head under another pull request number", other_head, "wait"),
    ("a close and reopen: another generation, evidence from the old one", reopened, "wait"),
    ("main moves after the evidence (and after a final read)", main_moves, "wait"),
    ("a review requests changes", changes_requested, "manual"),
    ("a disputed label", label("disputed"), "manual"),
    ("a needs-maintainer label", label("needs-maintainer"), "manual"),
    ("an unrelated label only", label("good first issue"), "eligible"),
    ("the body closes an unrelated issue", body("Closes #5"), "manual"),
    ("the body closes the step's issue and another", body("Closes #62\nFixes #5"), "manual"),
    ("the body was edited to close nothing (a late edit seen at the read)",
     lambda s: (body("A proof.")(s), linked([])(s)), "manual"),
    ("a manually linked closing issue as well", linked([62, 7]), "manual"),
    ("the body closes another issue by URL", body("Closes #62\nFixes https://github.com/nareshgoud274/qpcp-proofs/issues/5"), "manual"),
    ("the body closes the step's issue by URL only", body("Closes https://github.com/nareshgoud274/qpcp-proofs/issues/62"), "eligible"),
    ("the body names #62 of another repository", body("Closes other/repo#62"), "manual"),
    ("a commit message closes an issue by URL", lambda s: s["pr"]["commits"].append(
        {"sha": "6" * 40, "message": "Resolves https://github.com/x/y/issues/1"}), "manual"),
    ("a commit message carries a closing keyword", commit_keyword, "manual"),
    ("a partial rerun mixing attempts", partial_rerun, "wait"),
    ("an expected job failed", failed_job, "wait"),
    ("a proof, while a refutation of the same step is verified", refutation_verified_too, "manual"),
    ("a refutation, while a proof of the same step is verified (the other order)", as_refutation_with_proof, "manual"),
    ("a duplicate proof of a proved step", status("proved"), "manual"),
    ("a proof of a refuted step", status("refuted"), "manual"),
    ("a refutation of a proved step", refutation_of("proved"), "manual"),
    ("a refutation of an open step", refutation_of("open"), "eligible"),
    ("the claims replay is not known to be complete (stale agreeing claims)", claims_incomplete, "wait"),
    ("claimed by another account", claimed_by_other, "wait"),
    ("claimed by its own author", claimed_by_author, "eligible"),
    ("two files", two_files, "refuse"),
    ("a lemma statement", lemma, "refuse"),
    ("a modified, not added, file", modified, "refuse"),
    ("a maintainer's pull request", maintainer, "refuse"),
    ("a draft", draft, "refuse"),
    ("the tested workflow is not main's", workflow_changed, "wait"),
    ("the evidence tested other bytes", other_bytes, "wait"),
    ("no evidence at all", no_evidence, "wait"),
    ("the evidence names no merge of base and head", bad_merge, "wait"),
    ("a retired step", retired, "manual"),
    ("no statement at main", no_statement, "manual"),
    ("a disputed step", disputed_step, "manual"),
    ("a malformed snapshot", malformed, "wait"),
    ("the closing references could not all be read", lambda s: s["pr"].update(closing_issues_complete=False), "wait"),
]


def test_adversarial():
    for name, f, want in ADVERSARIAL:
        d = model.decide(mutate(f))
        ok = d["decision"] == want and (want == "eligible") == d["eligible_if_enabled"] \
            and (want == "eligible" or bool(d["case_reasons"]))
        check(f"2. {name}: {want}", ok, (d["decision"], d["case_reasons"]))


def test_not_vacuous():
    all_d = [model.decide(c["snapshot"]) for c in CASES.values()] + [model.decide(mutate(f)) for _, f, _ in ADVERSARIAL]
    pos = sum(d["eligible_if_enabled"] for d in all_d)
    check(f"3. not vacuous: {pos} eligible-if-enabled cases, {len(all_d) - pos} not", pos >= 4 and len(all_d) - pos >= 25)
    check("3. nothing is would-merge today: every case has activation reasons",
          all(d["decision"] != "would-merge" and d["activation_reasons"] for d in all_d), [d["decision"] for d in all_d])
    s = copy.deepcopy(CASES["187"]["snapshot"])
    reasons = model.decide(s)["activation_reasons"]
    check("3. today's activation reasons: not enabled, synthetic evidence, no server gate, no health record, no "
          "main-controlled issue mapping", len(reasons) == 5, reasons)
    for flip in ("enabled", "server_gate"):
        t = copy.deepcopy(s)
        t["system"][flip] = True
        check(f"3. turning on '{flip}' alone still gives no would-merge", model.decide(t)["decision"] != "would-merge")
    t = copy.deepcopy(s)
    t["system"].update(enabled=True, kill_switch=False, server_gate=True, issue_mapping="main-controlled",
                       health={"state": "ok", "last_refresh": "succeeded"})
    t["evidence"]["synthetic"] = False
    t["evidence"]["producer"] = "trusted-producer"
    check("3. only with EVERY activation condition (a hypothetical future) is an eligible case would-merge",
          model.decide(t)["decision"] == "would-merge", model.decide(t))
    t["system"]["kill_switch"] = None
    check("3. ... and an unknown kill switch stops it", model.decide(t)["decision"] == "eligible")


def test_static():
    src = (ROOT / "scripts" / "automerge_model.py").read_text()
    code = "\n".join(l for l in src.split('"""', 2)[2].splitlines())
    check("4. the model imports only datetime, json, math and re: no network, file, process or GitHub access",
          sorted(a or b for a, b in re.findall(r"^import (\w+)|^from (\w+)", code, re.M))
          == ["datetime", "json", "math", "re"]
          and not re.search(r"open\(|urllib|subprocess|\brequests\.|\bos\.|socket", code), "")
    wf = (ROOT / ".github" / "workflows" / "automerge.yml").read_text()
    perms = re.search(r"(?m)^permissions:\n((?:  .*\n)+)", wf).group(1)
    check("4. automerge.yml: permissions all read", all(l.strip().endswith(": read") for l in perms.strip().splitlines()), perms)
    runs = re.findall(r"run: (python3 scripts/automerge\.py[^\n]*)", wf)
    check("4. automerge.yml: the sweep is a forced dry run, and the dispatch step is disabled",
          runs and all("--dry-run" in r for r in runs) and "if: false" in wf, runs)
    check("4. automerge.yml: the shadow report runs read-only", "python3 scripts/automerge_shadow.py" in wf)


ALL_ON = None


def all_on():
    """#187 with every activation condition on: a hypothetical future in which it is would-merge."""
    t = copy.deepcopy(CASES["187"]["snapshot"])
    t["system"] = {"enabled": True, "kill_switch": False, "server_gate": True, "issue_mapping": "main-controlled",
                   "health": {"state": "ok", "last_refresh": "succeeded"}}
    t["evidence"]["synthetic"] = False
    t["evidence"]["producer"] = "trusted-producer"
    return t


def test_review_probes():
    base = CASES["187"]["snapshot"]

    def run(f):
        s = copy.deepcopy(base)
        f(s)
        return model.decide(s)

    def gen_null(s):
        s["pr"]["generation"] = None
        s["evidence"]["pr_generation"] = None

    for name, f in [("missing lifecycle identities that agree (both null)", gen_null),
                    ("claims complete with no watermark",
                     lambda s: s["claims"].update(complete=True, watermark=None, holders={})),
                    ("an unknown settled-step status", lambda s: s["steps"]["S031"].update(status="unknown")),
                    ("closing-link completeness omitted", lambda s: s["pr"].pop("closing_issues_complete"))]:
        d = run(f)
        check(f"5. M1 probe, {name}: wait, with a reason", d["decision"] == "wait" and not d["eligible_if_enabled"]
              and d["case_reasons"], (d["decision"], d["case_reasons"]))

    def strings(s):
        s["system"] = {"enabled": "false", "kill_switch": False, "server_gate": "false",
                       "issue_mapping": "main-controlled", "health": {"state": "ok", "last_refresh": "succeeded"}}
        s["evidence"]["synthetic"] = False
        s["evidence"]["producer"] = "trusted-producer"
    d = run(strings)
    check("5. M2 probe, the strings \"false\" as enabled and server_gate: never would-merge",
          d["decision"] != "would-merge" and d["activation_reasons"], d)


def _set(path, value):
    def f(s):
        *parent, last = path
        o = s
        for k in parent:
            o = o[k]
        o[last] = value
    return f


def _del(path):
    def f(s):
        *parent, last = path
        o = s
        for k in parent:
            o = o[k]
        del o[last]
    return f


def _both(*fs):
    def f(s):
        for g in fs:
            g(s)
    return f


P, E, C, Y, ST = ("pr",), ("evidence",), ("claims",), ("system",), ("steps", "S031")
W = "wait"          # a case field: the decision must be wait
N = "no-merge"      # an activation or evidence field: never would-merge, with an activation reason
MALFORMED = [
    # identity
    ("repository.id", "missing", _del(("repository", "id")), W),
    ("repository.id", "wrong-typed", _set(("repository", "id"), "1469443592"), W),
    ("repository.id", "wrong-typed (a boolean)", _set(("repository", "id"), True), W),
    ("repository.id", "contradictory", _set(E + ("repository_id",), 1), W),
    ("pr.number", "missing", _del(P + ("number",)), W),
    ("pr.number", "wrong-typed (a boolean)", _set(P + ("number",), True), W),
    ("pr.number", "out of range", _set(P + ("number",), 0), W),
    ("pr.number", "contradictory", _set(E + ("pr_number",), 186), W),
    ("pr.head_sha", "missing", _del(P + ("head_sha",)), W),
    ("pr.head_sha", "wrong-typed (short)", _set(P + ("head_sha",), "0fb8291"), W),
    ("pr.head_sha", "contradictory (not the last commit)", _set(P + ("commits",), [{"sha": "7" * 40, "message": "x"}]), W),
    ("pr.head_sha", "contradictory (evidence)", _set(E + ("head_sha",), "8" * 40), W),
    ("pr.listing_complete", "missing", _del(P + ("listing_complete",)), W),
    ("pr.listing_complete", "wrong-typed", _set(P + ("listing_complete",), "true"), W),
    ("pr.listing_complete", "unknown (false)", _set(P + ("listing_complete",), False), W),
    # generation
    ("pr.generation", "missing", _del(P + ("generation",)), W),
    ("pr.generation", "unknown (null)", _set(P + ("generation",), None), W),
    ("pr.generation", "unknown in both (null, null)", _both(_set(P + ("generation",), None),
                                                          _set(E + ("pr_generation",), None)), W),
    ("pr.generation", "wrong-typed", _set(P + ("generation",), 1), W),
    ("pr.generation", "wrong form", _set(P + ("generation",), "synchronize:x"), W),
    ("pr.generation", "contradictory", _set(E + ("pr_generation",), "reopened:2026-11-29T09:00:00Z"), W),
    ("evidence.pr_generation", "missing", _del(E + ("pr_generation",)), W),
    # the claims watermark, observation time and expiry
    ("claims.complete", "missing", _del(C + ("complete",)), W),
    ("claims.complete", "wrong-typed (a string)", _set(C + ("complete",), "true"), W),
    ("claims.complete", "wrong-typed (1)", _set(C + ("complete",), 1), W),
    ("claims.watermark", "missing", _del(C + ("watermark",)), W),
    ("claims.watermark", "unknown (null)", _set(C + ("watermark",), None), W),
    ("claims.watermark", "empty", _set(C + ("watermark",), ""), W),
    ("claims.watermark", "wrong-typed", _set(C + ("watermark",), 5), W),
    ("claims.provenance", "missing", _del(C + ("provenance",)), W),
    ("claims.provenance", "unknown (null)", _set(C + ("provenance",), None), W),
    ("claims.observed_at", "missing", _del(C + ("observed_at",)), W),
    ("claims.observed_at", "unknown (null)", _set(C + ("observed_at",), None), W),
    ("claims.observed_at", "wrong form", _set(C + ("observed_at",), "2026-11-29 08:30"), W),
    ("claims.observed_at", "contradictory (after captured_at)", _set(C + ("observed_at",), "2026-11-29T09:00:00Z"), W),
    ("claims.expires_at", "unknown (null)", _set(C + ("expires_at",), None), W),
    ("claims.expires_at", "stale (expired before captured_at)", _set(C + ("expires_at",), "2026-11-29T08:30:00Z"), W),
    ("claims.expires_at", "stale (expires exactly at captured_at)", _set(C + ("expires_at",), "2026-11-29T08:30:59Z"), W),
    ("claims.holders", "wrong-typed", _set(C + ("holders",), {"S031": "84180901"}), W),
    ("captured_at", "missing", _del(("captured_at",)), W),
    ("captured_at", "wrong form", _set(("captured_at",), 1764405059), W),
    # step status and issue
    ("steps.S031", "missing", _del(ST), W),
    ("steps.S031.status", "missing", _del(ST + ("status",)), W),
    ("steps.S031.status", "unknown", _set(ST + ("status",), "unknown"), W),
    ("steps.S031.status", "pending", _set(ST + ("status",), "pending"), W),
    ("steps.S031.status", "wrong-typed (null)", _set(ST + ("status",), None), W),
    ("steps.S031.status", "not an allowed value", _set(ST + ("status",), "Open"), W),
    ("steps.S031.status", "contradictory (proved, no statement at M)",
     _both(_set(ST + ("status",), "proved"), _set(ST + ("statement_at_M",), False)), W),
    ("steps.S031.statement_at_M", "wrong-typed", _set(ST + ("statement_at_M",), 1), W),
    ("steps.S031.disputed", "wrong-typed", _set(ST + ("disputed",), "false"), W),
    ("steps.S031.retired", "missing", _del(ST + ("retired",)), W),
    ("steps.S031.issue", "unknown (null)", _set(ST + ("issue",), None), W),
    ("steps.S031.issue", "wrong-typed", _set(ST + ("issue",), "62"), W),
    # closing-issue completeness
    ("pr.closing_issues_complete", "missing", _del(P + ("closing_issues_complete",)), W),
    ("pr.closing_issues_complete", "unknown (false)", _set(P + ("closing_issues_complete",), False), W),
    ("pr.closing_issues_complete", "wrong-typed (a string)", _set(P + ("closing_issues_complete",), "true"), W),
    ("pr.closing_issues_complete", "wrong-typed (1)", _set(P + ("closing_issues_complete",), 1), W),
    ("pr.closing_issues_complete", "contradictory (the body closes #62, the complete list is empty)",
     _set(P + ("closing_issues",), []), W),
    ("pr.closing_issues", "wrong-typed", _set(P + ("closing_issues",), ["62"]), W),
    # other case fields, strictly typed
    ("pr.draft", "wrong-typed", _set(P + ("draft",), 0), W),
    ("pr.author_is_maintainer", "wrong-typed", _set(P + ("author_is_maintainer",), "false"), W),
    ("pr.changed_files", "wrong-typed (a boolean)", _set(P + ("changed_files",), True), W),
    ("other_results[0].verified", "wrong-typed", _set(("other_results",),
                                                     [{"pr": 998, "step": "S031", "kind": "refutation", "verified": "no"}]), W),
    ("snapshot", "an unknown top-level key", _set(("note",), "x"), W),
    ("pr", "an unknown key", _set(P + ("auto_merge",), True), W),
    ("schema", "the old schema id", _set(("schema",), "qpcp-automerge-snapshot/1"), W),
    # activation flags (M2): strict booleans
    ("system.enabled", "missing", _del(Y + ("enabled",)), N),
    ("system.enabled", "wrong-typed (\"true\")", _set(Y + ("enabled",), "true"), N),
    ("system.enabled", "wrong-typed (\"false\")", _set(Y + ("enabled",), "false"), N),
    ("system.enabled", "wrong-typed (1)", _set(Y + ("enabled",), 1), N),
    ("system.enabled", "off (false)", _set(Y + ("enabled",), False), N),
    ("system.kill_switch", "missing", _del(Y + ("kill_switch",)), N),
    ("system.kill_switch", "unknown (null)", _set(Y + ("kill_switch",), None), N),
    ("system.kill_switch", "wrong-typed (0)", _set(Y + ("kill_switch",), 0), N),
    ("system.kill_switch", "wrong-typed (\"false\")", _set(Y + ("kill_switch",), "false"), N),
    ("system.kill_switch", "on (true)", _set(Y + ("kill_switch",), True), N),
    ("system.server_gate", "wrong-typed (\"true\")", _set(Y + ("server_gate",), "true"), N),
    ("system.server_gate", "wrong-typed (1)", _set(Y + ("server_gate",), 1), N),
    ("system.server_gate", "missing", _del(Y + ("server_gate",)), N),
    ("system.issue_mapping", "wrong-typed", _set(Y + ("issue_mapping",), True), N),
    ("system.issue_mapping", "unknown (null)", _set(Y + ("issue_mapping",), None), N),
    ("system.health", "wrong-typed (a string)", _set(Y + ("health",), "ok"), N),
    ("system.health", "unknown (null)", _set(Y + ("health",), None), N),
    ("system.health.last_refresh", "missing", _del(Y + ("health", "last_refresh")), N),
    ("system.health.state", "not ok", _set(Y + ("health", "state"), "ambiguous send"), N),
    ("system", "an unknown key", _set(Y + ("force",), True), N),
    # evidence fields (M2): strict booleans and validated integers
    ("evidence.synthetic", "missing", _del(E + ("synthetic",)), N),
    ("evidence.synthetic", "wrong-typed (\"false\")", _set(E + ("synthetic",), "false"), N),
    ("evidence.synthetic", "wrong-typed (0)", _set(E + ("synthetic",), 0), N),
    ("evidence.synthetic", "contradictory (synthetic, from the trusted producer)", _set(E + ("synthetic",), True), N),
    ("evidence.producer", "missing", _del(E + ("producer",)), N),
    ("evidence.producer", "wrong-typed", _set(E + ("producer",), 1), N),
    ("evidence.run_id", "missing", _del(E + ("run_id",)), N),
    ("evidence.run_id", "wrong-typed (a boolean)", _set(E + ("run_id",), True), N),
    ("evidence.run_id", "wrong-typed (a string)", _set(E + ("run_id",), "46242222792"), N),
    ("evidence.run_id", "out of range (0)", _set(E + ("run_id",), 0), N),
    ("evidence.run_id", "out of range (negative)", _set(E + ("run_id",), -1), N),
    ("evidence.run_attempt", "wrong-typed (a boolean)", _set(E + ("run_attempt",), True), N),
    ("evidence.run_attempt", "wrong-typed (a float)", _set(E + ("run_attempt",), 1.0), N),
    ("evidence.run_attempt", "out of range (0)", _set(E + ("run_attempt",), 0), N),
    ("evidence.run_attempt", "contradictory (the jobs ran in attempt 1)", _set(E + ("run_attempt",), 2), W),
    ("evidence.jobs.check.attempt", "wrong-typed (a string)", _set(E + ("jobs", "check", "attempt"), "1"), N),
    ("evidence.jobs.check.attempt", "wrong-typed (a boolean)", _set(E + ("jobs", "check", "attempt"), True), N),
    ("evidence.jobs.check", "missing", _del(E + ("jobs", "check")), W),
    ("evidence.merge_sha", "wrong-typed", _set(E + ("merge_sha",), None), N),
    ("evidence.merge_parents", "wrong-typed", _set(E + ("merge_parents",), "94a965a 0fb8291"), N),
    ("evidence", "an unknown key", _set(E + ("verified",), True), N),
]

MALFORMED_DIR = ROOT / "tests" / "automerge_cases" / "malformed"


def _slug(field, form):
    return re.sub(r"[^a-z0-9]+", "-", f"{field} {form}".lower()).strip("-")[:90]


def _fixture(field, form, f, want):
    s = all_on()
    f(s)
    return {"field": field, "form": form, "expect": want, "base": "#187 with every activation condition on",
            "snapshot": s}


def write_fixtures():
    MALFORMED_DIR.mkdir(exist_ok=True)
    made = 0
    for i, (field, form, f, want) in enumerate(MALFORMED):
        p = MALFORMED_DIR / f"{_slug(field, form)}.json"
        if not p.exists():                      # permanent: never rewritten once recorded
            p.write_text(json.dumps(_fixture(field, form, f, want), indent=1, sort_keys=True) + "\n")
            made += 1
    print(f"{made} new fixture(s) in {MALFORMED_DIR.relative_to(ROOT)}")


def _judge(d, want):
    if want == W:
        return d["decision"] == "wait" and not d["eligible_if_enabled"] and bool(d["case_reasons"])
    return d["decision"] != "would-merge" and bool(d["activation_reasons"])


def test_malformed():
    d = model.decide(all_on())
    check("6. the everything-on base is would-merge (so each case below is a real counterexample)",
          d["decision"] == "would-merge", d)
    check("6. the everything-on base conforms to the schema", model.schema_errors(all_on()) == [],
          model.schema_errors(all_on()))
    for field, form, f, want in MALFORMED:
        p = MALFORMED_DIR / f"{_slug(field, form)}.json"
        rec = json.loads(p.read_text()) if p.exists() else None
        check(f"6. {field}, {form}: fixture kept, identical to the mutation",
              rec == _fixture(field, form, f, want), p.name)
    files = sorted(MALFORMED_DIR.glob("*.json"))
    check(f"6. {len(files)} permanent fixtures, at least one per table entry",
          len(files) >= len(MALFORMED) and len({_slug(a, b) for a, b, _, _ in MALFORMED}) == len(MALFORMED),
          (len(files), len(MALFORMED)))
    for p in files:
        rec = json.loads(p.read_text())
        d = model.decide(rec["snapshot"])
        check(f"6. fixture {p.stem}: {rec['expect']}", _judge(d, rec["expect"]),
              (d["decision"], d["case_reasons"][:3], d["activation_reasons"][:3]))


def test_shadow():
    spec = importlib.util.spec_from_file_location("automerge_shadow", ROOT / "scripts" / "automerge_shadow.py")
    sh = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sh)
    rec = CASES["187"]["recorded"]
    repo = "nareshgoud274/qpcp-proofs"
    responses = {
        f"/repos/{repo}/pulls/187": {"state": "open", "draft": False, "changed_files": 1, "body": "Closes #62\n",
                                     "labels": [], "author_association": "NONE", "user": {"id": 84180901},
                                     "base": {"ref": "main", "sha": rec["base_sha_at_merge_time_of_api"],
                                              "repo": {"id": 1469443592, "full_name": repo}},
                                     "head": {"sha": rec["head_sha"], "ref": "prove-S031",
                                              "repo": {"full_name": "ApoorvaKatragadda/qpcp-proofs"}}},
        f"/repos/{repo}/pulls/187/files?per_page=100": rec["files"],
        f"/repos/{repo}/pulls/187/commits?per_page=100": [{"sha": rec["head_sha"], "commit": {"message": "Prove S031"}}],
        f"/repos/{repo}/pulls/187/reviews?per_page=100": [],
        f"/repos/{repo}/contents/.github/workflows/check.yml?ref={'a' * 40}": {"sha": "b" * 40},
    }
    real = sh.get
    sh.get = lambda path, token: responses[path]
    try:
        snap = sh.snapshot(repo, 187, "t", "a" * 40, [{"id": "S031"}], "def S031 : Prop", {"steps": [
            {"id": "S031", "status": "open"}]}, "2026-11-30T00:00:00Z")
    finally:
        sh.get = real
    check("7. the shadow's snapshot conforms to the schema", model.schema_errors(snap) == [], model.schema_errors(snap))
    d = model.decide(snap)
    check("7. ... and waits, with the unknown generation, claims and evidence among its reasons",
          d["decision"] == "wait" and any("generation is unknown" in r for r in d["case_reasons"])
          and any("claims" in r for r in d["case_reasons"]), d["case_reasons"])
    check("7. a full first page of files is not a complete listing",
          "len(x) < PAGE" in (ROOT / "scripts" / "automerge_shadow.py").read_text())
    src = (ROOT / "scripts" / "automerge_shadow.py").read_text()
    check("7. the shadow's output says it reads first pages only and is not a complete view",
          "first pages only, not a complete view" in sh.LIMITS and "print(f\"Shadow report, read-only: {LIMITS}.\")" in src
          and '"complete_view": False' in src)


# ---------------------------------------------------------------- review 195-R2: M3, M4, M5, strict JSON
R2 = ROOT / "tests" / "automerge_cases" / "review195-r2"


def _r2_snapshots():
    """Each reproducing case as (name, snapshot, expected decision). Built from #187's recorded case."""
    b = CASES["187"]["snapshot"]
    a = b["pr"]["author_id"]

    def m(f):
        t = copy.deepcopy(b)
        f(t)
        return t

    def holders(h):
        return lambda t: t["claims"].update(holders=h)

    def settled(path, status_):
        def f(t):
            t["pr"]["files"][0]["filename"] = f"QPCP/{path}/S031.lean"
            t["steps"]["S031"]["status"] = status_
        return f
    out = [
        ("m3-author-and-another-holder", m(holders({"S031": [a, "999999"]})), "wait"),
        ("m3-another-and-author-holder", m(holders({"S031": ["999999", a]})), "wait"),
        ("m3-author-listed-twice", m(holders({"S031": [a, a]})), "wait"),
        ("m3-author-holds-two-steps", m(holders({"S031": [a], "S050": [a]})), "wait"),
        ("m3-another-account-holds-two-other-steps", m(holders({"S050": ["999999"], "S051": ["999999"]})), "wait"),
        ("m3-control-author-sole-holder-others-elsewhere", m(holders({"S031": [a], "S050": ["999999"]})), "eligible"),
        ("m4-proof-of-proved", m(settled("Proofs", "proved")), "manual"),
        ("m4-proof-of-refuted", m(settled("Proofs", "refuted")), "manual"),
        ("m4-refutation-of-proved", m(settled("Refutations", "proved")), "manual"),
        ("m4-refutation-of-refuted", m(settled("Refutations", "refuted")), "manual"),
        ("m5-impossible-expiry", m(lambda t: t["claims"].update(expires_at="9999-99-99T99:99:99Z")), "wait"),
        ("m5-february-30-expiry", m(lambda t: t["claims"].update(expires_at="2026-02-30T00:00:00Z")), "wait"),
        ("m5-month-13-observation", m(lambda t: t["claims"].update(observed_at="2026-13-01T00:00:00Z")), "wait"),
        ("m5-hour-24-capture", m(lambda t: t.update(captured_at="2026-11-29T24:00:00Z")), "wait"),
        ("m5-control-real-times", m(lambda t: None), "eligible"),
    ]
    return out


def _r2_texts():
    """Serialized cases for the real parser: (name, text, expected decision)."""
    text = json.dumps(CASES["187"]["snapshot"], indent=1, sort_keys=True)
    one = '"listing_complete": true'
    assert text.count(one) == 1
    num = '"number": %d' % CASES["187"]["snapshot"]["pr"]["number"]
    assert text.count(num) == 1
    return [
        ("json-duplicate-key-false-then-true", text.replace(one, '"listing_complete": false, ' + one), "wait"),
        ("json-nan-number", text.replace(num, '"number": NaN'), "wait"),
        ("json-infinity-number", text.replace(num, '"number": Infinity'), "wait"),
        ("json-negative-infinity-number", text.replace(num, '"number": -Infinity'), "wait"),
        ("json-overflow-to-infinity", text.replace(num, '"number": 1e999'), "wait"),
        ("json-control-strict-valid", text, "eligible"),
    ]


def write_r2_fixtures():
    R2.mkdir(parents=True, exist_ok=True)
    for name, snap, want in _r2_snapshots():
        p = R2 / f"{name}.json"
        if not p.exists():
            p.write_text(json.dumps({"expect": want, "snapshot": snap}, indent=1, sort_keys=True) + "\n")
    for name, text, want in _r2_texts():
        p = R2 / f"{name}.txt"
        if not p.exists():
            p.write_text(f"expect: {want}\n" + text + "\n")


def test_review_r2():
    """Review 195-R2's reproducers, kept as permanent fixtures (written once; each must still match its
    generator, so a fixture can neither drift nor be edited into passing)."""
    snaps, texts = _r2_snapshots(), _r2_texts()
    check("8. every review 195-R2 case has its permanent fixture, and no other fixture exists",
          sorted(p.name for p in R2.iterdir()) ==
          sorted([f"{n}.json" for n, _, _ in snaps] + [f"{n}.txt" for n, _, _ in texts]),
          sorted(p.name for p in R2.iterdir()))
    for name, snap, want in snaps:
        rec = model.loads_strict((R2 / f"{name}.json").read_text())
        d = model.decide(rec["snapshot"])
        check(f"8. {name}: {want}", rec == {"expect": want, "snapshot": snap} and d["decision"] == want
              and d["eligible_if_enabled"] == (want == "eligible"), (d["decision"], d["case_reasons"][:3]))
    for name, text, want in texts:
        raw = (R2 / f"{name}.txt").read_text()
        d = model.decide_json(raw.split("\n", 1)[1])
        check(f"8. {name}: {want} at the parser", raw == f"expect: {want}\n{text}\n" and d["decision"] == want
              and d["eligible_if_enabled"] == (want == "eligible"), (d["decision"], d["case_reasons"][:2]))
    # The defects, shown on the plain parser and the old comparisons (why the strict path is needed)
    dup = texts[0][1]
    check("8. the plain json parser silently keeps the last duplicate (the defect the strict parser refuses)",
          json.loads(dup)["pr"]["listing_complete"] is True)
    check("8. the impossible expiry sorts after any real time as text (the defect real instants refuse)",
          "9999-99-99T99:99:99Z" > "2026-11-29T08:30:59Z" and model.instant("9999-99-99T99:99:99Z") is None)
    check("8. a nested duplicate key is refused too",
          _raises(lambda: model.loads_strict('{"a": {"b": 1, "b": 2}}')))
    check("8. strict parsing keeps ordinary numbers, nesting and unicode",
          model.loads_strict('{"a": [1, 2.5, -3e2, "\\u00e9"], "b": {"c": null, "d": true}}')
          == {"a": [1, 2.5, -300.0, "é"], "b": {"c": None, "d": True}})


def _raises(f):
    try:
        f()
    except ValueError:
        return True
    return False


def main():
    if sys.argv[1:] == ["--write-fixtures"]:
        write_fixtures()
        write_r2_fixtures()
        return 0
    print("The automatic-merge decision model (read-only; not a merger)")
    try:
        test_known()
        test_adversarial()
        test_not_vacuous()
        test_static()
        test_review_probes()
        test_malformed()
        test_shadow()
        test_review_r2()
    except Exception as e:
        import traceback
        traceback.print_exc()
        check("the test ran to completion", False, repr(e))
    print(f"{'FAILED' if fails else 'passed'}: {fails} failure(s)")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
