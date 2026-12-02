#!/usr/bin/env python3
"""The API request meter (scripts/api_meter.py, #263) is measurement only. No network.

    python3 -I tests/test_api_meter.py

  1. Endpoint families and failure classes: numbers, hashes, paths and label
     names become placeholders; only state= and labels= are kept; primary,
     secondary and other 403s are told apart by headers or fixed phrases.
  2. triage.py against the stand-in gh (tests/fake_gh.py behind a shim that
     also answers `gh api rate_limit`): a claim, a second claim, a sweep, a
     fault, the usage text, a settled-step pull request closed and a merge
     closing a duplicate. With QPCP_API_METER=1 the run's requests are
     counted (one per stand-in call, by method and family) with the budget
     read at the start and the end, on one stderr line and in the step
     summary; no token and no comment text appear in either.
  3. The same scenarios with the meter off, on, and broken (missing; raising
     or exiting at import; raising or exiting in every function; the budget
     read failing, returning garbage or hanging; the step summary a
     directory): stdout, exit codes and the stand-in's full request log and
     final state are identical to the meter being off.
  4. build_status.py's usage and missing-token exits are the same with the
     meter off, on, broken and missing (no network: no token in the child).
     build_status.api and api_one with urlopen stood in: pages, a 403 then
     200 retry, a URLError: the same results, exceptions and sleeps with the
     meter off, on and broken; with it on, every attempt is counted with its
     status and x-ratelimit headers, and the budget reading is taken.
  5. The existing claims test passes unchanged with QPCP_API_METER=1.
  6. The workflows that run triage.py check out the meter and turn it on;
     status.yml turns it on for build_status.py; gh is never given --include.
"""

import contextlib
import email.message
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
import hermetic_git  # noqa: E402

hermetic_git.isolate()
fails = 0
NOW = 1_800_000_000
H = 3600
TOKEN = "tok-SECRET-not-a-real-token-123"


def check(desc, okay, detail=""):
    global fails
    fails += not okay
    print(f"  {'ok  ' if okay else 'FAIL'}  {desc}" + ("" if okay else f": {str(detail)[:900]}"))


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def iso(t):
    import time
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))


def issue(n, title, labels=("step",), assignees=(), comments=()):
    return {"number": n, "title": title, "state": "open", "created_at": iso(NOW - 100 * H),
            "labels": [{"name": l} for l in labels], "assignees": [{"login": a} for a in assignees],
            "comments": [{"id": cid, "user": {"login": who}, "body": body, "created_at": iso(t)}
                         for cid, who, body, t in comments]}


# ------------------------------------------------------------------ 1. families and classes

def part1():
    m = load(ROOT / "scripts" / "api_meter.py", "meter_unit")
    fam = {
        "issues/12/comments?per_page=100": "issues/{n}/comments",
        "issues?state=all&labels=step&per_page=100": "issues?labels=step&state=all",
        "issues/7/labels/claimed": "issues/{n}/labels/{name}",
        "contents/QPCP/Proofs/S031.lean?ref=main": "contents/{path}",
        "commits/" + "a" * 40 + "/pulls": "commits/{sha}/pulls",
        "https://api.github.com/repos/o/r/pulls?state=open&per_page=100": "pulls?state=open",
        "https://api.github.com/repositories/123/issues?state=all&per_page=100&page=3": "issues?state=all",
        "repos/o/r/pulls/5/files?per_page=100": "pulls/{n}/files",
        "issues?labels=Weird%20Label": "issues?labels={x}",
    }
    got = {k: m.family(k) for k in fam}
    check("1. endpoint families: placeholders for numbers, hashes, paths, labels; only state= and labels= kept",
          got == fam, {k: v for k, v in got.items() if v != fam[k]})
    cases = [((200,), "ok"), ((404,), "not-found"), ((502,), "http-5xx"), ((None,), "transport"),
             ((403, "gh: API rate limit exceeded for installation ID 1 (HTTP 403)"), "primary"),
             ((403, "gh: You have exceeded a secondary rate limit. (HTTP 403)"), "secondary"),
             ((403, "", {"remaining": "0"}), "primary"), ((429, "", {"retry-after": "60"}), "secondary"),
             ((403, "gh: Resource not accessible by integration (HTTP 403)"), "forbidden"),
             ((None, "gh: API rate limit exceeded for installation ID 1"), "primary"),
             ((None, "You have exceeded a secondary rate limit"), "secondary"),
             ((None, "error connecting to api.github.com"), "transport")]
    bad = [(a, want, m.classify(*a)) for a, want in cases if m.classify(*a) != want]
    check("1. failure classes: primary, secondary and other 403s told apart", not bad, bad)
    m._meter = m.Meter("triage claim-comment", "gh")  # no budget read: no gh is run here
    m.note_gh("GET", "issues?state=all&labels=step&per_page=100", True, 0, json.dumps([[1, 2], [3], []]), "", 0.1)
    m.note_gh("GET", "issues/5/comments?per_page=100", True, 1, "", "gh: Server Error (HTTP 502)", 0.1)
    m.note_gh("POST", "issues/5/comments", False, 0, '{"id": 1}', "", 0.1)
    m.note_gh("GET", "issues/5", False, 0, "not json at all", "", 0.1)
    s = m._meter.summary("returned 0")
    check("1. a paginated success counts one request per page; a failed paginated call counts one and marks inexact",
          s["requests"] == 6 and s["calls"] == 4 and s["requests_exact"] is False
          and s["by_family"]["GET issues?labels=step&state=all"]["requests"] == 3
          and s["by_family"]["GET issues?labels=step&state=all"]["calls"] == 1
          and s["by_family"]["GET issues/{n}/comments"]["status"] == {"502": 1}
          and s["failures"] == {"http-5xx": 1} and s["by_method"] == {"GET": 5, "POST": 1}, s)


