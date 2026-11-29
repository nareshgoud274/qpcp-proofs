#!/usr/bin/env python3
"""Research records (lanes addendum, #176): the form validator, scripts/research_form.py.

    python3 -I tests/test_research.py

It accepts well-formed records of every type, and refuses, with a reason:
  - bad bytes: size, BOM, CR, tab, invalid UTF-8, control and direction characters;
  - bad JSON: duplicate keys, NaN, floats, huge integers, deep nesting, unpaired surrogates;
  - booleans in place of integers;
  - unknown or missing keys, and a path that disagrees with the record;
  - links outside the documented grammar: the reviewer's lists of local, private, numeric and
    malformed spellings, every one;
  - malformed references, attempt targets that are not a declaration name or a clean path,
    a wrong attestation, and any free prose in an attempt log.

Only the attempt log is machine-admissible. Reporting is total: 2,000 mutated or random inputs
through main() each print exactly one bounded printable-ASCII line. The state reducer has its
own test, tests/test_research_state.py.
"""

import copy
import importlib.util
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
fails = 0


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def check(desc, okay, detail=""):
    global fails
    fails += not okay
    print(f"  {'ok  ' if okay else 'FAIL'}  {desc}" + ("" if okay else f": {str(detail)[:400]}"))


form = load("research_form")

A_SHA = "a" * 40
SRC = {"ref": "arXiv:1310.0017v2", "sha256": "1" * 64, "location": "corollary cor:basic, section Results"}
PROV = {"model": "example-model 1", "instructions": "assignment at 0123abc", "tools": "web", "human_reader": "none"}
SPEND = {"minutes": 30, "tokens": None}


def rec(rtype, rid, rev=1, **fields):
    base = {"schema": "qpcp-research/1", "type": rtype, "id": rid, "revision": rev}
    base.update(fields)
    return base


def map_entry(rid, rev=1, claims=("C1", "C2"), **extra):
    return rec("map-entry", rid, rev, kind="quantitative", title="Product-state approximation",
               sources=[SRC], claims=[{"id": c, "text": f"claim {c}"} for c in claims],
               fields={f: "stated" for f in form.MAP_FIELDS}, provenance=PROV, spend=SPEND, **extra)


def note(rid, rev=1, claims=("C1",), maps=(), **extra):
    return rec("idea-note", rid, rev, title="An idea", idea="The idea, in one paragraph.", sources=[SRC],
               map_entries=list(maps), claims=[{"id": c, "text": f"claim {c}"} for c in claims],
               tests=["a test statement"], definitions_needed=[], failure_criterion="a refutation of test 1",
               provenance=PROV, spend=SPEND, **extra)


def check_rec(rid, subject_ref, blob, verdicts, policy="qpcp-check/0-calibration", coverage=None, rev=1, maps=()):
    vs = [{"claim": c, "attribution": "found", "hypotheses": "explicit-match", "justification": "matched",
           "outcome": o} for c, o in verdicts.items()]
    cov = coverage or [{"claim": c, "state": "done"} for c in verdicts]
    return rec("check", rid, rev, subject={"ref": subject_ref, "blob": blob}, map_entries=list(maps), policy=policy,
               attestation=form.ATTESTATION, sources=[SRC], verdicts=vs, coverage=cov, provenance=PROV, spend=SPEND)


def attempt(rid, rev=1, **over):
    r = rec("attempt-log", rid, rev, task="S031", session="sess-0001", inputs={"commit": A_SHA},
            steps=[{"action": "lean-build", "target": "QPCP/Proofs/S031.lean", "outcome": "error",
                    "error": "unsolved-goals", "seconds": 40}],
            stopped="limit", next={"action": "continue-task", "tasks": ["S031"]}, spend=SPEND)
    r.update(over)
    return r


def path_of(r):
    return f"research/{r['type']}/{r['id']}.r{r['revision']}.json"


def dump(r):
    return json.dumps(r, ensure_ascii=False, indent=1).encode("utf-8")


def valid(r):
    return form.validate(path_of(r), dump(r))


# ------------------------------------------------------------------ 1. the form

