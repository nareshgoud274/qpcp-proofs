#!/usr/bin/env python3
"""The research-intake validator, report-only (lanes addendum PR C; #176), against a stand-in API.

    python3 -I tests/test_research_intake.py

The stand-in serves GET only and records every request: the validator is shown to make no
write of any kind. The cases are the addendum review's TRACE-CASES V01 to V05, plus:
  V01  a one-file pull request with one short, complete page is decided (short is not an error);
  V02  a truncated list, the pagination limit, the 3,000-file cap, a count that disagrees, a
       truncated tree, and a head that changes during the read are all undecided, never guessed;
  V03  main advanced without the head: undecided ("update the branch"), never a mixed diff;
  V04  100644 is accepted; 100755, a symlink, a submodule, an odd path and a second file are
       refused;
  V05  two pull requests at the same head are decided separately; the second neither holds nor
       revokes the first; a duplicate is reported as information only.
Also: every decision carries its full input tuple; an API failure is undecided; a page link that
leaves the API is undecided; a closed pull request is undecided; the blob id must match the tree.
"""

import base64
import copy
import importlib.util
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
fails = 0


def check(desc, okay, detail=""):
    global fails
    fails += not okay
    print(f"  {'ok  ' if okay else 'FAIL'}  {desc}" + ("" if okay else f": {str(detail)[:500]}"))


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


intake = load("research_intake", ROOT / "scripts" / "research_intake.py")
form = load("research_form", ROOT / "scripts" / "research_form.py")
T = load("test_research_helpers", ROOT / "tests" / "test_research.py")

REPO = "o/r"
A = f"https://api.github.com/repos/{REPO}"
RECORD = T.dump(T.attempt("a1"))
PATH = "research/attempt-log/a1.r1.json"
H, B, BLOB, ROOTT, RT, AT = "a" * 40, "b" * 40, "c" * 40, "d" * 40, "e" * 40, "f" * 40
VALIDATOR = intake.validator_identity()


class Stub:
    """A stand-in GitHub API: canned responses for GET, and a log of every request."""

    def __init__(self, routes):
        self.routes, self.log = routes, []

    def get(self, url):
        self.log.append(("GET", url))
        r = self.routes.get(url)
        if r is None:
            raise intake.Undecided(f"no such page: {url}")
        if callable(r):
            r = r()
        if isinstance(r, Exception):
            raise r
        return copy.deepcopy(r[0]), dict(r[1])


def world(n=7, files=None, mode="100644", head=H, behind=0, record=RECORD, state="open", changed=None, extra=None):
    files = files if files is not None else [{"filename": PATH, "status": "added", "sha": BLOB}]
    pr = {"head": {"sha": head, "ref": "add-record", "repo": {"full_name": "someone/r"}},
          "base": {"sha": B, "ref": "main", "repo": {"full_name": REPO, "id": 1001}}, "user": {"id": 42}, "state": state,
          "draft": False, "changed_files": len(files) if changed is None else changed}
    routes = {
        f"{A}/pulls/{n}": (pr, {}),
        f"{A}/pulls/{n}/files?per_page=100": (files, {}),
        f"{A}/commits/main": ({"sha": B}, {}),
        f"{A}/compare/{B}...{head}": ({"behind_by": behind}, {}),
        f"{A}/git/commits/{head}": ({"tree": {"sha": ROOTT}}, {}),
        f"{A}/git/trees/{ROOTT}": ({"tree": [{"path": "research", "mode": "040000", "type": "tree", "sha": RT}], "truncated": False}, {}),
        f"{A}/git/trees/{RT}": ({"tree": [{"path": "attempt-log", "mode": "040000", "type": "tree", "sha": AT}], "truncated": False}, {}),
        f"{A}/git/trees/{AT}": ({"tree": [{"path": "a1.r1.json", "mode": mode, "type": "commit" if mode == "160000" else "blob",
                                          "sha": BLOB}], "truncated": False}, {}),
        f"{A}/git/blobs/{BLOB}": ({"size": len(record), "encoding": "base64", "content": base64.b64encode(record).decode()}, {}),
    }
    routes.update(extra or {})
    return routes


