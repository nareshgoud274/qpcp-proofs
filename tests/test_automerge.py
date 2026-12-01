#!/usr/bin/env python3
"""Unit tests for the merge rules in scripts/automerge.py, on synthetic data.

    python3 -I tests/test_automerge.py

No network: a fake API answers the issue lookups.
"""

import importlib.util
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("automerge", HERE.parent / "scripts" / "automerge.py")
am = importlib.util.module_from_spec(spec)
spec.loader.exec_module(am)

HEAD = "a" * 40


class FakeApi:
    def __init__(self, issues):
        self.issues = issues

    def get(self, path):
        n = int(path.rsplit("/", 1)[1])
        if n not in self.issues:
            raise am.urllib.error.HTTPError(path, 404, "not found", {}, None)
        return self.issues[n]

    def step_issue_for(self, ident, cache):
        if ident.startswith("L"):
            return self.issues.get(int(ident[1:]))
        return self.issues.get({"S030": 61, "S031": 62}.get(ident, -1))


def pr(path, author="alice", change="ADDED", files=1, check="SUCCESS", head=HEAD,
       reviews=(), draft=False):
    return {
        "number": 500, "isDraft": draft, "changedFiles": files, "headRefOid": head,
        "author": {"login": author},
        "files": {"nodes": [{"path": path, "changeType": change}]},
        "reviews": {"nodes": [{"author": {"login": who}, "commit": {"oid": oid}} for who, oid in reviews]},
        "commits": {"nodes": [{"commit": {"oid": head, "checkSuites": {"nodes": [
            {"conclusion": check, "workflowRun": {"event": "pull_request", "workflow": {"name": "check"}}}]}}}]},
    }


def issue(number, labels, user="alice", state="open", assignees=()):
    return {"number": number, "state": state, "labels": [{"name": l} for l in labels],
            "user": {"login": user}, "assignees": [{"login": a} for a in assignees], "title": "Proposal: x"}


ISSUES = {
    61: issue(61, ["step"]),                                   # S030, open, unclaimed
    62: issue(62, ["step", "claimed"], assignees=["bob"]),      # S031, claimed by bob
    70: issue(70, ["proposal"], user="alice"),                  # proposal by alice -> L70
    71: issue(71, ["proposal"], user="bob"),                    # proposal by bob   -> L71
    72: issue(72, ["step", "retired"]),                        # retired lemma L72
}
API = FakeApi(ISSUES)

CASES = [
    # (description, pull request, reviewers.json, expected action, text expected in the detail)
    ("proof of an open unclaimed step", pr("QPCP/Proofs/S030.lean"), [], "proof", ""),
    ("proof of a step claimed by someone else", pr("QPCP/Proofs/S031.lean"), [], "skip", "claimed by bob"),
    ("proof by the claim holder", pr("QPCP/Proofs/S031.lean", author="bob"), [], "proof", ""),
    ("proof of a retired lemma", pr("QPCP/Proofs/L72.lean"), [], "skip", "not open"),
    ("check failed", pr("QPCP/Proofs/S030.lean", check="FAILURE"), [], "skip", "check has not succeeded"),
    ("two files", pr("QPCP/Proofs/S030.lean", files=2), [], "skip", "changes 2 files"),
    # A pull request that changes more than one file runs its own copy of the
    # check workflow, so its green check means nothing (see check.yml).
    ("two files, one of them the check workflow, check green",
     dict(pr("QPCP/Proofs/S030.lean", files=2), files={"nodes": [
         {"path": "QPCP/Proofs/S030.lean", "changeType": "ADDED"},
         {"path": ".github/workflows/check.yml", "changeType": "MODIFIED"}]}), [], "skip", "changes 2 files"),
    ("modified, not added", pr("QPCP/Proofs/S030.lean", change="MODIFIED"), [], "skip", "not added"),
    ("draft", pr("QPCP/Proofs/S030.lean", draft=True), [], "skip", "draft"),
    ("not a contribution path", pr("scripts/check.py"), [], "skip", "not a contribution file"),
    # A statement is never merged automatically (#160), whatever its reviews and
    # whoever is listed as a statement reviewer.
    ("lemma with no approval", pr("QPCP/Lemmas/L70.lean"), ["carol"], "skip", "never automatically"),
    ("lemma approved by a listed reviewer", pr("QPCP/Lemmas/L70.lean", reviews=[("carol", HEAD)]),
     ["carol"], "skip", "never automatically"),
    ("lemma approved by two listed reviewers", pr("QPCP/Lemmas/L70.lean", reviews=[("carol", HEAD), ("dave", HEAD)]),
     ["carol", "dave"], "skip", "never automatically"),
    ("lemma approved by an unlisted user", pr("QPCP/Lemmas/L70.lean", reviews=[("mallory", HEAD)]),
     ["carol"], "skip", "never automatically"),
    ("lemma for someone else's proposal, approved", pr("QPCP/Lemmas/L71.lean", reviews=[("carol", HEAD)]),
     ["carol"], "skip", "never automatically"),
]


