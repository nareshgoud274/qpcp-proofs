#!/usr/bin/env python3
"""Counts one run's GitHub REST requests (#263). Measurement only.

scripts/triage.py (claim, expire-claims and triage workflows) and
scripts/build_status.py (status workflow) load this file by its path, and only
when QPCP_API_METER=1, which those workflows set. Without it nothing here is
loaded or run. With it, the run:

  * reads the token's budget, GET /rate_limit, at the start and at the end
    (`gh api rate_limit` for triage.py, urllib for build_status.py, both with
    the job's own token). GitHub documents that this endpoint does not count
    against the primary rate limit, though it can count against the secondary
    one, and that the x-ratelimit-* headers are authoritative where the two
    disagree. The difference in `used` includes every other job on the same
    budget: it is a budget reading, not this job's usage;
  * counts this process's own requests by method and endpoint family (numbers,
    commit hashes, file paths and label names replaced by placeholders; only
    the `state` and `labels` query values kept), with their HTTP status,
    attempt, duration and, where the client exposes them, the
    x-ratelimit-limit/remaining/used/reset/resource and retry-after headers;
  * at the end, prints one line `api-meter: {json}` on stderr (the job log)
    and a short table to $GITHUB_STEP_SUMMARY.

What `gh api` does not expose: triage.py's `gh api` calls are not changed (no
--include), so for them there are no response headers, and a success is
recorded as "2xx". A paginated success is counted as one request per page (the
--slurp output is a list of pages); a failed paginated call counts as one, and
the total is then marked inexact. A failure's status comes from gh's "HTTP nnn"
and is classified by fixed phrases (primary or secondary rate limit, other);
gh's own text is never recorded.

Never recorded: tokens, authorization headers, request or response bodies,
issue or comment text, raw error text.

Every function here swallows its own errors (noting only their type), and the
callers guard every call again, so a broken meter can never change a request,
a decision, the output on stdout or the exit code.
"""

import json
import os
import re
import subprocess
import sys
import time

PREFIX = "api-meter:"
RL = ("limit", "remaining", "used", "reset", "resource")
COMMANDS = {"claim-comment", "sweep", "pr-opened", "pr-merged"}
_HEX40 = re.compile(r"^[0-9a-f]{40}$")
_HTTP = re.compile(r"\bHTTP (\d{3})\b")
_WORD = re.compile(r"^[a-z][a-z-]{0,40}$")

_meter = None


def _timeout():
    try:
        return max(0.1, min(60.0, float(os.environ.get("QPCP_API_METER_TIMEOUT") or 10)))
    except ValueError:
        return 10.0


def family(path):
    """`issues/12/comments?per_page=100` -> `issues/{n}/comments`; keeps only state= and labels=."""
    p, _, q = str(path).partition("?")
    p = re.sub(r"^https?://[^/]+", "", p).strip("/")
    m = re.match(r"^(?:repos/[^/]+/[^/]+|repositories/\d+)(?:/(.*))?$", p)
    if m:
        p = m.group(1) or ""
    out = []
    segs = p.split("/") if p else []
    for i, s in enumerate(segs):
        if s == "contents":
            out.append("contents/{path}")
            break
        if i > 0 and segs[i - 1] == "labels":
            out.append("{name}")
        elif s.isdigit():
            out.append("{n}")
        elif _HEX40.match(s):
            out.append("{sha}")
        elif _WORD.match(s) or s in ("rate_limit",):
            out.append(s)
        else:
            out.append("{x}")
    keep = []
    for part in q.split("&") if q else []:
        k, _, v = part.partition("=")
        if k in ("state", "labels"):
            keep.append(f"{k}={v if _WORD.match(v) else '{x}'}")
    return "/".join(out) + ("?" + "&".join(sorted(keep)) if keep else "")


def classify(status, text="", headers=None):
    """ok, primary, secondary, forbidden, too-many, not-found, http-4xx, http-5xx or transport."""
    t = (text or "").lower()
    if status is None:
        # gh's message may name a rate limit without an "HTTP nnn": the phrase decides first.
        if "secondary rate limit" in t:
            return "secondary"
        if "rate limit" in t:
            return "primary"
        return "transport"
    if 200 <= status < 400:
        return "ok"
    h = headers or {}
    if status in (403, 429):
        if h.get("remaining") == "0" or ("rate limit" in t and "secondary" not in t):
            return "primary"
        if h.get("retry-after") is not None or "secondary rate limit" in t:
            return "secondary"
        return "forbidden" if status == 403 else "too-many"
    if status == 404:
        return "not-found"
    return f"http-{status // 100}xx"