def run(routes, numbers=(7,)):
    s = Stub(routes)
    return intake.report(s, REPO, list(numbers), form, validator=VALIDATOR), s


def test():
    out, s = run(world())
    d = out[0]
    check("V01 a one-file pull request, one short complete page: decided, form accepted, machine-admissible",
          d["outcome"] == "report" and "machine-admissible" in d["detail"], d)
    check("every decision carries its full input tuple",
          all(d.get(k) for k in ("repository", "repository_id", "pr", "head_sha", "head_ref", "head_repository", "base_sha",
                                 "base_ref", "base_ref_sha", "author_id", "path", "mode", "blob_sha", "validator"))
          and d["reusable"] is True, d)
    check("the validator only ever GETs: no write of any kind", all(m == "GET" for m, _ in s.log) and len(s.log) > 5, s.log)

    note = T.note("n1")
    out, _ = run(world(files=[{"filename": "research/idea-note/n1.r1.json", "status": "added", "sha": BLOB}], record=T.dump(note)) |
                 {f"{A}/git/trees/{RT}": ({"tree": [{"path": "idea-note", "mode": "040000", "type": "tree", "sha": AT}], "truncated": False}, {}),
                  f"{A}/git/trees/{AT}": ({"tree": [{"path": "n1.r1.json", "mode": "100644", "type": "blob", "sha": BLOB}], "truncated": False}, {})})
    check("a prose record is form-accepted but held for the curator", "held for the curator" in out[0]["detail"], out[0])

    # V02: pagination and incomplete reads
    many = [{"filename": f"QPCP/x{i}.lean", "status": "added", "sha": BLOB} for i in range(150)]
    r = world(files=many[:100], changed=150)
    out, _ = run(r)
    check("V02 a list shorter than the pull request's count is undecided", out[0]["outcome"] == "undecided", out[0])
    r = world(files=many[:100], changed=150)
    r[f"{A}/pulls/7/files?per_page=100"] = (many[:100], {"Link": f'<{A}/pulls/7/files?per_page=100&page=2>; rel="next"'})
    r[f"{A}/pulls/7/files?per_page=100&page=2"] = (many[100:], {"Link": f'<{A}/pulls/7/files?per_page=100&page=1>; rel="prev"'})
    out, _ = run(r)
    check("V02 two pages followed to the end, then counted: a complete list (refused: not research)",
          out[0]["outcome"] == "refused" and "not a research change" in out[0]["detail"], out[0])
    r = world()
    r[f"{A}/pulls/7/files?per_page=100"] = ([], {"Link": f'<{A}/pulls/7/files?per_page=100>; rel="next"'})
    out, _ = run(r)
    check("V02 a page loop stops at the page limit: undecided", out[0]["outcome"] == "undecided" and "pages" in out[0]["detail"], out[0])
    out, _ = run(world(changed=3000))
    check("V02 3,000 files or more: undecided (the endpoint stops there)", out[0]["outcome"] == "undecided", out[0])
    r = world()
    r[f"{A}/pulls/7/files?per_page=100"] = ([{"filename": PATH, "status": "added", "sha": BLOB}],
                                            {"Link": '<https://evil.example/x>; rel="next"'})
    s = Stub(r)
    s.routes["https://evil.example/x"] = intake.Undecided("a page link left the API")
    out = intake.report(s, REPO, [7], form)
    check("V02 a next link that leaves the API is undecided", out[0]["outcome"] == "undecided", out[0])
    r = world()
    r[f"{A}/git/trees/{AT}"] = ({"tree": [], "truncated": True}, {})
    out, _ = run(r)
    check("V02 a truncated tree is undecided", out[0]["outcome"] == "undecided", out[0])
    calls = {"n": 0}
    first = world()[f"{A}/pulls/7"]

    def moving():
        calls["n"] += 1
        pr = copy.deepcopy(first)
        if calls["n"] > 1:
            pr[0]["head"]["sha"] = "9" * 40
        return pr
    r = world()
    r[f"{A}/pulls/7"] = moving
    out, _ = run(r)
    check("V02 the head changes during the read: undecided", out[0]["outcome"] == "undecided" and "changed" in out[0]["detail"], out[0])
    r = world()
    r[f"{A}/git/blobs/{BLOB}"] = intake.Undecided("the API read failed (HTTPError)")
    out, _ = run(r)
    check("V02 an API failure is undecided, never evidence", out[0]["outcome"] == "undecided", out[0])

    # V03: main advanced without the head
    out, _ = run(world(behind=3))
    check("V03 main advanced without the head: undecided (update the branch), not a mixed diff",
          out[0]["outcome"] == "undecided" and "current base" in out[0]["detail"], out[0])

    # V04: modes, paths, second file
    for mode, name in (("100755", "an executable"), ("120000", "a symlink"), ("160000", "a submodule")):
        out, _ = run(world(mode=mode))
        check(f"V04 {name} (mode {mode}) is refused", out[0]["outcome"] == "refused" and mode in out[0]["detail"], out[0])
    out, _ = run(world(files=[{"filename": "research/attempt-log/A 1.json", "status": "added", "sha": BLOB}]))
    check("V04 an odd path is refused", out[0]["outcome"] == "refused", out[0])
    out, _ = run(world(files=[{"filename": PATH, "status": "added", "sha": BLOB}, {"filename": "README.md", "status": "modified", "sha": BLOB}]))
    check("V04 a second file is refused", out[0]["outcome"] == "refused", out[0])
    out, _ = run(world(files=[{"filename": PATH, "status": "modified", "sha": BLOB}]))
    check("V04 a modified record is refused", out[0]["outcome"] == "refused", out[0])
    out, _ = run(world(files=[{"filename": PATH, "status": "added", "sha": "1" * 40}]))
    check("the blob id from the list must match the tree's: undecided", out[0]["outcome"] == "undecided", out[0])
    out, _ = run(world(record=RECORD.replace(b'"stopped": "limit"', b'"stopped": "a story"')))
    check("a malformed record is refused by the form", out[0]["outcome"] == "refused" and "form" in out[0]["detail"], out[0])
    out, _ = run(world(state="closed"))
    check("a closed pull request is undecided", out[0]["outcome"] == "undecided", out[0])

    # V05: two pull requests at the same head
    r = world(n=7)
    r.update(world(n=8))
    out, _ = run(r, numbers=(7, 8))
    a, b = out
    check("V05 two pull requests at one head: each decided on its own, both decided",
          a["outcome"] == b["outcome"] == "report" and a["head_sha"] == b["head_sha"], out)
    check("V05 the duplicate is reported as information only, and holds neither",
          a["also_in"] == [8] and b["also_in"] == [7], (a["also_in"], b["also_in"]))
    alone, _ = run(world(n=7))
    check("V05 the first pull request's decision is the same with or without the second",
          {k: v for k, v in alone[0].items() if k != "also_in"} == {k: v for k, v in a.items() if k != "also_in"})