def test_form():
    samples = [attempt("a1"), map_entry("product-states"), note("n1", maps=["map-entry/product-states.r1"]),
               check_rec("k1", "map-entry/product-states.r1", "b" * 40, {"C1": "confirmed"}),
               rec("dispute", "d1", subject={"ref": "map-entry/product-states.r1", "blob": "b" * 40}, claims=["C1"],
                   reason="the bound's constant", provenance=PROV),
               rec("resolution", "z1", dispute="dispute/d1.r1", decision="objection-rejected", basis="the source states it"),
               rec("resolution", "z2", disagreement={"subject": {"ref": "idea-note/n1.r1", "blob": "b" * 40}, "claim": "C1"},
                   decision="claim-supported", basis="b"),
               dict(attempt("an1"), type="attempt-note", narrative="Tried omega first; it timed out.", provenance=PROV),
               rec("admin", "m3", action="repair-conflict", subject="dispute/d1.r1", reason="checked by hand"),
               rec("admin", "m4", action="reopen-dispute", subject="dispute/d1.r1", reason="closed in error"),
               rec("snapshot", "s2", action="restore", entry="map-entry/product-states.r1", reason="restored"),
               rec("withdrawal", "w1", subject="idea-note/n1.r1", reason="superseded by my own later note"),
               rec("correction", "c1", subject="idea-note/n1.r1", corrected_by="idea-note/n1.r2", changes="fixed C1"),
               rec("definition-request", "q1", title="Product states", notion="A product state on n qudits.",
                   needed_by=["idea-note/n1.r1"], provenance=PROV),
               rec("rehearsal-draft", "h1", proposal_issue=200,
                   label="manual statement-review rehearsal; not accepted under #160", candidate="def L200 : Prop := True",
                   plain="A candidate statement sentence.", program="locality", review="a review", provenance=PROV,
                   spend=SPEND),
               rec("admin", "m1", action="redact", subject="idea-note/n1.r1", reason="a token was pasted by mistake"),
               rec("admin", "m2", action="block-reviewer", account="12345", reason="attestation under investigation"),
               rec("snapshot", "s1", action="add", entry="map-entry/product-states.r1", reason="core entry checked")]
    for r in samples:
        try:
            valid(r)
            check(f"1. a well-formed {r['type']} is accepted", True)
        except form.FormError as e:
            check(f"1. a well-formed {r['type']} is accepted", False, e)

    def refused(desc, path, data, needle):
        try:
            form.validate(path, data)
            check(f"1. refused: {desc}", False, "accepted")
        except form.FormError as e:
            check(f"1. refused: {desc}", needle in str(e), e)

    a = attempt("a1")
    p = path_of(a)
    good = dump(a)
    refused("over 16 KiB", p, good + b" " * 17000, "bytes")
    refused("a byte-order mark", p, b"\xef\xbb\xbf" + good, "byte-order")
    refused("a carriage return", p, good.replace(b"\n", b"\r\n", 1), "carriage return")
    refused("a tab", p, good.replace(b" ", b"\t", 1), "tab")
    refused("invalid UTF-8", p, good[:-1] + b"\xff}", "UTF-8")
    refused("a duplicate key", p, b'{"schema": "qpcp-research/1", "schema": "x"}', "duplicate")
    refused("NaN", p, b'{"x": NaN}', "NaN")
    refused("a float", p, good.replace(b'"seconds": 40', b'"seconds": 40.5'), "integer")
    refused("an integer out of range", p, good.replace(b'"seconds": 40', b'"seconds": 99999999999999999999'), "range")
    refused("nesting too deep", p, b'{"a": [[[[[[[1]]]]]]]}', "nesting")
    refused("an unknown key", p, dump(dict(a, note="free text")), "unknown keys")
    refused("a missing key", p, dump({k: v for k, v in a.items() if k != "session"}), "lacks")
    refused("a path that disagrees with the id", "research/attempt-log/other.r1.json", good, "path")
    refused("a path with a traversal", "research/attempt-log/../check/a1.r1.json", good, "path")
    refused("an unknown type in the path", "research/notes/a1.r1.json", good, "path")
    refused("prose in an attempt log's target", p,
            dump(attempt("a1", steps=[{"action": "lean-build", "target": "This lemma: every H is gapped",
                                       "outcome": "ok", "error": "none", "seconds": 1}])), "form")
    refused("an unlisted error class (a way to smuggle words)", p,
            dump(attempt("a1", steps=[{"action": "lean-build", "target": "X", "outcome": "ok",
                                       "error": "new-obstruction-idea", "seconds": 1}])), "must be one of")
    n = note("n1")
    refused("an http link", path_of(n), dump(dict(n, idea="See http://example.com/x")), "https")
    refused("a link to localhost", path_of(n), dump(dict(n, idea="See https://localhost:8080/admin")), "DNS name")
    refused("a link to a private address", path_of(n), dump(dict(n, idea="https://192.168.1.4/a")), "private")
    refused("a link with credentials", path_of(n), dump(dict(n, idea="https://user:pw@example.com/")), "credentials")
    refused("a right-to-left override", path_of(n), dump(dict(n, title="An idea ‮")), "direction")
    refused("a mutable source (no version)", path_of(n), dump(dict(n, sources=[dict(SRC, ref="arXiv:1310.0017")])), "form")
    refused("a map entry reference that is not a map entry", path_of(n),
            dump(dict(n, map_entries=["idea-note/x.r1"])), "not a map entry")
    refused("a repeated claim id", path_of(n), dump(dict(n, claims=[{"id": "C1", "text": "x"}, {"id": "C1", "text": "y"}])), "repeats")
    k = check_rec("k1", "map-entry/product-states.r1", "b" * 40, {"C1": "confirmed"})
    refused("a paraphrased attestation", path_of(k), dump(dict(k, attestation="I am independent.")), "attestation")
    refused("a check of a check", path_of(k), dump(dict(k, subject={"ref": "check/k2.r1", "blob": "b" * 40})), "subject")
    refused("an author-supplied status field", path_of(n), dump(dict(n, status="checked by alice")), "unknown keys")
    refused("a schema it does not know", p, dump(dict(a, schema="qpcp-research/2")), "schema")
    h = rec("rehearsal-draft", "h1", proposal_issue=200, label="accepted statement", candidate="x", plain="y",
            program="locality", review="z", provenance=PROV, spend=SPEND)
    refused("a rehearsal draft without the exact rehearsal label", path_of(h), dump(h), "rehearsal label")
    sn = rec("snapshot", "s1", action="replace", entry="map-entry/a.r2", reason="r")
    refused("a snapshot replacement with no `replaces`", path_of(sn), dump(sn), "replaces")
    test_form_review(p, a, n, k)
    import subprocess
    tmp = ROOT / ".test-research-form.json"
    try:
        tmp.write_bytes(good)
        out = subprocess.run([sys.executable, "-I", str(ROOT / "scripts" / "research_form.py"), p, str(tmp)],
                             capture_output=True, text=True).stdout
        check("1. the command line: an attempt log is machine-admissible", "machine-admissible" in out, out)
        tmp.write_bytes(dump(n))
        out = subprocess.run([sys.executable, "-I", str(ROOT / "scripts" / "research_form.py"), path_of(n), str(tmp)],
                             capture_output=True, text=True).stdout
        check("1. the command line: an idea note is held for the curator", "held for the curator" in out, out)
    finally:
        tmp.unlink(missing_ok=True)


