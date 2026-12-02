#!/usr/bin/env python3
"""Counts one run's GitHub REST requests (#263).

scripts/triage.py (claim, expire-claims and triage workflows) and
scripts/build_status.py (status workflow) load this file by its path, and only
when QPCP_API_METER=1, which those workflows set. Without it nothing here is
loaded or run.

What is enforced, and tested in tests/test_api_meter.py:

  * No added requests. This module imports no network or subprocess module
    and makes no request of any kind. It only reads what the callers' own
    requests already returned. There is no budget probe (no GET /rate_limit).
  * Exceptions raised in the meter are caught here and again by the callers,
    so a failing meter does not change a request, stdout or the exit code.
    (A meter that hangs or exhausts memory is not covered by catching; the
    one blocking risk found, the step summary, is handled as below.)
  * The step summary ($GITHUB_STEP_SUMMARY) is written only if it is a regular
    file that already exists (a symlink to one is followed). It is checked
    before opening, opened non-blocking for append without being created, and
    checked again on the open descriptor. The text is capped and written once.
    A FIFO, device, directory, missing or unwritable path is skipped with a
    one-line note on stderr.

What is recorded, per run:

  * every request made through the wrapped helpers (triage.api, which runs
    `gh api`; build_status.api and api_one, which use urllib), by method and
    endpoint template, with HTTP status, attempt and duration. Endpoint
    templates come from an allowlist of the endpoints those callers use
    (TEMPLATES, QUERY); anything else is counted in `unlisted_calls` and
    reported segment by segment, keeping only WORDS (the templates' words and
    `users`), with numbers and hashes as placeholders and every other segment
    redacted (`users/alice` -> `users/{redacted}`).
    Query values are kept only for state= and labels= and only when they are
    in QUERY; other values are redacted and other keys dropped;
  * for urllib responses, the x-ratelimit-limit/remaining/used/reset/resource
    and retry-after headers: first seen, last seen and minimum remaining per
    resource. This is the budget as the job's own responses reported it.
    For `gh api` the budget is "unavailable": triage.py's gh calls are not
    changed (no --include), so gh exposes no response headers;
  * at the end, one line `api-meter: {json}` on stderr (the job log) and a
    short table appended to the step summary.

Definitions and limits:

  * `requests` counts business calls only: requests issued by the wrapped
    helpers. Nothing else exists to count from the meter (it adds none), but
    redirects and network activity outside those helpers are not counted.
  * `requests_exact` is true when that business count is exact. A paginated
    gh success counts one request per page (the --slurp output is a list of
    pages); a failed paginated call counts one, and the count is then a lower
    bound (`requests_exact` false).
  * gh successes have no status and are recorded as "2xx"; a gh failure's
    status comes from gh's "HTTP nnn" and is classified by fixed phrases
    (primary or secondary rate limit, other). gh's own text is never recorded.
  * Durations: urllib timing ends when the response headers arrive, before the
    body is read; gh timing is the whole subprocess. They are not the same
    measure.

Never recorded: tokens, authorization headers, request or response bodies,
issue or comment text, raw error text, logins, label names outside QUERY and
LABEL_NAMES, file paths, repository owner and name.
"""

import json
import os
import re
import stat
import sys
import time

PREFIX = "api-meter:"
RL = ("limit", "remaining", "used", "reset", "resource")
COMMANDS = {"claim-comment", "sweep", "pr-opened", "pr-merged"}
METHODS = {"GET", "POST", "PATCH", "PUT", "DELETE"}
SUMMARY_MAX = 16384  # bytes appended to the step summary per run, at most
_HEX40 = re.compile(r"^[0-9a-f]{40}$")
_HTTP = re.compile(r"\bHTTP (\d{3})\b")

