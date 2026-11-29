#!/usr/bin/env python3
"""Research records (lanes addendum, #176): the form validator and the state reducer.

    python3 -I tests/test_research.py

  1. scripts/research_form.py accepts well-formed records of every type and refuses,
     with a reason: bad bytes (size, BOM, CR, tab, invalid UTF-8, control and direction
     characters), bad JSON (duplicate keys, NaN, floats, huge integers, deep nesting),
     unknown or missing keys, a path that disagrees with the record, non-https or
     private-host links, malformed references, a wrong attestation, and any free prose in
     an attempt log. Only the attempt log is machine-admissible.
  2. scripts/research_state.py implements every R1 trace of the addendum.
  3. Randomized (fixed seed, printed): over random event sequences, a withdrawn,
     superseded, redacted or conflicting record is never builder-eligible; eligibility
     implies every stated condition; dispute and needs-reassessment are computed
     independently; the result does not depend on the order of events that share no
     subject; the reducer is deterministic.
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
state = load("research_state")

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
               rec("admin", "m3", action="repair-conflict", subject="dispute/d1.r1", blob="c" * 40, reason="the first blob"),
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


# ------------------------------------------------------------------ 2. R1 traces

ROLES = {"owners": {"101": "alice", "102": "alice", "201": "bob", "301": "carol", "900": "maint", "901": "maint"},
         "maintainer_owner": "maint", "maintainer_operated": ["901"], "maintainers": ["900"],
         "qualified": ["777"], "policy": "qpcp-check/0-calibration"}


class Log:
    def __init__(self):
        self.events = []

    def add(self, author, r, blob=None):
        valid(r)
        blob = blob or ("%040x" % (len(self.events) + 1))
        self.events.append({"seq": len(self.events), "author": author, "blob": blob, "record": r})
        return blob

    def state(self, core=True):
        return state.reduce(copy.deepcopy(self.events), ROLES, core_accepted=core)


def setup_confirmed_note():
    """A map entry and a note citing it, each confirmed by an eligible checker (carol)."""
    L = Log()
    mb = L.add("201", map_entry("m1"))
    L.add("301", check_rec("km1", "map-entry/m1.r1", mb, {"C1": "confirmed", "C2": "confirmed"}))
    nb = L.add("101", note("n1", maps=["map-entry/m1.r1"]))
    L.add("301", check_rec("kn1", "idea-note/n1.r1", nb, {"C1": "confirmed"}))
    return L, nb


def test_traces():
    L, nb = setup_confirmed_note()
    s = L.state()["states"]["idea-note/n1"]
    check("2. baseline: a confirmed note under an accepted core is builder-eligible", s["builder_eligible"], s)

    L, nb = setup_confirmed_note()
    L.add("101", rec("withdrawal", "w1", subject="idea-note/n1.r1", reason="no longer pursued"))
    s = L.state()["states"]["idea-note/n1"]
    check("2. R1-1 confirmed then withdrawn: withdrawn, not eligible, its history kept",
          s["lifecycle"] == "withdrawn" and not s["builder_eligible"] and "r1" in s["history"], s)

    L, nb = setup_confirmed_note()
    L.add("101", note("n1", rev=2, maps=["map-entry/m1.r1"]))
    s = L.state()["states"]["idea-note/n1"]
    check("2. R1-2 confirmed then revised: revision 2 has no coverage and is not eligible",
          s["revision"] == 2 and s["coverage"] == "none" and not s["builder_eligible"], s)

    L, nb = setup_confirmed_note()
    L.add("201", rec("dispute", "d1", subject={"ref": "idea-note/n1.r1", "blob": nb}, claims=["C1"], reason="r",
                     provenance=PROV))
    L.add("201", map_entry("m1", rev=2))
    s = L.state()["states"]["idea-note/n1"]
    check("2. R1-3 dispute open, then its map input changes: disputed AND needs reassessment",
          s["disputed"] and s["needs_reassessment"] and not s["builder_eligible"], s)

    L, nb = setup_confirmed_note()
    L.add("201", rec("dispute", "d1", subject={"ref": "idea-note/n1.r1", "blob": nb}, claims=["C1"], reason="r",
                     provenance=PROV))
    L.add("301", check_rec("kn2", "idea-note/n1.r1", nb, {"C1": "confirmed"}))
    s = L.state()["states"]["idea-note/n1"]
    check("2. R1-4 dispute open, then a recheck confirms: still disputed", s["disputed"] and not s["builder_eligible"], s)
    L.add("777", rec("resolution", "z1", dispute="dispute/d1.r1", decision="objection-rejected", basis="b"))
    s = L.state()["states"]["idea-note/n1"]
    check("2. ... and a qualified person's resolution clears it", not s["disputed"] and s["builder_eligible"], s)

    L, nb = setup_confirmed_note()
    L.add("201", rec("dispute", "d1", subject={"ref": "idea-note/n1.r1", "blob": nb}, claims=["C1"], reason="r",
                     provenance=PROV))
    L.add("900", rec("admin", "m1", action="close-dispute", subject="dispute/d1.r1", reason="no expertise"))
    s = L.state()["states"]["idea-note/n1"]
    check("2. R1-5 administrative closure: not disputed, closed administratively, not eligible",
          not s["disputed"] and s["closed_administratively"] and not s["builder_eligible"], s)

    L = Log()
    nb = L.add("101", note("n1"))
    L.add("102", check_rec("k1", "idea-note/n1.r1", nb, {"C1": "confirmed"}))
    s = L.state()["states"]["idea-note/n1"]
    check("2. R1-6 the same owner checks through a second account: ineligible, no coverage", s["coverage"] == "none", s)

    L = Log()
    nb = L.add("900", note("n1"))
    L.add("901", check_rec("k1", "idea-note/n1.r1", nb, {"C1": "confirmed"}))
    s = L.state()["states"]["idea-note/n1"]
    check("2. R1-7 a maintainer-operated agent checks the maintainer's note: ineligible", s["coverage"] == "none", s)

    for first, second in (("confirmed", "unsupported"), ("unsupported", "confirmed")):
        L = Log()
        nb = L.add("101", note("n1"))
        L.add("201", check_rec("k1", "idea-note/n1.r1", nb, {"C1": first}))
        L.add("301", check_rec("k2", "idea-note/n1.r1", nb, {"C1": second}))
        s = L.state()["states"]["idea-note/n1"]
        check(f"2. R1-8 two eligible checks disagree ({first} first): disputed, whichever came first",
              s["disputed"] and s["conflicting_claims"] == ["C1"] and not s["builder_eligible"], s)

    L, nb = setup_confirmed_note()
    L.add("201", note("x1", supersedes="idea-note/n1.r1"))
    out = L.state()
    s = out["states"]["idea-note/n1"]
    check("2. R1-9 another account's `supersedes` is ignored and reported",
          s["lifecycle"] == "active" and any("supersedes" in r for r in out["reports"]), out["reports"])
    L.add("101", note("n2", supersedes="idea-note/n1.r1"))
    s = L.state()["states"]["idea-note/n1"]
    check("2. ... while the author's own supersedes it: superseded, not eligible",
          s["lifecycle"] == "superseded" and not s["builder_eligible"], s)

    L, nb = setup_confirmed_note()
    L.add("101", note("n1", maps=["map-entry/m1.r1"]), blob="f" * 40)
    out = L.state()
    s = out["states"]["idea-note/n1"]
    check("2. R1-10 the same id and revision with two blobs: conflict, not eligible",
          s["lifecycle"] == "conflict" and not s["builder_eligible"], s)

    L = Log()
    ab = L.add("201", map_entry("a"))
    L.add("301", check_rec("ka", "map-entry/a.r1", ab, {"C1": "confirmed", "C2": "confirmed"}))
    L.add("900", rec("snapshot", "s1", action="add", entry="map-entry/a.r1", reason="core"))
    L.add("201", map_entry("b"))
    L.add("900", rec("snapshot", "s2", action="replace", entry="map-entry/b.r1", replaces="map-entry/a.r1", reason="x"))
    out = L.state()
    st = out["states"]
    check("2. R1-11 a snapshot replacement by an unconfirmed entry: refused; the old one stays",
          st["map-entry/a"]["in_snapshot"] and not st["map-entry/b"]["in_snapshot"]
          and st["map-entry/a"]["lifecycle"] == "active", out["reports"])

    L = Log()
    ab = L.add("201", map_entry("a"))
    L.add("301", check_rec("ka", "map-entry/a.r1", ab, {"C1": "confirmed", "C2": "confirmed"}))
    L.add("900", rec("snapshot", "s1", action="add", entry="map-entry/a.r1", reason="core"))
    check("2. a confirmed entry enters the snapshot", L.state()["states"]["map-entry/a"]["in_snapshot"])
    L.add("101", rec("dispute", "d1", subject={"ref": "map-entry/a.r1", "blob": ab}, claims=["C2"], reason="r",
                     provenance=PROV))
    st = L.state()["states"]["map-entry/a"]
    check("2. R1-12 a snapshot entry later disputed drops out of the current snapshot", not st["in_snapshot"], st)

    L, nb = setup_confirmed_note()
    roles = dict(ROLES, policy="qpcp-check/1")
    s = state.reduce(L.events, roles, core_accepted=True)["states"]["idea-note/n1"]
    check("2. R1-13 checked under an older policy: needs reassessment, not eligible",
          s["needs_reassessment"] and not s["builder_eligible"], s)

    L, nb = setup_confirmed_note()
    L.add("900", rec("admin", "m1", action="redact", subject="idea-note/n1.r1", reason="a secret"))
    s = L.state()["states"]["idea-note/n1"]
    check("2. R1-14 redaction after confirmation: redacted, tombstone, not eligible",
          s["lifecycle"] == "redacted" and s["publication"] == "tombstone" and not s["builder_eligible"], s)

    L, nb = setup_confirmed_note()
    s = L.state(core=False)["states"]["idea-note/n1"]
    check("2. R1-15 everything but the core: not eligible, for that reason alone",
          not s["builder_eligible"] and s["blocking_reasons"] == ["the stage 0 core is not accepted"], s)

    L = Log()
    L.add("301", check_rec("k1", "idea-note/ghost.r1", "c" * 40, {"C1": "confirmed"}))
    out = L.state()
    check("2. a check of a missing record is an orphan and changes nothing",
          out["states"] == {} and any("orphan" in r for r in out["reports"]), out)

    L = Log()
    nb = L.add("101", note("n1", maps=["map-entry/never.r1"]))
    L.add("201", check_rec("k1", "idea-note/n1.r1", nb, {"C1": "confirmed"}))
    s = L.state()["states"]["idea-note/n1"]
    check("2. a note citing a missing map entry: needs reassessment (fail closed)",
          s["needs_reassessment"] and "missing" in " ".join(s["reassessment_reasons"]), s)

    L, nb = setup_confirmed_note()
    L.add("201", rec("withdrawal", "w1", subject="idea-note/n1.r1", reason="not mine"))
    s = L.state()["states"]["idea-note/n1"]
    check("2. a withdrawal by someone other than the author is ignored", s["lifecycle"] == "active", s)

    L, nb = setup_confirmed_note()
    L.add("201", rec("resolution", "z1", dispute="dispute/d1.r1", decision="objection-upheld", basis="b"))
    L.add("101", rec("admin", "m1", action="redact", subject="idea-note/n1.r1", reason="x"))
    out = L.state()
    check("2. resolutions and admin actions from unauthorized accounts are ignored and reported",
          out["states"]["idea-note/n1"]["lifecycle"] == "active" and len(out["reports"]) >= 2, out["reports"])

    L = Log()
    nb = L.add("101", note("n1", claims=("C1", "C2")))
    L.add("201", check_rec("k1", "idea-note/n1.r1", nb, {"C1": "confirmed"}))
    s = L.state()["states"]["idea-note/n1"]
    check("2. a partial check: coverage partial, the open claim listed, outcome none",
          s["coverage"] == "partial" and s["open_claims"] == ["C2"] and s["outcome"] == "none", s)
    L.add("301", check_rec("k2", "idea-note/n1.r1", nb, {"C2": "unknown"}))
    s = L.state()["states"]["idea-note/n1"]
    check("2. a continuation by another eligible account completes it, unknown included: outcome unknown, not eligible",
          s["coverage"] == "complete" and s["outcome"] == "unknown" and not s["builder_eligible"], s)

    L = Log()
    nb = L.add("101", note("n1"))
    L.add("900", rec("admin", "m1", action="block-reviewer", account="201", reason="under investigation"))
    L.add("201", check_rec("k1", "idea-note/n1.r1", nb, {"C1": "confirmed"}))
    s = L.state()["states"]["idea-note/n1"]
    check("2. a blocked reviewer's check does not count", s["coverage"] == "none", s)

    L = Log()
    nb = L.add("101", note("n1", coauthors=["201"]))
    L.add("201", check_rec("k1", "idea-note/n1.r1", nb, {"C1": "confirmed"}))
    s = L.state()["states"]["idea-note/n1"]
    check("2. a co-author's check does not count", s["coverage"] == "none", s)


# ------------------------------------------------------------------ 3. randomized invariants

def random_events(rng, n):
    L = Log()
    accounts = ["101", "102", "201", "301", "900", "901", "777"]
    blobs = {}
    for i in range(n):
        who = rng.choice(accounts)
        kind = rng.choice(["note", "note", "map", "map", "check", "check", "check", "check", "check", "dispute",
                           "withdraw", "admin", "resolution", "supersede", "revise", "snapshot", "snapshot"])
        nid = f"n{rng.randint(1, 3)}"
        mid = f"m{rng.randint(1, 2)}"
        try:
            if kind in ("note", "map", "revise"):
                key = {"note": ("idea-note", nid, 1), "map": ("map-entry", mid, 1), "revise": ("idea-note", nid, 2)}[kind]
                if key in blobs and rng.random() > 0.05:
                    continue           # mostly no re-adds: a re-add with a new blob is a (rare) integrity conflict
                r = (note(nid, maps=[f"map-entry/{mid}.r1"] if rng.random() < 0.5 else [], claims=("C1", "C2"))
                     if kind == "note" else map_entry(mid) if kind == "map"
                     else note(nid, rev=2, claims=("C1", "C2")))
                blobs[key] = L.add(who if who not in ("201", "301") else "101", r)
            elif kind == "check" and blobs:
                (t, rid, rv), b = rng.choice(sorted(blobs.items()))
                v = {c: rng.choice(["confirmed"] * 6 + ["unsupported", "unknown"])
                     for c in (["C1", "C2"] if rng.random() < 0.7 else rng.sample(["C1", "C2"], 1))}
                checker = rng.choice(["201", "301", "201", "301", who])
                L.add(checker, check_rec(f"k{i}", f"{t}/{rid}.r{rv}", b, v,
                                         policy="qpcp-check/0-calibration" if rng.random() < 0.85 else "qpcp-check/old"))
            elif kind == "dispute" and blobs:
                (t, rid, rv), b = rng.choice(sorted(blobs.items()))
                L.add(who, rec("dispute", f"d{i}", subject={"ref": f"{t}/{rid}.r{rv}", "blob": b}, claims=["C1"],
                               reason="r", provenance=PROV))
            elif kind == "withdraw":
                L.add(who, rec("withdrawal", f"w{i}", subject=f"idea-note/{nid}.r1", reason="r"))
            elif kind == "admin":
                a = rng.choice(["redact", "close-dispute", "block-reviewer", "withdraw"])
                if a == "block-reviewer":
                    L.add(who, rec("admin", f"m{i}", action=a, account=rng.choice(accounts), reason="r"))
                else:
                    subj = f"idea-note/{nid}.r1" if a != "close-dispute" else f"dispute/d{rng.randint(0, i)}.r1"
                    L.add(who, rec("admin", f"m{i}", action=a, subject=subj, reason="r"))
            elif kind == "resolution":
                L.add(who, rec("resolution", f"z{i}", dispute=f"dispute/d{rng.randint(0, i)}.r1",
                               decision="objection-rejected", basis="b"))
            elif kind == "supersede":
                L.add(who, note(f"s{i}", supersedes=f"idea-note/{nid}.r1"))
            elif kind == "snapshot":
                L.add("900" if rng.random() < 0.8 else who,
                      rec("snapshot", f"p{i}", action="add", entry=f"map-entry/{mid}.r1", reason="r"))
        except form.FormError:
            pass
    return L


def test_random():
    seed = 20261129
    rng = random.Random(seed)
    print(f"  (seed {seed})")
    bad = []
    for trial in range(400):
        L = random_events(rng, rng.randint(1, 30))
        core = rng.random() < 0.8
        out = state.reduce(copy.deepcopy(L.events), ROLES, core_accepted=core)
        again = state.reduce(copy.deepcopy(L.events), ROLES, core_accepted=core)
        if out != again:
            bad.append((trial, "not deterministic"))
        shuffled = copy.deepcopy(L.events)
        rng.shuffle(shuffled)          # seq numbers are kept: the reducer orders by seq, not by list position
        if state.reduce(shuffled, ROLES, core_accepted=core) != out:
            bad.append((trial, "depends on list order rather than ledger order"))
        for sid, s in out["states"].items():
            if s["lifecycle"] in ("withdrawn", "superseded", "redacted", "conflict") and s["builder_eligible"]:
                bad.append((trial, sid, "eligible while " + s["lifecycle"]))
            if s["builder_eligible"] and not (s["type"] == "idea-note" and s["coverage"] == "complete"
                                               and s["outcome"] == "confirmed" and not s["disputed"]
                                               and not s["needs_reassessment"] and not s["closed_administratively"]
                                               and core):
                bad.append((trial, sid, "eligible without every condition"))
            if s["outcome"] != "none" and s["coverage"] != "complete":
                bad.append((trial, sid, "an outcome before coverage is complete"))
            if s["in_snapshot"] and (s["disputed"] or s["outcome"] != "confirmed" or s["lifecycle"] != "active"):
                bad.append((trial, sid, "in the snapshot without being confirmed, undisputed and active"))
    check("3. 400 random sequences: never eligible when withdrawn, superseded, redacted or conflicting; eligibility "
          "implies every condition; no outcome before complete coverage; snapshot entries confirmed and undisputed; "
          "deterministic; ordered by the ledger, not the list", not bad, bad[:5])


def main():
    print("Research records: the form and the state reducer")
    try:
        test_form()
        test_traces()
        test_random()
    except Exception as e:  # a crash is a failure, never a skip
        import traceback
        traceback.print_exc()
        check("the test ran to completion", False, repr(e))
    print(f"{'FAILED' if fails else 'passed'}: {fails} failure(s)")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