def _ratelimit_headers(headers):
    out = {}
    if headers is None:
        return out
    for k in RL:
        v = headers.get("x-ratelimit-" + k)
        if v is not None:
            out[k] = str(v)[:40]
    v = headers.get("retry-after")
    if v is not None:
        out["retry-after"] = str(v)[:40]
    return out


class Meter:
    def __init__(self, who, reader):
        self.who, self.reader = who, reader
        self.wall0 = time.time()
        self.requests = self.calls = self.retries = 0
        self.exact = True
        self.seconds = 0.0
        self.by_method, self.by_family, self.by_class, self.retry_after = {}, {}, {}, []
        self.last_headers, self.min_remaining = {}, {}
        self.errors = []
        self.budget = {}

    def add(self, method, path, status_key, cls, pages, seconds, attempt=0, rl=None):
        fam = f"{method} {family(path)}"
        self.calls += 1
        self.requests += pages
        self.retries += 1 if attempt else 0
        self.seconds += seconds
        self.by_method[method] = self.by_method.get(method, 0) + pages
        f = self.by_family.setdefault(fam, {"calls": 0, "requests": 0, "status": {}})
        f["calls"] += 1
        f["requests"] += pages
        f["status"][status_key] = f["status"].get(status_key, 0) + pages
        if cls != "ok":
            self.by_class[cls] = self.by_class.get(cls, 0) + 1
        if rl:
            res = rl.get("resource", "?")
            self.last_headers[res] = {k: v for k, v in rl.items() if k != "retry-after"}
            if "remaining" in rl and rl["remaining"].isdigit():
                r = int(rl["remaining"])
                self.min_remaining[res] = min(r, self.min_remaining.get(res, r))
            if "retry-after" in rl and len(self.retry_after) < 20:
                self.retry_after.append(rl["retry-after"])

    def read_budget(self):
        """The `core` resource of GET /rate_limit with the job's own token, or the error's type."""
        try:
            if self.reader == "gh":
                r = subprocess.run(["gh", "api", "rate_limit"], capture_output=True, text=True,
                                   timeout=_timeout(), stdin=subprocess.DEVNULL)
                if r.returncode != 0:
                    m = _HTTP.search(r.stderr or "")
                    return {"error": f"gh exit {r.returncode}" + (f" HTTP {m.group(1)}" if m else "")}
                data = json.loads(r.stdout)
            else:
                import urllib.request
                token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
                if not token:
                    return {"error": "no token"}
                req = urllib.request.Request("https://api.github.com/rate_limit", headers={
                    "Accept": "application/vnd.github+json", "Authorization": f"Bearer {token}",
                    "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "qpcp-api-meter"})
                with urllib.request.urlopen(req, timeout=_timeout()) as resp:
                    data = json.load(resp)
            core = data["resources"]["core"]
            return {k: int(core[k]) for k in ("limit", "used", "remaining", "reset") if isinstance(core.get(k), int)}
        except KeyboardInterrupt:
            raise
        except BaseException as e:
            return {"error": type(e).__name__}

    def summary(self, outcome):
        s, e = self.budget.get("start") or {}, self.budget.get("end") or {}
        delta = e["used"] - s["used"] if isinstance(s.get("used"), int) and isinstance(e.get("used"), int) \
            and s.get("reset") == e.get("reset") else None
        return {
            "who": self.who,
            "workflow": os.environ.get("GITHUB_WORKFLOW", "")[:60],
            "job": os.environ.get("GITHUB_JOB", "")[:60],
            "run": os.environ.get("GITHUB_RUN_ID", "")[:20],
            "attempt": os.environ.get("GITHUB_RUN_ATTEMPT", "")[:5],
            "outcome": outcome,
            "requests": self.requests,
            "requests_exact": self.exact,
            "calls": self.calls,
            "retries": self.retries,
            "by_method": self.by_method,
            "by_family": self.by_family,
            # Every non-2xx call by class, routine 404 probes (contents, missing labels) included.
            "failures": self.by_class,
            "headers_last": self.last_headers,
            "remaining_min": self.min_remaining,
            "retry_after": self.retry_after,
            "budget_start": s,
            "budget_end": e,
            # Same window only; includes other jobs on the same budget.
            "budget_used_delta": delta,
            "api_seconds": round(self.seconds, 2),
            "wall_seconds": round(time.time() - self.wall0, 2),
            "meter_errors": self.errors[:20],
        }


def _note_error(e):
    try:
        if _meter is not None and len(_meter.errors) < 50:
            _meter.errors.append(type(e).__name__)
    except BaseException:
        pass


def begin(who, reader):
    """Start this process's meter and take the starting budget reading."""
    global _meter
    try:
        parts = str(who).split()
        name = parts[0] if parts else "?"
        sub = parts[1] if len(parts) > 1 and parts[1] in COMMANDS else ("other" if len(parts) > 1 else "")
        _meter = Meter(f"{name} {sub}".strip(), reader if reader in ("gh", "http") else "gh")
        _meter.budget["start"] = _meter.read_budget()
    except KeyboardInterrupt:
        raise
    except BaseException as e:
        _note_error(e)


def note_gh(method, path, paginate, returncode, stdout, stderr, seconds):
    """One `gh api` call (triage.api), after it returned."""
    try:
        if _meter is None:
            return
        if returncode == 0:
            pages = 1
            if paginate and stdout and stdout.strip():
                data = json.loads(stdout)
                pages = max(1, len(data)) if isinstance(data, list) else 1
            _meter.add(method, path, "2xx", "ok", pages, seconds)
        else:
            m = _HTTP.search(stderr or "")
            status = int(m.group(1)) if m else None
            if paginate:
                _meter.exact = False
            _meter.add(method, path, str(status) if status else f"exit-{returncode}",
                       classify(status, stderr), 1, seconds)
    except KeyboardInterrupt:
        raise
    except BaseException as e:
        _note_error(e)


def note_http(method, url, status, headers, attempt, seconds):
    """One urllib attempt (build_status.api / api_one): status None for a transport error."""
    try:
        if _meter is None:
            return
        rl = _ratelimit_headers(headers)
        _meter.add(method, url, str(status) if status is not None else "transport",
                   classify(status, "", rl), 1, seconds, attempt, rl)
    except KeyboardInterrupt:
        raise
    except BaseException as e:
        _note_error(e)


def _table(s):
    rows = [f"### API requests: {s['who']}", "",
            f"{s['requests']}{'' if s['requests_exact'] else '+'} requests in {s['calls']} calls, "
            f"{s['retries']} retries; non-2xx by class (404 probes included) {s['failures'] or 'none'}.", "",
            "| method and endpoint family | calls | requests (pages, attempts) | status |", "|---|---|---|---|"]
    for fam, f in sorted(s["by_family"].items()):
        st = ", ".join(f"{k}: {v}" for k, v in sorted(f["status"].items()))
        rows.append(f"| `{fam}` | {f['calls']} | {f['requests']} | {st} |")
    rows += ["", f"Budget (GET /rate_limit, core, this job's token): start {s['budget_start'] or '-'}, "
             f"end {s['budget_end'] or '-'}; used delta {s['budget_used_delta']} (includes other jobs).",
             f"Last x-ratelimit headers: {s['headers_last'] or 'not exposed by gh api'}.", ""]
    return "\n".join(rows) + "\n"


def end(outcome=None):
    """Take the closing budget reading and print the summary (stderr and the step summary)."""
    try:
        if _meter is None:
            return
        _meter.budget["end"] = _meter.read_budget()
        out = "returned " + str(outcome) if isinstance(outcome, int) else "raised"
        s = _meter.summary(out)
        try:
            sys.stderr.write(PREFIX + " " + json.dumps(s, sort_keys=True, separators=(",", ":")) + "\n")
            sys.stderr.flush()
        except BaseException:
            pass
        path = os.environ.get("GITHUB_STEP_SUMMARY")
        if path:
            try:
                with open(path, "a") as f:
                    f.write(_table(s))
            except BaseException as e:
                try:
                    sys.stderr.write(f"{PREFIX} step summary not written ({type(e).__name__})\n")
                except BaseException:
                    pass
    except KeyboardInterrupt:
        raise
    except BaseException as e:
        try:
            sys.stderr.write(f"{PREFIX} summary failed ({type(e).__name__}); the run is unaffected\n")
        except BaseException:
            pass