# ------------------------------------------------------------------ 2-3. triage.py, stand-in gh

SHIM = """#!/bin/sh
if [ "$1" = api ] && [ "$2" = rate_limit ]; then
  case "$METER_RL" in
    ok) echo '{"resources":{"core":{"limit":1000,"used":%USED%,"remaining":%REM%,"reset":1800003600}},"rate":{}}'; exit 0 ;;
    fail) echo 'gh: Server Error (HTTP 500)' >&2; exit 1 ;;
    garbage) echo 'not json'; exit 0 ;;
    hang) sleep 30; exit 0 ;;
  esac
fi
exec %PY% -I %FAKE% "$@"
"""

BROKEN = {
    "missing": None,
    "import raises": "raise RuntimeError('broken meter')\n",
    "import exits": "import sys\nsys.exit(7)\n",
    "every function raises or exits": (
        "def begin(*a, **k):\n    raise SystemExit(5)\n"
        "def note_gh(*a, **k):\n    raise ValueError('x')\n"
        "def note_http(*a, **k):\n    raise SystemExit(6)\n"
        "def end(*a, **k):\n    raise OSError('y')\n"),
    "no functions at all": "X = 1\n",
}


def tree_with(meter_src):
    """A copy of the scripts triage.py needs, with the given api_meter.py (None: no meter file)."""
    t = Path(tempfile.mkdtemp(prefix="meter-tree-"))
    (t / "scripts").mkdir()
    for f in ("scripts/triage.py", "scripts/build_status.py", "steps.json"):
        shutil.copy(ROOT / f, t / f)
    if meter_src is not None:
        (t / "scripts" / "api_meter.py").write_text(meter_src)
    return t


class Env:
    def __init__(self, base, state, root=ROOT, extra=None):
        for i in state.get("issues", {}).values():
            if i.get("state") == "closed" and i.get("closed_at") and "events" not in i:
                i["events"] = [{"event": "closed", "created_at": i["closed_at"]}]
        base.mkdir(parents=True, exist_ok=True)
        self.root, self.state = root, base / "state.json"
        self.state.write_text(json.dumps(state))
        b = base / "bin"
        b.mkdir(exist_ok=True)
        (b / "gh").write_text(SHIM.replace("%PY%", sys.executable).replace("%FAKE%", str(ROOT / "tests" / "fake_gh.py"))
                              .replace("%USED%", "120").replace("%REM%", "880"))
        (b / "gh").chmod(0o755)
        self.summary = base / "step-summary.md"
        self.env = dict(os.environ, PATH=f"{b}:{os.environ['PATH']}", GH_REPO="o/r", GH_TOKEN=TOKEN,
                        FAKE_GH_STATE=str(self.state), QPCP_NOW=str(NOW), GITHUB_STEP_SUMMARY=str(self.summary),
                        GITHUB_RUN_ID="42", GITHUB_WORKFLOW="claim")
        self.env.pop("QPCP_API_METER", None)
        self.env.update(extra or {})

    def call(self, *args):
        before = len(json.loads(self.state.read_text()).get("log", []))
        r = subprocess.run([sys.executable, "-I", str(self.root / "scripts" / "triage.py"), *map(str, args)],
                           env=self.env, capture_output=True, text=True, timeout=120)
        after = len(json.loads(self.state.read_text()).get("log", []))
        return r.stdout, r.returncode, r.stderr, after - before

    def get(self):
        return json.loads(self.state.read_text())


