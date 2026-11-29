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
CASES = {p.stem: json.loads(p.read_text()) for p in sorted((ROOT / "tests" / "automerge_cases").glob("*.json"))}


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
    s["claims"] = {"complete": False, "watermark": "stale", "holders": {}}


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
    check("4. the model imports only re: no network, file, process or GitHub access",
          re.findall(r"^import (\w+)|^from (\w+)", code, re.M) == [("re", "")]
          and not re.search(r"open\(|urllib|subprocess|\brequests\.|\bos\.|socket", code), "")
    wf = (ROOT / ".github" / "workflows" / "automerge.yml").read_text()
    perms = re.search(r"(?m)^permissions:\n((?:  .*\n)+)", wf).group(1)
    check("4. automerge.yml: permissions all read", all(l.strip().endswith(": read") for l in perms.strip().splitlines()), perms)
    runs = re.findall(r"run: (python3 scripts/automerge\.py[^\n]*)", wf)
    check("4. automerge.yml: the sweep is a forced dry run, and the dispatch step is disabled",
          runs and all("--dry-run" in r for r in runs) and "if: false" in wf, runs)
    check("4. automerge.yml: the shadow report runs read-only", "python3 scripts/automerge_shadow.py" in wf)


def main():
    print("The automatic-merge decision model (read-only; not a merger)")
    try:
        test_known()
        test_adversarial()
        test_not_vacuous()
        test_static()
    except Exception as e:
        import traceback
        traceback.print_exc()
        check("the test ran to completion", False, repr(e))
    print(f"{'FAILED' if fails else 'passed'}: {fails} failure(s)")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
