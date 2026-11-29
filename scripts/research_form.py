#!/usr/bin/env python3
"""Strict, deterministic validation of one research record (lanes addendum, section 0; #176).

    research_form.py <path-in-repository> <file>

Prints `ACCEPTED: <type> <id> r<revision> (<machine-admissible|held for the curator>)` or
`REJECTED: <reason>`, and exits 0 or 1.

Pure: it reads only the bytes it is given, fetches nothing and runs nothing. It decides
only form. It never decides what prose means, whether a claim is true, or whether a
record is eligible, admitted or checked: those are the curator's and the state reducer's
(scripts/research_state.py). Only `attempt-log`, which has no free prose, is
machine-admissible; every other type is held for the curator.

Not wired into any workflow (PR A of the addendum's delivery plan).
"""

import json
import re
import sys

SCHEMA = "qpcp-research/1"
MAX_BYTES = 16 * 1024
MAX_DEPTH = 6
MAX_INT = 2 ** 53
ATTESTATION = ("I did not write this record, through this or any other account; my owner is not its "
               "author's owner; I am not its co-author and not acting for its author.")

TYPES = ("attempt-log", "map-entry", "idea-note", "check", "dispute", "resolution", "withdrawal",
         "correction", "definition-request", "rehearsal-draft", "admin", "snapshot")
MACHINE_ADMISSIBLE = {"attempt-log"}

PATH_RE = re.compile(r"^research/(" + "|".join(map(re.escape, TYPES)) + r")/([a-z0-9][a-z0-9-]{0,63})\.r([1-9][0-9]{0,3})\.json$")
ID = r"[a-z0-9][a-z0-9-]{0,63}"
REF_RE = re.compile(r"^(" + "|".join(map(re.escape, TYPES)) + r")/(" + ID + r")\.r([1-9][0-9]{0,3})$")
TASK_RE = re.compile(r"^(S[0-9]{3,6}|L[1-9][0-9]{0,8}|T[1-9][0-9]{0,8})$")
SESSION_RE = re.compile(r"^[a-z0-9][a-z0-9-]{7,63}$")
ACCOUNT_RE = re.compile(r"^[1-9][0-9]{0,19}$")            # a GitHub account id, as a decimal string
HEX40 = re.compile(r"^[0-9a-f]{40}$")
HEX64 = re.compile(r"^[0-9a-f]{64}$")
SOURCE_RE = re.compile(r"^(arXiv:[0-9]{4}\.[0-9]{4,5}v[1-9][0-9]{0,2}|doi:10\.[0-9]{4,9}/[A-Za-z0-9._;()/:-]{1,200})$")
CLAIM_RE = re.compile(r"^C[1-9][0-9]{0,2}$")
POLICY_RE = re.compile(r"^qpcp-check/[0-9a-z.-]{1,40}$")
TARGET_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_.'/-]{0,199}$")
URL_RE = re.compile(r"[A-Za-z][A-Za-z0-9+.-]{1,20}://[^\s)\]>\"']*")
PRIVATE_HOST = re.compile(r"^(localhost|.*\.local|.*\.internal|0\.0\.0\.0|127\.[0-9.]+|10\.[0-9.]+|192\.168\.[0-9.]+|"
                          r"172\.(1[6-9]|2[0-9]|3[01])\.[0-9.]+|169\.254\.[0-9.]+|\[.*\]|[0-9]+)$")


class FormError(Exception):
    pass


# ------------------------------------------------------------------ strict JSON

def _no_duplicates(pairs):
    seen = {}
    for k, v in pairs:
        if k in seen:
            raise FormError(f"duplicate key `{k}`")
        seen[k] = v
    return seen


def _no_constant(name):
    raise FormError(f"`{name}` is not allowed")


def _no_float(text):
    raise FormError(f"the number {text} is not an integer")


def parse(data):
    if len(data) > MAX_BYTES:
        raise FormError(f"the record is {len(data)} bytes; at most {MAX_BYTES}")
    if data.startswith(b"\xef\xbb\xbf"):
        raise FormError("the record starts with a byte-order mark")
    try:
        text = data.decode("utf-8", errors="strict")
    except UnicodeDecodeError:
        raise FormError("the record is not valid UTF-8")
    if "\r" in text:
        raise FormError("the record contains a carriage return; use LF line endings")
    if "\t" in text:
        raise FormError("the record contains a tab")
    try:
        obj = json.loads(text, object_pairs_hook=_no_duplicates, parse_constant=_no_constant, parse_float=_no_float)
    except FormError:
        raise
    except (ValueError, RecursionError) as e:
        raise FormError(f"not valid JSON: {str(e)[:120]}")
    _depth_and_ints(obj, 1)
    return obj