def scenarios(main_repo, old_add, new_add, regular):
    def pr(n, path, state="open", merged_at=None, labels=()):
        return {"number": n, "state": state, "merged_at": merged_at, "user": {"login": "x"},
                "base": {"ref": "main"}, "labels": [{"name": l} for l in labels], "head": {"sha": "h"},
                "files": [{"filename": path, "status": "added"}]}
    pulls = {"200": pr(200, "QPCP/Proofs/S900031.lean", "closed", "2026-11-27T00:00:00Z"),
             "201": pr(201, "QPCP/Proofs/S900031.lean"),
             "202": pr(202, "QPCP/Refutations/S900031.lean"),
             "203": pr(203, "QPCP/Proofs/S900030.lean")}
    prs = {"issues": {str(n): issue(int(n), f"PR {n}", labels=()) for n in pulls}, "pulls": pulls,
           "main_files": ["QPCP/Proofs/S900030.lean", "QPCP/Proofs/S900031.lean"],
           "commit_pulls": {old_add: [{"number": 60, "merged_at": "2026-11-24T00:00:00Z", "base": {"ref": "main"}}],
                            new_add: [{"number": 156, "merged_at": "2026-11-26T17:16:50Z", "base": {"ref": "main"}}]}}
    claims = {"issues": {
        "61": issue(61, f"{regular}: x", comments=[(10, "alice", "/claim", NOW - 60), (11, "bob", "/claim", NOW - 59)]),
        "64": issue(64, "S900064: x", ("step", "claimed"), ["carol"], [(30, "carol", "/claim", NOW - 30 * H)]),
        "65": issue(65, "S900065: x", ("step",), (), [])}}
    return {
        "claims": (claims, [("claim-comment", 61, 10), ("claim-comment", 61, 11), ("sweep",),
                            ("claim-comment", 61, 999), ()], {}),
        "pull requests": (prs, [("pr-opened", 203), ("pr-merged", 200)], {"QPCP_REPO": str(main_repo)}),
    }


def run_all(base, scen, root=ROOT, extra=None):
    """{scenario: ([(stdout, exit code, stderr without meter lines)], final state with its full log)}, raw stderrs."""
    out, raw = {}, {}
    for name, (state, calls, env) in scen.items():
        e = Env(base / name.replace(" ", "-"), json.loads(json.dumps(state)), root, dict(env, **(extra or {})))
        res = [e.call(*c) for c in calls]
        st = e.get()
        out[name] = ([(o, rc, "\n".join(l for l in err.splitlines() if not l.startswith("api-meter:"))) for o, rc, err, _ in res],
                     st)
        raw[name] = (res, e.summary.read_text() if e.summary.is_file() else None)
    return out, raw