# The endpoint templates of the wired callers (scripts/triage.py, scripts/build_status.py),
# relative to repos/{owner}/{repo}. {n} is a number, {sha} a 40-hex commit, {label} a name in
# LABEL_NAMES, {path} the rest of the path (never recorded).
TEMPLATES = {
    "issues", "issues/{n}", "issues/{n}/comments", "issues/{n}/events", "issues/{n}/assignees",
    "issues/{n}/labels", "issues/{n}/labels/{label}",
    "pulls", "pulls/{n}", "pulls/{n}/files",
    "commits/{sha}", "commits/{sha}/pulls",
    "contents/{path}",
    "releases",
}
LABEL_NAMES = {"claimed"}  # the only label a wired caller names in a path
QUERY = {"state": {"open", "closed", "all"}, "labels": {"step", "disputed"}}
# Literal words kept outside a template: the templates' own words, and `users`.
WORDS = {w for t in TEMPLATES for w in t.split("/") if not w.startswith("{")} | {"users"}
REDACTED = "{redacted}"

_meter = None


def _segment(s):
    if s.isdigit():
        return "{n}"
    if _HEX40.match(s):
        return "{sha}"
    return s if s in WORDS else REDACTED


def template(path):
    """(endpoint, listed): the endpoint of a request path or URL and whether it is in TEMPLATES.

    `issues/12/comments?per_page=100` -> (`issues/{n}/comments`, True). A path outside
    TEMPLATES keeps only WORDS, with numbers and hashes as placeholders and every other
    segment redacted: `users/alice` -> (`users/{redacted}`, False).
    """
    p, _, q = str(path).partition("?")
    p = re.sub(r"^https?://[^/]+", "", p).strip("/")
    m = re.match(r"^(?:repos/[^/]+/[^/]+|repositories/\d+)(?:/(.*))?$", p)
    if m:
        p = m.group(1) or ""
    segs = [s for s in p.split("/") if s] if p else []
    if segs[:1] == ["contents"]:
        out, templ = "contents/{path}", "contents/{path}"
    else:
        shape = [_segment(s) for s in segs]
        templ = "/".join(shape)
        if len(segs) == 4 and shape[:3] == ["issues", "{n}", "labels"]:
            # issues/{n}/labels/{label}: the label is kept only if it is in LABEL_NAMES
            ok = segs[3] in LABEL_NAMES
            shape[3] = segs[3] if ok else REDACTED
            templ = "issues/{n}/labels/{label}" if ok else None
        out = "/".join(shape)
    keep = []
    for part in q.split("&") if q else []:
        k, _, v = part.partition("=")
        if k in QUERY:
            keep.append(f"{k}={v if v in QUERY[k] else REDACTED}")
    return out + ("?" + "&".join(sorted(keep)) if keep else ""), templ in TEMPLATES