def test_review_r2():
    """REVIEW179-R2: R2-C1 (input identity and the final re-read), R2-C2 (validator identity), redirects."""
    calls = {"n": 0}
    first = world()[f"{A}/pulls/7"]

    def retarget():
        calls["n"] += 1
        pr = copy.deepcopy(first)
        if calls["n"] > 1:
            pr[0]["base"]["ref"] = "staging"           # the same base sha, another target
        return pr
    r = world()
    r[f"{A}/pulls/7"] = retarget
    r[f"{A}/commits/staging"] = ({"sha": B}, {})
    out, _ = run(r)
    check("R2-C1 retargeted from main to staging at the same sha while read: undecided, and the output names base_ref",
          out[0]["outcome"] == "undecided" and "changed" in out[0]["detail"] and out[0]["base_ref"] == "main", out[0])
    for field, value, what in ((("head", "ref"), "other", "the head branch"), (("head", "repo"), {"full_name": "x/y"}, "the head repository"),
                               (("draft",), True, "the draft flag"), (("user", "id"), 43, "the author"),
                               (("changed_files",), 2, "the file count")):
        calls2 = {"n": 0}

        def moving(field=field, value=value, calls2=calls2):
            calls2["n"] += 1
            pr = copy.deepcopy(first)
            if calls2["n"] > 1:
                tgt = pr[0]
                for k in field[:-1]:
                    tgt = tgt[k]
                tgt[field[-1]] = value
            return pr
        r = world()
        r[f"{A}/pulls/7"] = moving
        out, _ = run(r)
        check(f"R2-C1 {what} changes while read: undecided", out[0]["outcome"] == "undecided", out[0])
    tips = {"n": 0}

    def tip():
        tips["n"] += 1
        return ({"sha": B if tips["n"] == 1 else "8" * 40}, {})
    r = world()
    r[f"{A}/commits/main"] = tip
    out, _ = run(r)
    check("R2-C1 the base branch tip moves while read: undecided (the result is only for the observed tip)",
          out[0]["outcome"] == "undecided" and "base branch moved" in out[0]["detail"], out[0])
    r = world()
    r[f"{A}/pulls/7"][0]["base"]["repo"]["full_name"] = "other/repo"
    out, _ = run(r)
    check("R2-C1 a base repository other than the one asked about: undecided", out[0]["outcome"] == "undecided", out[0])

    # R2-C2: the CLI's own assembly path, not report() with a placeholder.
    import io
    import json as _json
    import contextlib
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = intake.main(["research_intake.py", REPO, "7"], api=Stub(world()))
    d = _json.loads(buf.getvalue().strip().splitlines()[-1])[0]
    v = d["validator"]
    want = {rel: subprocess.run(["git", "hash-object", str(ROOT / rel)], capture_output=True, text=True).stdout.strip()
            for rel in intake.VALIDATOR_FILES}
    check("R2-C2 the CLI's output names the deciding code: both files' Git blob ids and SHA-256, and the schema",
          code == 0 and v["known"] is True and {k: x["blob"] for k, x in v["files"].items()} == want
          and all(len(x["sha256"]) == 64 for x in v["files"].values()) and v["schema"] == form.SCHEMA
          and d["reusable"] is True, v)
    out = intake.report(Stub(world()), REPO, [7], form, validator=None)
    check("R2-C2 an unknown validator identity is stated, and the decision is not reusable",
          out[0]["validator"] == {"known": False} and out[0]["reusable"] is False, out[0])
    out = intake.report(Stub(world()), REPO, [7], form, validator="v" * 40)
    check("R2-C2 a bare placeholder string is not an identity: not reusable", out[0]["reusable"] is False, out[0])

    # Redirects: refused before any request to the new location.
    h = intake._NoRedirect()
    req = urllib.request.Request("https://api.github.com/repos/o/r", headers={"Authorization": "Bearer not-a-token"})
    try:
        h.redirect_request(req, None, 302, "Found", {}, "https://elsewhere.example/x")
        check("a redirect is refused (no credential to another origin)", False, "followed")
    except intake.Undecided:
        check("a redirect is refused (no credential to another origin)", True)
    src = (ROOT / "scripts" / "research_intake.py").read_text()
    check("the real client opens requests only through an opener with the no-redirect handler",
          "build_opener(_NoRedirect)" in src and "urlopen(" not in src, "")


def test_static():
    src = (ROOT / "scripts" / "research_intake.py").read_text()
    import re as _re
    call = src.split("urllib.request.Request(", 1)[1].split("})", 1)[0] if "urllib.request.Request(" in src else ""
    check("the real client can only GET: one Request with no method or data argument, one opener.open, no write call",
          src.count("urllib.request.Request(") == 1 and src.count("opener.open(") == 1 and "urlopen(" not in src and call
          and not _re.search(r"\bmethod\s*=|\bdata\s*=", call)
          and not _re.search(r"\.(post|patch|put|delete)\(", src), call[:200])
    check("it never writes a file or runs a process",
          not _re.search(r"open\([^)]*['\"][wa]|subprocess|os\.system|write_text|write_bytes", src))


def main():
    print("The research-intake validator, report-only (scripts/research_intake.py)")
    try:
        test_static()
        test()
        test_review_r2()
    except Exception as e:
        import traceback
        traceback.print_exc()
        check("the test ran to completion", False, repr(e))
    print(f"{'FAILED' if fails else 'passed'}: {fails} failure(s)")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