def part2_3(base):
    main_repo = base / "main-repo"
    main_repo.mkdir()

    def git(*a):
        return subprocess.run(["git", "-c", "commit.gpgsign=false", "-C", str(main_repo), *a],
                              capture_output=True, text=True, check=True).stdout.strip()
    git("init", "-q", "-b", "main")
    (main_repo / "QPCP" / "Proofs").mkdir(parents=True)
    (main_repo / "QPCP" / "Proofs" / "S900030.lean").write_text("p\n")
    git("add", "-A"); git("commit", "-q", "-m", "old add")
    old_add = git("rev-parse", "HEAD")
    (main_repo / "QPCP" / "Proofs" / "S900031.lean").write_text("x\n")
    git("add", "-A"); git("commit", "-q", "-m", "new add")
    new_add = git("rev-parse", "HEAD")
    regular = next(s["id"] for s in json.loads((ROOT / "steps.json").read_text()) if not s.get("exercise"))
    scen = scenarios(main_repo, old_add, new_add, regular)

    off, raw_off = run_all(base / "off", scen)
    on, raw_on = run_all(base / "on", scen, extra={"QPCP_API_METER": "1", "METER_RL": "ok"})

    # Sanity of the reference run itself: the scenarios do what they are meant to.
    c, p = off["claims"][0], off["pull requests"][0]
    # (carol's lapsed claim on #64 is released by the first claim run, which settles globally: the sweep finds none)
    check("2. reference run: claim, taken, sweep, fault and usage give their usual outputs and exit codes",
          [x[1] for x in c] == [0, 0, 0, 2, 2] and c[0][0] == "claimed\n" and c[1][0] == "taken\n"
          and c[2][0] == "nothing lapsed\n" and c[3][0] == "FAULT: no comment 999 on #61\n"
          and "triage.py claim-comment" in c[4][0], c)
    check("2. reference run: the settled proof is closed and the merge closes the duplicate",
          p[0][:2] == ("closed\n", 0) and p[1][0].startswith("closed #201"), p)

    # 2. Counted.
    lines_ok, counts_ok, detail = True, True, []
    for name, (res, summary) in raw_on.items():
        for args_i, (o, rc, err, n_calls) in enumerate(res):
            ls = [l for l in err.splitlines() if l.startswith("api-meter: {")]
            if len(ls) != 1:
                lines_ok = False
                detail.append((name, args_i, err[-400:]))
                continue
            s = json.loads(ls[0][len("api-meter: "):])
            if s["requests"] != n_calls or s["calls"] != n_calls or sum(s["by_method"].values()) != n_calls:
                counts_ok = False
                detail.append((name, args_i, n_calls, s["requests"], s["by_method"]))
    check("2. one api-meter line per run on stderr", lines_ok, detail)
    check("2. requests counted = requests the stand-in received, per run (rate_limit reads not included)",
          counts_ok, detail)
    first = json.loads([l for l in raw_on["claims"][0][0][2].splitlines() if l.startswith("api-meter: {")][0][11:])
    fams = set(first["by_family"])
    want = {"GET issues/{n}", "GET issues/{n}/comments", "GET issues?labels=step&state=all", "GET issues/{n}/events",
            "POST issues/{n}/assignees", "POST issues/{n}/labels", "POST issues/{n}/comments"}
    check("2. a claim run is counted by method and endpoint family, with status",
          want <= fams and first["who"] == "triage claim-comment" and first["outcome"] == "returned 0"
          and all(set(f["status"]) == {"2xx"} for f in first["by_family"].values()), first)
    check("2. the budget is read at the start and the end with the job's token (GET /rate_limit)",
          first["budget_start"] == {"limit": 1000, "used": 120, "remaining": 880, "reset": 1800003600}
          and first["budget_end"] == first["budget_start"] and first["budget_used_delta"] == 0, first)
    fault = json.loads([l for l in raw_on["claims"][0][3][2].splitlines() if l.startswith("api-meter: {")][0][11:])
    usage = json.loads([l for l in raw_on["claims"][0][4][2].splitlines() if l.startswith("api-meter: {")][0][11:])
    check("2. a fault and the usage text are metered too (the outcome is recorded, not changed)",
          fault["outcome"] == "returned 2" and fault["requests"] == 2 and usage["who"] == "triage"
          and usage["requests"] == 0, (fault, usage))
    merged = json.loads([l for l in raw_on["pull requests"][0][1][2].splitlines() if l.startswith("api-meter: {")][0][11:])
    check("2. pr-merged: listing, files, contents and the close are counted",
          {"GET pulls?state=open", "GET pulls/{n}/files", "GET contents/{path}", "PATCH pulls/{n}"} <= set(merged["by_family"])
          and merged["who"] == "triage pr-merged", merged)
    every = "".join(r[2] for v in raw_on.values() for r in v[0]) + "".join(v[1] or "" for v in raw_on.values())
    check("2. no token, comment text or issue title appears in the meter's output",
          TOKEN not in every and "Claimed by" not in every and "already settled" not in every
          and f"{regular}: x" not in every and "S900031" not in every)
    sm = raw_on["claims"][1] or ""
    check("2. the step summary gets a table per run", sm.count("### API requests: triage") == 5
          and "| `GET issues?labels=step&state=all` | 2 | 2 |" in sm, sm[:900])
    check("2. with the meter off nothing is printed or summarised",
          all("api-meter" not in r[2] for v in raw_off.values() for r in v[0])
          and all(v[1] is None for v in raw_off.values()))

    # 3. Identical with the meter off, on, and broken.
    check("3. meter on: stdout, exit codes, stderr (less the meter line), the request log and state are identical",
          on == off, [k for k in off if on[k] != off[k]])
    variants = []
    for label, src in BROKEN.items():
        variants.append((f"meter file {label}", tree_with(src), {"QPCP_API_METER": "1", "METER_RL": "ok"}))
    real = tree_with((ROOT / "scripts" / "api_meter.py").read_text())
    for mode in ("fail", "garbage"):
        variants.append((f"budget read {mode}", real, {"QPCP_API_METER": "1", "METER_RL": mode}))
    variants.append(("budget read hangs (timeout)", real,
                     {"QPCP_API_METER": "1", "METER_RL": "hang", "QPCP_API_METER_TIMEOUT": "0.3"}))
    d = base / "summary-is-a-directory"
    d.mkdir()
    variants.append(("step summary is a directory", real, {"QPCP_API_METER": "1", "METER_RL": "ok",
                                                           "GITHUB_STEP_SUMMARY": str(d)}))
    variants.append(("QPCP_API_METER set to something other than 1", real, {"QPCP_API_METER": "yes", "METER_RL": "ok"}))
    for i, (label, root, extra) in enumerate(variants):
        got, raw = run_all(base / f"v{i}", scen, root, extra)
        # Stdout, exit codes, request log and state; stderr may carry only meter lines and the one 'unavailable' note.
        same = {k: ([x[:2] for x in got[k][0]], got[k][1]) == ([x[:2] for x in off[k][0]], off[k][1]) for k in off}
        stderr_same = all(got[k][0][j][2] == off[k][0][j][2] for k in off for j in range(len(off[k][0])))
        check(f"3. broken: {label}: same stdout, exit codes, request log and state; stderr differs only by meter notes",
              all(same.values()) and stderr_same, (same, [(got[k][0], off[k][0]) for k in off if not same[k]][:1]))
    garb = run_all(base / "garbage-check", {"claims": scen["claims"]}, real,
                   {"QPCP_API_METER": "1", "METER_RL": "garbage"})[1]["claims"][0][0][2]
    check("3. a failed budget read is noted (its error type), never fatal",
          '"budget_start":{"error":"JSONDecodeError"}' in garb, garb[-500:])