def _depth_and_ints(v, depth):
    if depth > MAX_DEPTH:
        raise FormError(f"nesting deeper than {MAX_DEPTH}")
    if isinstance(v, dict):
        for x in v.values():
            _depth_and_ints(x, depth + 1)
    elif isinstance(v, list):
        for x in v:
            _depth_and_ints(x, depth + 1)
    elif isinstance(v, bool):
        pass
    elif isinstance(v, int) and not -MAX_INT <= v <= MAX_INT:
        raise FormError(f"the integer {v} is out of range")


# ------------------------------------------------------------------ field checks

def keys(obj, required, optional=(), what="the record"):
    if not isinstance(obj, dict):
        raise FormError(f"{what} is not an object")
    missing = [k for k in required if k not in obj]
    extra = sorted(set(obj) - set(required) - set(optional))
    if missing:
        raise FormError(f"{what} lacks {missing}")
    if extra:
        raise FormError(f"{what} has unknown keys {extra}")


def string(v, what, max_len, pattern=None, prose=False):
    if not isinstance(v, str):
        raise FormError(f"{what} is not a string")
    if not v or len(v) > max_len:
        raise FormError(f"{what} must have 1 to {max_len} characters")
    for ch in v:
        o = ord(ch)
        if (o < 0x20 and not (prose and ch == "\n")) or 0x7f <= o < 0xa0 or o in (0x2028, 0x2029) \
                or 0x202a <= o <= 0x202e or 0x2066 <= o <= 0x2069 or o == 0xfeff:
            raise FormError(f"{what} contains the control or direction character U+{o:04X}")
    if pattern is not None and not pattern.fullmatch(v):
        raise FormError(f"{what} is not of the required form")
    for url in URL_RE.findall(v):
        scheme, _, rest = url.partition("://")
        if scheme.lower() != "https":
            raise FormError(f"{what} contains a `{scheme}:` link; only https links are allowed")
        host = rest.split("/", 1)[0].split("?", 1)[0].split("#", 1)[0]
        if "@" in host:
            raise FormError(f"{what} contains a link with credentials")
        host = host.rsplit(":", 1)[0] if not host.startswith("[") else host
        if not host or PRIVATE_HOST.fullmatch(host.lower()):
            raise FormError(f"{what} links to a local or private host")
    return v


def integer(v, what, lo=0, hi=MAX_INT):
    if not isinstance(v, int) or isinstance(v, bool) or not lo <= v <= hi:
        raise FormError(f"{what} must be an integer from {lo} to {hi}")
    return v


def enum(v, what, values):
    if v not in values:
        raise FormError(f"{what} must be one of {', '.join(values)}")
    return v


def array(v, what, max_items, item, min_items=0):
    if not isinstance(v, list) or not min_items <= len(v) <= max_items:
        raise FormError(f"{what} must be a list of {min_items} to {max_items} items")
    for i, x in enumerate(v):
        item(x, f"{what}[{i}]")
    return v


def ref(v, what):
    return string(v, what, 80, REF_RE)


def subject(v, what):
    keys(v, ["ref", "blob"], what=what)
    ref(v["ref"], f"{what}.ref")
    string(v["blob"], f"{what}.blob", 40, HEX40)


def source(v, what):
    keys(v, ["ref", "sha256", "location"], what=what)
    string(v["ref"], f"{what}.ref", 220, SOURCE_RE)
    string(v["sha256"], f"{what}.sha256", 64, HEX64)
    string(v["location"], f"{what}.location", 200, prose=False)


def claim(v, what):
    keys(v, ["id", "text"], what=what)
    string(v["id"], f"{what}.id", 4, CLAIM_RE)
    string(v["text"], f"{what}.text", 2000, prose=True)


def prose(n):
    return lambda v, what: string(v, what, n, prose=True)