def cli_lines(path, data):
    """Run the command line in-process on bytes; return (exit code, stdout text)."""
    import io
    import tempfile
    with tempfile.NamedTemporaryFile(delete=False) as t:
        t.write(data)
    out = io.StringIO()
    old = sys.stdout
    try:
        sys.stdout = out
        code = form.main(["research_form.py", path, t.name])
    finally:
        sys.stdout = old
        Path(t.name).unlink()
    return code, out.getvalue()


def one_safe_line(text):
    return text.endswith("\n") and text.count("\n") == 1 and len(text) <= 401 and all(0x20 <= ord(c) < 0x7f for c in text[:-1])


def test_form_review(p, a, n, k):
    """The review of #179 (REVIEW179): F1 to F4, as fixed cases."""
    def refused(desc, path, data, needle):
        try:
            form.validate(path, data)
            check(f"1. review: refused: {desc}", False, "accepted")
        except form.FormError as e:
            check(f"1. review: refused: {desc}", needle in str(e), e)

    def accepted(desc, path, data):
        try:
            form.validate(path, data)
            check(f"1. review: accepted: {desc}", True)
        except form.FormError as e:
            check(f"1. review: accepted: {desc}", False, e)

    # F1: integers and booleans are distinct for every shared numeric identity field.
    refused("F1 `revision: true` at r1", p, dump(dict(a, revision=True)), "revision")
    refused("F1 `revision: false`", p, dump(dict(a, revision=False)), "revision")
    refused("F1 `revision: \"1\"`", p, dump(dict(a, revision="1")), "revision")
    st = dict(a["steps"][0], seconds=True)
    refused("F1 a boolean step duration", p, dump(dict(a, steps=[st])), "seconds")
    refused("F1 boolean minutes", p, dump(dict(a, spend={"minutes": True, "tokens": None})), "minutes")
    refused("F1 boolean tokens", p, dump(dict(a, spend={"minutes": 1, "tokens": False})), "tokens")
    h = rec("rehearsal-draft", "h1", proposal_issue=True, label="manual statement-review rehearsal; not accepted under #160",
            candidate="x", plain="y", program="locality", review="z", provenance=PROV, spend=SPEND)
    refused("F1 a boolean proposal issue", path_of(h), dump(h), "proposal_issue")
    # F2: unpaired surrogates, in values and keys; paired ones are characters and fine.
    refused("F2 a lone high surrogate in a title", path_of(n), dump(n).replace(b'"title": "An idea"', b'"title": "unpaired \\ud800"'), "surrogate")
    refused("F2 a lone low surrogate", path_of(n), dump(n).replace(b'"title": "An idea"', b'"title": "x \\udc00"'), "surrogate")
    refused("F2 a lone surrogate in a key", path_of(n), dump(n).replace(b'"title":', b'"ti\\ud800tle": 1, "title":'), "surrogate")
    accepted("F2 a valid surrogate pair (an emoji)", path_of(n), dump(n).replace(b'"title": "An idea"', b'"title": "ok \\ud83d\\ude00"'))
    code, out = cli_lines(p, b'{"\\ud800": 1, "\\ud800": 2}')
    check("1. review: F2 a duplicate surrogate key: one REJECTED line, no crash", code == 1 and one_safe_line(out)
          and out.startswith("REJECTED: duplicate key"), out)
    # F3: untrusted values in diagnostics are escaped and bounded.
    code, out = cli_lines(p, b'{"\\n::error::review-probe-fake-annotation\\n": 1, "\\n::error::review-probe-fake-annotation\\n": 2}')
    check("1. review: F3 a duplicate key carrying a workflow command is escaped onto one line",
          code == 1 and one_safe_line(out) and "\n::error::" not in out, repr(out))
    code, out = cli_lines(p, b'{"\\u001b[31mred": 1, "\\u001b[31mred": 2}')
    check("1. review: F3 an ANSI escape in a key is escaped", code == 1 and one_safe_line(out) and "\x1b" not in out, repr(out))
    code, out = cli_lines(p, b'{"' + b"k" * 9000 + b'": 1, "' + b"k" * 9000 + b'": 2}')
    check("1. review: F3 a long untrusted value is bounded", code == 1 and one_safe_line(out), len(out))
    # F4: the reviewer's URL lists (probes.py, extra-probes.py) plus spellings around them.
    must_refuse = ['https://localhost/', 'https://localhost./', 'https://127.0.0.1/', 'https://2130706433/',
                   'https://0x7f000001/', 'https://0177.0.0.1/', 'https://127.1/', 'https://%31%32%37.0.0.1/',
                   'https://\uff11\uff12\uff17.\uff10.\uff10.\uff11/', 'https://127.0.0.1\\anything/', 'https://[::1]/',
                   'https://[::ffff:127.0.0.1]/', 'https://user@example.com/', 'https://example.com:bad/',
                   'https://example.internal./', 'https://example.local./', 'https://l\u043ecalhost/', 'https://localhost\u3002/',
                   'https://192.168.1.1/', 'https://0xc0a80101/', 'https://0.0.0.0/', 'https://[::]/', 'https://[fc00::1]/',
                   'https://[fe80::1]/', 'https://[fe80::1%25eth0]/', 'https://[2002:7f00:1::]/', 'https://[::127.0.0.1]/',
                   'https:\\\\localhost/', 'https:/localhost', 'https:localhost', 'HTTPS://LOCALHOST/', 'https://a.home.arpa/',
                   'https://example.com:0/', 'https://example.com:65536/', 'https://[2606:4700:4700::1111', 'https://intranet/',
                   'https://ex..ample.com/', 'https://-a.example.com/', 'http://example.com/', 'javascript://x.example.com/']
    must_accept = ['https://example.com/x', 'https://[2606:4700:4700::1111]/', 'https://8.8.8.8/', 'https://[::ffff:8.8.8.8]/',
                   'https://xn--bcher-kva.example/', 'https://example.com:443/a', 'See https://example.com.',
                   '(https://arxiv.org/abs/1310.0017v2)', 'https://doi.org/10.1007/s00220-016-2575-1']
    wrong = []
    for u in must_refuse:
        try:
            form.string(u, "x", 500, prose=True)
            wrong.append(("accepted", u))
        except form.FormError:
            pass
    for u in must_accept:
        try:
            form.string(u, "x", 500, prose=True)
        except form.FormError as e:
            wrong.append(("refused", u, str(e)))
    check(f"1. review: F4 {len(must_refuse)} local, private or malformed links refused; {len(must_accept)} public ones accepted",
          not wrong, wrong)
    for t_ in ("QPCP/../../.ssh/id_rsa", "QPCP//Proofs/S031.lean", "a/./b", ".hidden/x", "x/", "/abs/path", "has space"):
        refused(f"F4 the attempt target {t_!r}", p, dump(attempt("a1", steps=[dict(a["steps"][0], target=t_)])), "target")
    for t_ in ("QPCP.Proofs.S031", "QPCP/Proofs/S031.lean", "S031", "foo_bar'"):
        accepted(f"F4 the attempt target {t_!r}", p, dump(attempt("a1", steps=[dict(a["steps"][0], target=t_)])))
    an = dict(attempt("an1"), type="attempt-note", narrative="It timed out.", provenance=PROV)
    code, out = cli_lines(path_of(an), dump(an))
    check("1. review: an attempt-note is accepted and held for the curator", code == 0 and "held for the curator" in out, out)
    r_old = rec("resolution", "z1", dispute="dispute/d1.r1", decision="upheld", basis="b")
    refused("S1 the old, unnamed decision `upheld`", path_of(r_old), dump(r_old), "objection")
    r_mix = rec("resolution", "z1", dispute="dispute/d1.r1", decision="claim-supported", basis="b")
    refused("S1 a claim decision on a dispute", path_of(r_mix), dump(r_mix), "objection")

    # Reporting is total: random mutations and random bytes through main(), never validate() alone.
    rng = random.Random(17920261129)
    bad = []
    seeds = [dump(x) for x in (a, n, k)]
    for i in range(1500):
        b = bytearray(rng.choice(seeds))
        for _ in range(rng.randint(1, 6)):
            j = rng.randrange(len(b))
            b[j] = rng.randrange(256)
        code, out = cli_lines(rng.choice([p, path_of(n), path_of(k)]), bytes(b))
        if code not in (0, 1) or not one_safe_line(out):
            bad.append(bytes(b)[:80])
    for i in range(500):
        data = bytes(rng.randrange(256) for _ in range(rng.randint(0, 300)))
        code, out = cli_lines(p, data)
        if code != 1 or not one_safe_line(out):
            bad.append(data[:80])
    check("1. review: 2,000 mutated records and random byte strings through main(): exactly one bounded "
          "printable-ASCII line and exit 0 or 1, every time (seed 17920261129)", not bad, bad[:3])


def main():
    print("Research records: the form (scripts/research_form.py)")
    try:
        test_form()
    except Exception as e:  # a crash is a failure, never a skip
        import traceback
        traceback.print_exc()
        check("the test ran to completion", False, repr(e))
    print(f"{'FAILED' if fails else 'passed'}: {fails} failure(s)")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