# ------------------------------------------------------------------ 4. build_status, urlopen stood in

class Resp(io.BytesIO):
    def __init__(self, body, headers, status=200):
        super().__init__(json.dumps(body).encode())
        self.status = status
        self.headers = email.message.Message()
        for k, v in headers.items():
            self.headers[k] = v

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def rl(remaining, resource="core"):
    return {"x-ratelimit-limit": "1000", "x-ratelimit-remaining": str(remaining), "x-ratelimit-used": str(1000 - remaining),
            "x-ratelimit-reset": "1800003600", "x-ratelimit-resource": resource}


def scripted():
    """A fresh stand-in for urlopen: (opener, list of URLs requested, auth headers seen)."""
    sent, auth = [], []
    attempts = {}
    base = "https://api.github.com/repos/o/r"

    def opener(req, timeout=60):
        url = req.full_url
        sent.append(url)
        auth.append(req.get_header("Authorization"))
        if url == "https://api.github.com/rate_limit":
            return Resp({"resources": {"core": {"limit": 1000, "used": 50, "remaining": 950, "reset": 1800003600}}},
                        rl(950))
        if url == f"{base}/pulls?state=open&per_page=100":
            return Resp([{"number": 1}], dict(rl(900), Link=f'<{base}/pulls?state=open&per_page=100&page=2>; rel="next"'))
        if url == f"{base}/pulls?state=open&per_page=100&page=2":
            return Resp([{"number": 2}], rl(899))
        if url == f"{base}/issues/5/comments?per_page=100":
            attempts[url] = attempts.get(url, 0) + 1
            if attempts[url] == 1:
                h = email.message.Message()
                for k, v in rl(0).items():
                    h[k] = v
                raise urllib.error.HTTPError(url, 403, "rate limited", h, io.BytesIO(b"{}"))
            return Resp([{"id": 9}], rl(898))
        if url == f"{base}/commits/{'b' * 40}":
            return Resp({"author": {"login": "z"}}, rl(897))
        if url == f"{base}/releases?per_page=100":
            raise urllib.error.URLError("connection refused")
        raise AssertionError(f"unexpected {url}")
    return opener, sent, auth