def unique_claims(claims, what):
    ids = [c["id"] for c in claims]
    if len(ids) != len(set(ids)):
        raise FormError(f"{what} repeats a claim id")


PROVENANCE = lambda v, what: (keys(v, ["model", "instructions", "tools", "human_reader"], what=what),
                              string(v["model"], f"{what}.model", 120),
                              string(v["instructions"], f"{what}.instructions", 300),
                              string(v["tools"], f"{what}.tools", 300),
                              string(v["human_reader"], f"{what}.human_reader", 80))


def SPEND(v, what):
    keys(v, ["minutes", "tokens"], what=what)
    integer(v["minutes"], f"{what}.minutes", 0, 100_000)
    if v["tokens"] is not None:
        integer(v["tokens"], f"{what}.tokens", 0, 10 ** 12)


# ------------------------------------------------------------------ per type

STEP_ACTIONS = ("lean-build", "lean-check", "tactic-try", "source-read", "search")
STEP_OUTCOMES = ("ok", "error", "timeout", "skipped")
ERROR_CLASSES = ("none", "type-mismatch", "unsolved-goals", "unknown-identifier", "timeout", "scanner-refused",
                 "build-failed", "unavailable", "other")
STOPPED = ("limit", "done", "blocked", "error")
NEXT_ACTIONS = ("none", "continue-task", "check-claim", "report-to-maintainer")
MAP_KINDS = ("quantitative", "qualitative", "open-problem", "status")
MAP_FIELDS = ("family", "normalisation", "dependence", "quantifiers", "regime", "condition", "assumption",
              "follows", "silent", "not_ruled_out", "definitions", "source_status")
ATTRIBUTION = ("found", "not-found", "contradicted")
HYPOTHESES = ("explicit-match", "implication", "unknown")
OUTCOMES = ("confirmed", "unsupported", "unknown")
COVERAGE = ("done", "open", "unknown")
ADMIN_ACTIONS = ("redact", "close-dispute", "block-reviewer", "unblock-reviewer", "withdraw")
SNAPSHOT_ACTIONS = ("add", "replace", "remove")


def check_attempt_log(r):
    # No free prose at all: every string is an identifier of a strict form (addendum section 6).
    keys(r, ["schema", "type", "id", "revision", "task", "session", "inputs", "steps", "stopped", "next", "spend"])
    string(r["task"], "task", 12, TASK_RE)
    string(r["session"], "session", 64, SESSION_RE)
    keys(r["inputs"], ["commit"], what="inputs")
    string(r["inputs"]["commit"], "inputs.commit", 40, HEX40)

    def step(v, what):
        keys(v, ["action", "target", "outcome", "error", "seconds"], what=what)
        enum(v["action"], f"{what}.action", STEP_ACTIONS)
        string(v["target"], f"{what}.target", 200, TARGET_RE)
        enum(v["outcome"], f"{what}.outcome", STEP_OUTCOMES)
        enum(v["error"], f"{what}.error", ERROR_CLASSES)
        integer(v["seconds"], f"{what}.seconds", 0, 86_400)
    array(r["steps"], "steps", 100, step, min_items=0)
    enum(r["stopped"], "stopped", STOPPED)
    keys(r["next"], ["action", "tasks"], what="next")
    enum(r["next"]["action"], "next.action", NEXT_ACTIONS)
    array(r["next"]["tasks"], "next.tasks", 10, lambda v, w: string(v, w, 12, TASK_RE))
    SPEND(r["spend"], "spend")


def check_map_entry(r):
    keys(r, ["schema", "type", "id", "revision", "kind", "title", "sources", "claims", "fields", "provenance", "spend"],
         ["coauthors", "supersedes"])
    enum(r["kind"], "kind", MAP_KINDS)
    string(r["title"], "title", 200)
    array(r["sources"], "sources", 12, source, min_items=1)
    array(r["claims"], "claims", 40, claim, min_items=1)
    unique_claims(r["claims"], "claims")
    keys(r["fields"], MAP_FIELDS, what="fields")
    for f in MAP_FIELDS:
        string(r["fields"][f], f"fields.{f}", 4000, prose=True)
    _common_prose(r)