def decide(p, allowed):
    """automerge.decide, with `allowed` as the listed statement reviewers. Since #160 the
    script reads no reviewer list at all; on the code before it, the list is supplied here,
    so that a listed reviewer's approval is the strongest case the old code would merge."""
    if hasattr(am, "trusted_reviewers"):
        return am.decide(p, API, {}, {a.lower() for a in allowed})
    return am.decide(p, API, {})


def main():
    fails = 0
    for desc, p, allowed, want, text in CASES:
        action, detail = decide(p, allowed)
        detail_s = detail if isinstance(detail, str) else json.dumps(detail)
        good = action == want and text in detail_s
        fails += not good
        print(f"  {'ok  ' if good else 'FAIL'}  {desc}: {action} ({detail_s[:90]})")

    # No path merges a statement: across every shape of lemma pull request (authors,
    # reviews, files, checks), decide only ever skips it.
    shapes = []
    for number, author in ((70, "alice"), (71, "bob"), (70, "carol")):
        for reviews in ((), (("carol", HEAD),), (("carol", HEAD), ("alice", HEAD)), (("dave", "b" * 40),)):
            for check in ("SUCCESS", "FAILURE"):
                shapes.append(pr(f"QPCP/Lemmas/L{number}.lean", author=author, reviews=reviews, check=check))
    kinds = {decide(p, ["carol", "dave", "alice"])[0] for p in shapes}
    good = kinds == {"skip"}
    fails += not good
    print(f"  {'ok  ' if good else 'FAIL'}  no lemma pull request of {len(shapes)} shapes is merged: {sorted(kinds)}")

    # The legacy write path is gone (REVIEW-AUTOMERGE-PLAN-R3 item 6): no write method, no merge,
    # title, label, comment or close call, no plain json.loads; it refuses to run without --dry-run.
    src = (HERE.parent / "scripts" / "automerge.py").read_text()
    body = src.split('"""', 2)[2]          # the source after the module docstring, which explains the removal
    code = "\n".join(l.split("#", 1)[0] for l in body.splitlines())
    gone = {"apply()": hasattr(am, "apply"), "Api.write": hasattr(am.Api, "write"),
            "json.loads": "json.loads(" in code,
            **{w: (f'"{w}"' in code) for w in ("PATCH", "PUT", "DELETE")},
            "squash": "squash" in code, "/merge": "/merge" in code, "/labels": "/labels" in code,
            "/comments": "/comments" in code}
    good = not any(gone.values())
    fails += not good
    print(f"  {'ok  ' if good else 'FAIL'}  the legacy write path is gone: {[k for k, v in gone.items() if v] or 'nothing left'}")
    rc = am.main(["automerge.py"])
    rc2 = am.main(["automerge.py", "--dry-run", "--merge"])
    good = rc == 2 and rc2 == 2
    fails += not good
    print(f"  {'ok  ' if good else 'FAIL'}  without exactly --dry-run it refuses (exit {rc}, {rc2})")
    api = am.Api("t", "o/r")
    refused = []
    for method, url, body in (("PUT", "/repos/o/r/pulls/1/merge", {"sha": "x"}), ("PATCH", "/repos/o/r/pulls/1", {}),
                              ("POST", "/repos/o/r/issues/1/comments", {"body": "x"}), ("DELETE", "/repos/o/r/x", None),
                              ("POST", "/graphql", {"query": "mutation { x }"}), ("GET", "/repos/o/r", {"x": 1})):
        try:
            api.call(method, url, body)
        except ValueError:
            refused.append(method)
    good = len(refused) == 6
    fails += not good
    print(f"  {'ok  ' if good else 'FAIL'}  Api.call refuses every write method, a GraphQL mutation and a GET with a body, "
          f"before any network: {refused}")

    # GraphQL: only the one fixed query document and body shape that open_pulls sends (REVIEW227).
    # Every refusal must happen before transport: the stand-in counts calls.
    import io
    import urllib.request
    real_open = urllib.request.urlopen
    sent = []

    class Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def fake_open(req, timeout=60):
        sent.append((req.get_method(), req.full_url, req.data))
        return Resp(b'{"data": {"repository": {"pullRequests": {"pageInfo": {"hasNextPage": false, '
                    b'"endCursor": null}, "nodes": []}}}}')
    urllib.request.urlopen = fake_open
    try:
        good_body = {"query": am.QUERY, "variables": {"owner": "o", "name": "r", "cursor": None}}
        api.call("POST", "/graphql", good_body)
        api.call("POST", "/graphql", {"query": am.QUERY, "variables": {"owner": "o", "name": "r", "cursor": "Y3Vy"}})
        api.open_pulls()
        positive = len(sent) == 3 and all(m == "POST" for m, _, _ in sent)
        sent.clear()
        mixed = ("query Read { viewer { login } }\n"
                 "mutation Write { addComment(input: {subjectId: \"x\", body: \"y\"}) { clientMutationId } }")
        negatives = {
            "a query-plus-mutation document selecting the mutation": {"query": mixed, "operationName": "Write", "variables": {}},
            "the same document without operationName": {"query": mixed, "variables": {}},
            "the fixed query with an operationName added": dict(good_body, operationName="Write"),
            "the fixed query plus a mutation appended": {"query": am.QUERY + "\nmutation W { x }", "variables": good_body["variables"]},
            "a bare mutation": {"query": "mutation { x }"},
            "another query document": {"query": "query { viewer { login } }", "variables": {}},
            "the fixed query with another repository": {"query": am.QUERY, "variables": {"owner": "x", "name": "r", "cursor": None}},
            "the fixed query with an extra variable": {"query": am.QUERY, "variables": dict(good_body["variables"], x=1)},
            "the fixed query with a non-string cursor": {"query": am.QUERY, "variables": dict(good_body["variables"], cursor=1)},
            "a string body": am.QUERY,
        }
        refused_all = []
        for name, body in negatives.items():
            try:
                api.call("POST", "/graphql", body)
            except ValueError:
                refused_all.append(name)
        try:
            api.call("GET", "/repos/o/r", {"x": 1})
        except ValueError:
            refused_all.append("a REST GET with a body")
    finally:
        urllib.request.urlopen = real_open
    good = positive
    fails += not good
    print(f"  {'ok  ' if good else 'FAIL'}  positive control: the fixed query (cursor None or a string) and open_pulls "
          f"reach the transport")
    good = len(refused_all) == len(negatives) + 1 and sent == []
    fails += not good
    print(f"  {'ok  ' if good else 'FAIL'}  every other GraphQL document or body shape, including a query-plus-selected-"
          f"mutation document, and a GET with a body, is refused with zero network calls: refused {len(refused_all)} "
          f"of {len(negatives) + 1}; calls {len(sent)}")
    src = (HERE.parent / "scripts" / "automerge.py").read_text()
    good = 'startswith("query")' not in src and 'body["query"] != QUERY' in src
    fails += not good
    print(f"  {'ok  ' if good else 'FAIL'}  the guard compares the whole document, with no prefix or substring test")

    # Responses are parsed strictly: a duplicate key, NaN, or an overflowing number is refused.
    import io
    import urllib.request
    real_open = urllib.request.urlopen
    results = {}
    for name, raw in (("duplicate key", b'{"a":1,"a":2}'), ("NaN", b'{"a":NaN}'), ("overflow", b'{"a":1e9999}'),
                      ("control", b'{"a":1}')):
        class R(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False
        urllib.request.urlopen = lambda req, timeout=60, raw=raw: R(raw)
        try:
            results[name] = api.call("GET", "/repos/o/r")
        except Exception as e:  # the strict parser's own error type
            results[name] = type(e).__name__
        finally:
            urllib.request.urlopen = real_open
    good = results["control"] == {"a": 1} and all(results[k] != {"a": 1} and isinstance(results[k], str)
                                                   for k in ("duplicate key", "NaN", "overflow"))
    fails += not good
    print(f"  {'ok  ' if good else 'FAIL'}  responses are parsed strictly: {results}")
    good = "lemma" not in getattr(am, "MERGEABLE", ("lemma",)) and set(getattr(am, "MERGEABLE", ())) == {"proof", "refutation"}
    fails += not good
    print(f"  {'ok  ' if good else 'FAIL'}  the only mergeable kinds are proof and refutation: {getattr(am, 'MERGEABLE', None)}")
    print(f"failed {fails}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