def drive(bs):
    """Call the API helpers as main() does; returns what each gave (value or exception)."""
    out = []
    for f, a in ((bs.api, ("/pulls?state=open",)), (bs.api, ("/issues/5/comments",)),
                 (bs.api_one, (f"/commits/{'b' * 40}",)), (bs.api, ("/releases",))):
        try:
            out.append(("value", f(*a, TOKEN, "o/r")))
        except Exception as e:
            out.append(("raised", type(e).__name__, str(e)))
    return out


def part4(base):
    real_open = urllib.request.urlopen
    import time as time_mod
    real_sleep = time_mod.sleep
    results = {}
    try:
        for label, root, meter in (("off", ROOT, None), ("on", ROOT, "1"),
                                   ("broken", tree_with(BROKEN["every function raises or exits"]), "1"),
                                   ("missing", tree_with(None), "1")):
            if meter:
                os.environ["QPCP_API_METER"] = meter
            else:
                os.environ.pop("QPCP_API_METER", None)
            os.environ["GH_TOKEN"] = TOKEN
            summary = base / f"bs-summary-{label}.md"
            os.environ["GITHUB_STEP_SUMMARY"] = str(summary)
            opener, sent, auth = scripted()
            sleeps = []
            urllib.request.urlopen = opener
            time_mod.sleep = sleeps.append
            bs = load(root / "scripts" / "build_status.py", f"bs_{label}")
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                bs._metered("begin", "build_status", "http")
                got = drive(bs)
                bs._metered("end", 0)
            urllib.request.urlopen, time_mod.sleep = real_open, real_sleep
            results[label] = (got, sleeps, [u for u in sent if not u.endswith("/rate_limit")], err.getvalue(),
                              summary.read_text() if summary.is_file() else None, sent, auth)
    finally:
        urllib.request.urlopen, time_mod.sleep = real_open, real_sleep
        for k in ("QPCP_API_METER", "GITHUB_STEP_SUMMARY"):
            os.environ.pop(k, None)
    off = results["off"]
    check("4. reference: pages joined, 403 then 200 retried after one sleep, URLError raised",
          off[0][0] == ("value", [{"number": 1}, {"number": 2}]) and off[0][1] == ("value", [{"id": 9}])
          and off[0][3][:2] == ("raised", "URLError") and off[1] == [5], off[:2])
    for label in ("on", "broken", "missing"):
        r = results[label]
        check(f"4. build_status meter {label}: same results, exceptions, sleeps and API requests as off",
              r[0] == off[0] and r[1] == off[1] and r[2] == off[2], (r[:3], off[:3]))
    on = results["on"]
    line = [l for l in on[3].splitlines() if l.startswith("api-meter: {")]
    s = json.loads(line[0][11:]) if len(line) == 1 else {}
    check("4. every attempt counted, with status and the x-ratelimit headers",
          s.get("requests") == 6 and s.get("retries") == 1
          and s.get("by_family", {}).get("GET issues/{n}/comments", {}).get("status") == {"403": 1, "200": 1}
          and s.get("by_family", {}).get("GET releases", {}).get("status") == {"transport": 1}
          and s.get("failures") == {"primary": 1, "transport": 1}
          and s.get("remaining_min") == {"core": 0} and s.get("headers_last", {}).get("core", {}).get("remaining") == "897"
          and s.get("who") == "build_status", s or on[3])
    check("4. the budget is read at the start and the end with the same token (not counted as a request)",
          s.get("budget_start") == {"limit": 1000, "used": 50, "remaining": 950, "reset": 1800003600}
          and on[5].count("https://api.github.com/rate_limit") == 2 and set(on[6]) == {f"Bearer {TOKEN}"}, (s, on[5]))
    check("4. no token in the meter's output; the step summary written",
          TOKEN not in on[3] and on[4] is not None and TOKEN not in on[4] and "GET pulls?state=open" in on[4])
    check("4. with the meter off no budget read and nothing printed",
          "rate_limit" not in " ".join(off[5]) and off[3] == "" and off[4] is None, off[3:6])