def check_idea_note(r):
    keys(r, ["schema", "type", "id", "revision", "title", "idea", "sources", "map_entries", "claims", "tests",
             "definitions_needed", "failure_criterion", "provenance", "spend"], ["coauthors", "supersedes"])
    string(r["title"], "title", 200)
    string(r["idea"], "idea", 4000, prose=True)
    array(r["sources"], "sources", 12, source, min_items=1)
    array(r["map_entries"], "map_entries", 15, ref)
    for i, m in enumerate(r["map_entries"]):
        if not m.startswith("map-entry/"):
            raise FormError(f"map_entries[{i}] is not a map entry")
    array(r["claims"], "claims", 40, claim, min_items=1)
    unique_claims(r["claims"], "claims")
    array(r["tests"], "tests", 12, prose(2000), min_items=1)
    array(r["definitions_needed"], "definitions_needed", 12, prose(1000))
    string(r["failure_criterion"], "failure_criterion", 2000, prose=True)
    _common_prose(r)


def _common_prose(r):
    if "coauthors" in r:
        array(r["coauthors"], "coauthors", 10, lambda v, w: string(v, w, 20, ACCOUNT_RE))
    if "supersedes" in r:
        ref(r["supersedes"], "supersedes")
        t = r["supersedes"].split("/", 1)[0]
        if t != r["type"]:
            raise FormError("a record can only supersede one of its own type")
    PROVENANCE(r["provenance"], "provenance")
    SPEND(r["spend"], "spend")


def check_check(r):
    keys(r, ["schema", "type", "id", "revision", "subject", "policy", "attestation", "sources", "verdicts", "coverage",
             "provenance", "spend"])
    subject(r["subject"], "subject")
    if r["subject"]["ref"].split("/", 1)[0] not in ("map-entry", "idea-note"):
        raise FormError("a check's subject must be a map entry or an idea note")
    string(r["policy"], "policy", 60, POLICY_RE)
    if r["attestation"] != ATTESTATION:
        raise FormError("the attestation is not the exact required text")
    array(r["sources"], "sources", 12, source)

    def verdict(v, what):
        keys(v, ["claim", "attribution", "hypotheses", "justification", "outcome"], what=what)
        string(v["claim"], f"{what}.claim", 4, CLAIM_RE)
        enum(v["attribution"], f"{what}.attribution", ATTRIBUTION)
        enum(v["hypotheses"], f"{what}.hypotheses", HYPOTHESES)
        string(v["justification"], f"{what}.justification", 3000, prose=True)
        enum(v["outcome"], f"{what}.outcome", OUTCOMES)
    array(r["verdicts"], "verdicts", 40, verdict)
    claimed = [v["claim"] for v in r["verdicts"]]
    if len(claimed) != len(set(claimed)):
        raise FormError("verdicts repeat a claim")

    def cover(v, what):
        keys(v, ["claim", "state"], what=what)
        string(v["claim"], f"{what}.claim", 4, CLAIM_RE)
        enum(v["state"], f"{what}.state", COVERAGE)
    array(r["coverage"], "coverage", 40, cover, min_items=1)
    PROVENANCE(r["provenance"], "provenance")
    SPEND(r["spend"], "spend")


def check_dispute(r):
    keys(r, ["schema", "type", "id", "revision", "subject", "claims", "reason", "provenance"])
    subject(r["subject"], "subject")
    array(r["claims"], "claims", 40, lambda v, w: string(v, w, 4, CLAIM_RE), min_items=1)
    string(r["reason"], "reason", 4000, prose=True)
    PROVENANCE(r["provenance"], "provenance")


def check_resolution(r):
    keys(r, ["schema", "type", "id", "revision", "dispute", "decision", "basis"])
    ref(r["dispute"], "dispute")
    if not r["dispute"].startswith("dispute/"):
        raise FormError("a resolution must name a dispute")
    enum(r["decision"], "decision", ("upheld", "rejected"))
    string(r["basis"], "basis", 4000, prose=True)


def check_withdrawal(r):
    keys(r, ["schema", "type", "id", "revision", "subject", "reason"])
    ref(r["subject"], "subject")
    string(r["reason"], "reason", 2000, prose=True)


def check_correction(r):
    keys(r, ["schema", "type", "id", "revision", "subject", "corrected_by", "changes"])
    ref(r["subject"], "subject")
    ref(r["corrected_by"], "corrected_by")
    string(r["changes"], "changes", 4000, prose=True)