def family(path):
    """The endpoint alone (see template)."""
    return template(path)[0]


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
        self.requests = self.calls = self.retries = self.unlisted = 0
        self.exact = True
        self.seconds = 0.0
        self.by_method, self.by_family, self.by_class, self.retry_after = {}, {}, {}, []
        self.first_headers, self.last_headers, self.min_remaining = {}, {}, {}
        self.errors = []

    def add(self, method, path, status_key, cls, pages, seconds, attempt=0, rl=None):
        method = method if method in METHODS else REDACTED
        endpoint, listed = template(path)
        fam = f"{method} {endpoint}"
        self.unlisted += 0 if listed else 1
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
            snap = {k: v for k, v in rl.items() if k != "retry-after"}
            if snap:
                self.first_headers.setdefault(res, snap)
                self.last_headers[res] = snap
            if "remaining" in rl and rl["remaining"].isdigit():
                r = int(rl["remaining"])
                self.min_remaining[res] = min(r, self.min_remaining.get(res, r))
            if "retry-after" in rl and len(self.retry_after) < 20:
                self.retry_after.append(rl["retry-after"])

    def budget(self):
        if self.reader == "gh":
            return "unavailable (gh api exposes no response headers)"
        if not self.last_headers:
            return "unavailable (no response carried x-ratelimit headers)"
        return "x-ratelimit headers of this run's own responses (they include other jobs on the same budget)"

    def summary(self, outcome):
        return {
            "who": self.who,
            "workflow": os.environ.get("GITHUB_WORKFLOW", "")[:60],
            "job": os.environ.get("GITHUB_JOB", "")[:60],
            "run": os.environ.get("GITHUB_RUN_ID", "")[:20],
            "attempt": os.environ.get("GITHUB_RUN_ATTEMPT", "")[:5],
            "outcome": outcome,
            # Business calls only (the wrapped helpers); exact unless a paginated gh call failed.
            "requests": self.requests,
            "requests_exact": self.exact,
            "calls": self.calls,
            "retries": self.retries,
            "by_method": self.by_method,
            "by_family": self.by_family,
            # Calls to an endpoint outside TEMPLATES (reported with unknown segments redacted).
            "unlisted_calls": self.unlisted,
            # Every non-2xx call by class, routine 404 probes (contents, missing labels) included.
            "failures": self.by_class,
            "budget": self.budget(),
            "headers_first": self.first_headers,
            "headers_last": self.last_headers,
            "remaining_min": self.min_remaining,
            "retry_after": self.retry_after,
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


def _note(text):
    try:
        sys.stderr.write(f"{PREFIX} {text}\n")
    except BaseException:
        pass


def begin(who, reader):
    """Start this process's meter. Makes no request."""
    global _meter
    try:
        parts = str(who).split()
        name = parts[0] if parts else "?"
        sub = parts[1] if len(parts) > 1 and parts[1] in COMMANDS else ("other" if len(parts) > 1 else "")
        _meter = Meter(f"{name} {sub}".strip(), reader if reader in ("gh", "http") else "gh")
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
            "| method and endpoint | calls | requests (pages, attempts) | status |", "|---|---|---|---|"]
    for fam, f in sorted(s["by_family"].items()):
        st = ", ".join(f"{k}: {v}" for k, v in sorted(f["status"].items()))
        rows.append(f"| `{fam}` | {f['calls']} | {f['requests']} | {st} |")
    rows += ["", f"Budget: {s['budget']}.",
             f"First x-ratelimit headers: {s['headers_first'] or '-'}; last: {s['headers_last'] or '-'}; "
             f"minimum remaining: {s['remaining_min'] or '-'}.", ""]
    return "\n".join(rows) + "\n"


def append_summary(path, text):
    """Append text to path once, only if path is an existing regular file; never blocks, never creates.

    Returns None when written, else the reason it was skipped.
    """
    try:
        st = os.stat(path)  # follows a symlink: its target must be a regular file
    except OSError as e:
        return f"not a usable path ({type(e).__name__})"
    if not stat.S_ISREG(st.st_mode):
        return "not a regular file"
    flags = os.O_WRONLY | os.O_APPEND | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_NOCTTY", 0) \
        | getattr(os, "O_CLOEXEC", 0)
    try:
        fd = os.open(path, flags)  # no O_CREAT; O_NONBLOCK: a FIFO swapped in meanwhile fails at once
    except OSError as e:
        return f"not opened ({type(e).__name__})"
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            return "not a regular file"
        data = text.encode("utf-8", "replace")[:SUMMARY_MAX]
        os.write(fd, data)  # one bounded write, no retry loop
        return None
    except OSError as e:
        return f"not written ({type(e).__name__})"
    finally:
        try:
            os.close(fd)
        except OSError:
            pass


def end(outcome=None):
    """Print the summary on stderr and append the table to the step summary. Makes no request."""
    try:
        if _meter is None:
            return
        out = "returned " + str(outcome) if isinstance(outcome, int) else "raised"
        s = _meter.summary(out)
        try:
            sys.stderr.write(PREFIX + " " + json.dumps(s, sort_keys=True, separators=(",", ":")) + "\n")
            sys.stderr.flush()
        except BaseException:
            pass
        path = os.environ.get("GITHUB_STEP_SUMMARY")
        if path:
            why = append_summary(path, _table(s))
            if why:
                _note(f"step summary skipped: {why}")
    except KeyboardInterrupt:
        raise
    except BaseException as e:
        _note(f"summary failed ({type(e).__name__}); the exception was caught")