def part4_main(base):
    """build_status.py run as the status workflow runs it, on paths that end before any request."""
    env0 = {k: v for k, v in os.environ.items()
            if k not in ("GH_TOKEN", "GITHUB_TOKEN", "GITHUB_REPOSITORY", "QPCP_API_METER", "GITHUB_STEP_SUMMARY")}
    record = base / "record.json"
    record.write_text("{}")
    cases = {"usage": [], "no token": [str(base / "out.json"), str(record)]}
    roots = {"off": (ROOT, None), "on": (ROOT, "1"), "broken": (tree_with(BROKEN["every function raises or exits"]), "1"),
             "missing": (tree_with(None), "1")}
    got = {}
    for label, (root, meter) in roots.items():
        for case, args in cases.items():
            env = dict(env0, **({"QPCP_API_METER": meter} if meter else {}))
            r = subprocess.run([sys.executable, str(root / "scripts" / "build_status.py"), *args], env=env,
                               capture_output=True, text=True, timeout=60)
            got[label, case] = (r.stdout.replace(str(root), "<root>"), r.returncode,
                                "\n".join(l for l in r.stderr.splitlines() if not l.startswith("api-meter:")), r.stderr)
    for case in cases:
        off = got["off", case][:3]
        check(f"4. build_status.py {case}: same stdout, exit code and stderr (less meter lines) with the meter off, on, "
              "broken and missing", all(got[l, case][:3] == off for l in roots) and off[1] == 2,
              {l: got[l, case][:3] for l in roots})
    line = [l for l in got["on", "no token"][3].splitlines() if l.startswith("api-meter: {")]
    s = json.loads(line[0][11:]) if len(line) == 1 else {}
    check("4. build_status.py with no token: metered (no budget read possible, none attempted), outcome returned 2",
          s.get("outcome") == "returned 2" and s.get("requests") == 0 and s.get("budget_start") == {"error": "no token"},
          got["on", "no token"][3][-600:])


# ------------------------------------------------------------------ 5-6. existing test, workflows

def part5():
    r = subprocess.run([sys.executable, "-I", str(ROOT / "tests" / "test_claims.py")], capture_output=True, text=True,
                       env=dict(os.environ, QPCP_API_METER="1"), timeout=1800)
    check("5. tests/test_claims.py passes unchanged with QPCP_API_METER=1",
          r.returncode == 0 and "passed: 0 failure(s)" in r.stdout
          and not any(l.startswith("  FAIL") for l in r.stdout.splitlines()),
          [l for l in r.stdout.splitlines() if "FAIL" in l][:5] or r.stdout[-600:] + r.stderr[-300:])


def part6():
    wf = ROOT / ".github" / "workflows"
    for name in ("claim.yml", "expire-claims.yml", "triage.yml"):
        t = (wf / name).read_text()
        check(f"6. {name} runs triage.py, checks out scripts/api_meter.py and sets QPCP_API_METER=1",
              "scripts/triage.py" in t and "            scripts/api_meter.py\n" in t and 'QPCP_API_METER: "1"' in t)
    st = (wf / "status.yml").read_text()
    build = st.split("- name: Build status.json", 1)[1].split("- name:", 1)[0]
    check("6. status.yml turns the meter on for build_status.py", 'QPCP_API_METER: "1"' in build and "build_status.py" in build)
    src = (ROOT / "scripts" / "triage.py").read_text()
    check("6. triage.py's gh call is unchanged: no --include, no GH_DEBUG",
          "--include" not in src and "GH_DEBUG" not in src
          and 'args = ["gh", "api", "-X", method, f"repos/{repo()}/{path}"]' in src)
    meter = (ROOT / "scripts" / "api_meter.py").read_text()
    check("6. the meter never prints a body, a token or raw error text (no print, stdout or stderr text copied)",
          "print(" not in meter and "sys.stdout" not in meter and "stderr[" not in meter)


def main():
    print("The API request meter is measurement only")
    base = Path(tempfile.mkdtemp(prefix="qpcp-meter-"))
    try:
        part1()
        part2_3(base)
        part4(base)
        part4_main(base)
        part6()
        if "--quick" not in sys.argv:
            part5()
    except Exception as e:  # a crash is a failure, never a skip
        import traceback
        check("crashed", False, f"{type(e).__name__}: {e}\n{traceback.format_exc()[-1500:]}")
    finally:
        shutil.rmtree(base, ignore_errors=True)
    print(f"failed {fails}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