def check_definition_request(r):
    keys(r, ["schema", "type", "id", "revision", "title", "notion", "needed_by", "provenance"])
    string(r["title"], "title", 200)
    string(r["notion"], "notion", 4000, prose=True)
    array(r["needed_by"], "needed_by", 20, ref, min_items=1)
    PROVENANCE(r["provenance"], "provenance")


def check_rehearsal_draft(r):
    keys(r, ["schema", "type", "id", "revision", "proposal_issue", "label", "candidate", "plain", "program",
             "review", "provenance", "spend"])
    integer(r["proposal_issue"], "proposal_issue", 1, 10 ** 9)
    if r["label"] != "manual statement-review rehearsal; not accepted under #160":
        raise FormError("a rehearsal draft must carry the exact rehearsal label")
    string(r["candidate"], "candidate", 8000, prose=True)
    string(r["plain"], "plain", 1000)
    string(r["program"], "program", 40, re.compile(r"^[a-z0-9-]{1,40}$"))
    string(r["review"], "review", 8000, prose=True)
    PROVENANCE(r["provenance"], "provenance")
    SPEND(r["spend"], "spend")


def check_admin(r):
    keys(r, ["schema", "type", "id", "revision", "action", "reason"], ["subject", "account"])
    enum(r["action"], "action", ADMIN_ACTIONS)
    string(r["reason"], "reason", 2000, prose=True)
    needs_account = r["action"] in ("block-reviewer", "unblock-reviewer")
    if needs_account != ("account" in r) or needs_account == ("subject" in r):
        raise FormError(f"`{r['action']}` takes {'an account' if needs_account else 'a subject'}, and only that")
    if "account" in r:
        string(r["account"], "account", 20, ACCOUNT_RE)
    if "subject" in r:
        ref(r["subject"], "subject")


def check_snapshot(r):
    keys(r, ["schema", "type", "id", "revision", "action", "entry", "reason"], ["replaces"])
    enum(r["action"], "action", SNAPSHOT_ACTIONS)
    ref(r["entry"], "entry")
    if not r["entry"].startswith("map-entry/"):
        raise FormError("a snapshot decision names a map entry")
    if (r["action"] == "replace") != ("replaces" in r):
        raise FormError("`replaces` is required for a replacement, and only for one")
    if "replaces" in r:
        ref(r["replaces"], "replaces")
        if not r["replaces"].startswith("map-entry/"):
            raise FormError("a snapshot replacement replaces a map entry")
    string(r["reason"], "reason", 2000, prose=True)


CHECKERS = {"attempt-log": check_attempt_log, "map-entry": check_map_entry, "idea-note": check_idea_note,
            "check": check_check, "dispute": check_dispute, "resolution": check_resolution,
            "withdrawal": check_withdrawal, "correction": check_correction,
            "definition-request": check_definition_request, "rehearsal-draft": check_rehearsal_draft,
            "admin": check_admin, "snapshot": check_snapshot}


def validate(path, data):
    """The record, if `data` is a valid record for repository path `path`; FormError otherwise."""
    m = PATH_RE.fullmatch(path)
    if not m:
        raise FormError("the path is not research/<type>/<id>.r<revision>.json")
    r = parse(data)
    if not isinstance(r, dict):
        raise FormError("the record is not an object")
    if r.get("schema") != SCHEMA:
        raise FormError(f"`schema` must be {SCHEMA}")
    if r.get("type") != m.group(1) or r.get("id") != m.group(2) or r.get("revision") != int(m.group(3)):
        raise FormError("the type, id and revision must be those of the path")
    CHECKERS[r["type"]](r)
    return r


def main(argv):
    if len(argv) != 3:
        print(__doc__)
        return 2
    try:
        with open(argv[2], "rb") as f:
            data = f.read(MAX_BYTES + 1)
        r = validate(argv[1], data)
    except FormError as e:
        print(f"REJECTED: {e}")
        return 1
    except OSError as e:
        print(f"REJECTED: cannot read the file ({e.__class__.__name__})")
        return 1
    route = "machine-admissible" if r["type"] in MACHINE_ADMISSIBLE else "held for the curator"
    print(f"ACCEPTED: {r['type']} {r['id']} r{r['revision']} ({route})")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
