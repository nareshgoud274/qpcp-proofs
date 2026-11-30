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

Reporting is total: whatever the input, the command prints exactly one line of printable
ASCII, at most 400 characters, and every untrusted value in it is escaped and bounded.

Links (a FORM rule, not a network safety boundary). Every `<scheme>:` followed by `/` or
`\\` in a string is a link marker, and the whole token after it must parse under this
grammar, or the record is refused:
  - the scheme is https, followed by exactly `//`;
  - the token is plain ASCII with no backslash, `%` or `@` in its authority (no
    credentials, no percent-encoding; an internationalised name is written as xn--);
  - the host is EITHER a DNS name of two or more labels [a-z0-9-], each at most 63
    characters, with no empty label, no trailing dot and no reserved local suffix
    (localhost, local, internal, localdomain, lan, home, corp, intranet, test, invalid,
    home.arpa), whose last label is not numeric; OR a canonical dotted-decimal IPv4
    address; OR a bracketed IPv6 literal with no zone. An IP address must be public:
    loopback, private, link-local, unique-local, unspecified, multicast and reserved
    ranges are refused, and so are IPv4-mapped, IPv4-compatible, 6to4 and Teredo forms of a
    non-public address. Any other numeric host (hexadecimal, octal, integer, fewer than four
    parts) is refused as noncanonical, because browsers read those as IPv4;
  - a port, if present, is 1 to 65535.
Sentence punctuation after a link (.,;:!?'")}> ) is not part of it. A lexical rule cannot
see DNS, rebinding or redirects: any future fetcher enforces its own network policy.

Not wired into any workflow (PR A of the addendum's delivery plan).
"""

import ipaddress
import json
import re
import sys

SCHEMA = "qpcp-research/1"
MAX_BYTES = 16 * 1024
MAX_DEPTH = 6
MAX_INT = 2 ** 53
ATTESTATION = ("I did not write this record, through this or any other account; my owner is not its "
               "author's owner; I am not its co-author and not acting for its author.")

TYPES = ("attempt-log", "attempt-note", "map-entry", "idea-note", "check", "dispute", "resolution", "withdrawal",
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
# An attempt-log target is a Lean declaration name, or a repository path with at least one `/`,
# no empty segment and no segment starting with `.` or `-` (so no `.`, `..` or hidden names).
# It is inert text: never opened, never resolved against a tree, never passed to a shell.
DECL_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_']*(\.[A-Za-z_][A-Za-z0-9_']*){0,20}$")
TARGET_PATH_RE = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.-]*(/[A-Za-z0-9_][A-Za-z0-9_.-]*){1,15}$")
LINK_MARK = re.compile(r"([A-Za-z][A-Za-z0-9+.-]{0,30}):(?=[/\\])")
BARE_HTTP = re.compile(r"(?i)\bhttps?:(?!//)")
LABEL_RE = re.compile(r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$")
NUMERIC_LABEL = re.compile(r"^(0x[0-9a-f]*|[0-9]+)$")
OCTET = r"(25[0-5]|2[0-4][0-9]|1[0-9][0-9]|[1-9]?[0-9])"
DOTTED_QUAD = re.compile(r"^" + OCTET + r"(\." + OCTET + r"){3}$")
LOCAL_SUFFIXES = ("localhost", "local", "internal", "localdomain", "lan", "home", "corp", "intranet", "test",
                  "invalid", "home.arpa")
TRAILING_PUNCT = ".,;:!?'\")}>"


class FormError(Exception):
    pass


def show(v, n=48):
    """An untrusted value for a diagnostic: escaped (printable ASCII only) and bounded."""
    out = []
    for ch in str(v):
        o = ord(ch)
        out.append(ch if 0x20 <= o < 0x7f and ch not in "`\\" else ("\\u%04x" % o if o <= 0xffff else "\\U%08x" % o))
    t = "".join(out)
    return "`" + (t if len(t) <= n else t[:n] + "...") + "`"


def safe_line(text, n=400):
    """One printable-ASCII line, at most n characters, whatever `text` contains."""
    out = "".join(ch if 0x20 <= ord(ch) < 0x7f else "\\u%04x" % (ord(ch) & 0xffff) for ch in str(text))
    return out if len(out) <= n else out[:n - 3] + "..."


# ------------------------------------------------------------------ strict JSON

def _no_duplicates(pairs):
    seen = {}
    for k, v in pairs:
        if k in seen:
            raise FormError(f"duplicate key {show(k)}")
        seen[k] = v
    return seen


def _no_constant(name):
    raise FormError(f"{show(name)} is not allowed")


def _no_float(text):
    raise FormError(f"the number {show(text, 24)} is not an integer")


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
        raise FormError(f"not valid JSON: {show(str(e), 120)}")
    _depth_and_ints(obj, 1)
    return obj


def _no_surrogate(s, what):
    for ch in s:
        if 0xd800 <= ord(ch) <= 0xdfff:
            raise FormError(f"{what} contains an unpaired surrogate U+{ord(ch):04X}")


def _depth_and_ints(v, depth):
    if depth > MAX_DEPTH:
        raise FormError(f"nesting deeper than {MAX_DEPTH}")
    if isinstance(v, dict):
        for k, x in v.items():
            _no_surrogate(k, "a key")
            _depth_and_ints(x, depth + 1)
    elif isinstance(v, str):
        _no_surrogate(v, "a string")
    elif isinstance(v, list):
        for x in v:
            _depth_and_ints(x, depth + 1)
    elif isinstance(v, bool):
        pass
    elif isinstance(v, int) and not -MAX_INT <= v <= MAX_INT:
        raise FormError(f"the integer {show(v, 24)} is out of range")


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
    if BARE_HTTP.search(v):
        raise FormError(f"{what} contains an http(s) link without `//`")
    for m in LINK_MARK.finditer(v):
        check_link(m.group(1), v[m.end():], what)
    return v


def _public_ip(ip):
    if ip.version == 6:
        for v4 in (ip.ipv4_mapped, ip.sixtofour):
            if v4 is not None:
                return _public_ip(v4)
        if ip.teredo is not None:
            return False
        if int(ip) >> 32 == 0:            # IPv4-compatible ::a.b.c.d, and :: and ::1
            return False
    return ip.is_global and not ip.is_multicast and not ip.is_reserved


def check_link(scheme, rest, what):
    if scheme.lower() != "https":
        raise FormError(f"{what} contains a {show(scheme, 24)} link; only https links are allowed")
    if not rest.startswith("//"):
        raise FormError(f"{what} contains an https link without `//`")
    token = re.split(r"\s", rest[2:], maxsplit=1)[0]
    while token and token[-1] in TRAILING_PUNCT + "]" and not (token[-1] == "]" and token.count("[") >= token.count("]")):
        token = token[:-1]
    if any(not 0x21 <= ord(c) < 0x7f for c in token) or "\\" in token:
        raise FormError(f"{what} contains a link that is not plain ASCII without backslashes")
    authority = re.split(r"[/?#]", token, maxsplit=1)[0]
    if "@" in authority:
        raise FormError(f"{what} contains a link with credentials")
    if "%" in authority:
        raise FormError(f"{what} contains a link with a percent-encoded host")
    if authority.startswith("["):
        close = authority.find("]")
        if close < 0:
            raise FormError(f"{what} contains an unterminated IPv6 literal")
        host, port = authority[1:close], authority[close + 1:]
        if port and not port.startswith(":"):
            raise FormError(f"{what} contains a malformed link authority")
        port = port[1:] if port else None
        try:
            ip = ipaddress.IPv6Address(host)
        except ValueError:
            raise FormError(f"{what} contains an invalid IPv6 literal")
        if not _public_ip(ip):
            raise FormError(f"{what} links to a local or private host")
    else:
        host, sep, port = authority.partition(":")
        port = port if sep else None
        host = host.lower()
        if not host:
            raise FormError(f"{what} contains a link with no host")
        labels = host.split(".")
        if any(not lab for lab in labels):
            raise FormError(f"{what} contains a link whose host has an empty label or a trailing dot")
        if NUMERIC_LABEL.fullmatch(labels[-1]):
            if not DOTTED_QUAD.fullmatch(host):
                raise FormError(f"{what} contains a noncanonical numeric host")
            if not _public_ip(ipaddress.IPv4Address(host)):
                raise FormError(f"{what} links to a local or private host")
        else:
            if len(host) > 253 or len(labels) < 2 or not all(LABEL_RE.fullmatch(lab) for lab in labels):
                raise FormError(f"{what} contains a link whose host is not a DNS name")
            if any(host == suf or host.endswith("." + suf) for suf in LOCAL_SUFFIXES):
                raise FormError(f"{what} links to a local or private host")
    if port is not None and not (re.fullmatch(r"[0-9]{1,5}", port) and 1 <= int(port) <= 65535):
        raise FormError(f"{what} contains a link with an invalid port")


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
# Admin actions. Each takes exactly the fields listed. There is no ownership-transfer action:
# an id's owner is fixed by its first revision (scripts/research_state.py).
ADMIN_ACTIONS = {"redact": ("subject",), "withdraw": ("subject",), "close-dispute": ("subject",),
                 "reopen-dispute": ("subject",), "block-reviewer": ("account",), "unblock-reviewer": ("account",),
                 "repair-conflict": ("subject",)}
# repair-conflict lifts a conflict hold; it makes neither conflicting version effective.
SNAPSHOT_ACTIONS = ("add", "replace", "remove", "restore")
# A resolution names what it decides. On a dispute, the decision is about the OBJECTION: upholding it
# means the challenged claims are wrong. On a disagreement between eligible checks, it is about the CLAIM.
DISPUTE_DECISIONS = ("objection-upheld", "objection-rejected")
DISAGREEMENT_DECISIONS = ("claim-supported", "claim-unsupported")


def target(v, what):
    string(v, what, 200)
    if not (DECL_RE.fullmatch(v) or TARGET_PATH_RE.fullmatch(v)):
        raise FormError(f"{what} is neither a Lean declaration name nor a repository path of the required form")


def check_attempt_log(r, narrative=False):
    # No free prose at all: every string is an identifier of a strict form (addendum section 6).
    # An attempt-note is the same record with a narrative and provenance: prose, so held.
    extra = ["narrative", "provenance"] if narrative else []
    keys(r, ["schema", "type", "id", "revision", "task", "session", "inputs", "steps", "stopped", "next", "spend"] + extra)
    string(r["task"], "task", 12, TASK_RE)
    string(r["session"], "session", 64, SESSION_RE)
    keys(r["inputs"], ["commit"], what="inputs")
    string(r["inputs"]["commit"], "inputs.commit", 40, HEX40)

    def step(v, what):
        keys(v, ["action", "target", "outcome", "error", "seconds"], what=what)
        enum(v["action"], f"{what}.action", STEP_ACTIONS)
        target(v["target"], f"{what}.target")
        enum(v["outcome"], f"{what}.outcome", STEP_OUTCOMES)
        enum(v["error"], f"{what}.error", ERROR_CLASSES)
        integer(v["seconds"], f"{what}.seconds", 0, 86_400)
    array(r["steps"], "steps", 100, step, min_items=0)
    enum(r["stopped"], "stopped", STOPPED)
    keys(r["next"], ["action", "tasks"], what="next")
    enum(r["next"]["action"], "next.action", NEXT_ACTIONS)
    array(r["next"]["tasks"], "next.tasks", 10, lambda v, w: string(v, w, 12, TASK_RE))
    SPEND(r["spend"], "spend")
    if narrative:
        string(r["narrative"], "narrative", 8000, prose=True)
        PROVENANCE(r["provenance"], "provenance")


def check_attempt_note(r):
    check_attempt_log(r, narrative=True)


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
    keys(r, ["schema", "type", "id", "revision", "subject", "map_entries", "policy", "attestation", "sources",
             "verdicts", "coverage", "provenance", "spend"])
    subject(r["subject"], "subject")
    if r["subject"]["ref"].split("/", 1)[0] not in ("map-entry", "idea-note"):
        raise FormError("a check's subject must be a map entry or an idea note")
    # The exact map-entry revisions the check assessed the subject against (empty for a map entry).
    array(r["map_entries"], "map_entries", 15, ref)
    for i, m in enumerate(r["map_entries"]):
        if not m.startswith("map-entry/"):
            raise FormError(f"map_entries[{i}] is not a map entry")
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
    keys(r, ["schema", "type", "id", "revision", "decision", "basis"], ["dispute", "disagreement"])
    if ("dispute" in r) == ("disagreement" in r):
        raise FormError("a resolution names exactly one of `dispute` and `disagreement`")
    if "dispute" in r:
        ref(r["dispute"], "dispute")
        if not r["dispute"].startswith("dispute/"):
            raise FormError("`dispute` must name a dispute")
        enum(r["decision"], "decision", DISPUTE_DECISIONS)
    else:
        keys(r["disagreement"], ["subject", "claim"], what="disagreement")
        subject(r["disagreement"]["subject"], "disagreement.subject")
        string(r["disagreement"]["claim"], "disagreement.claim", 4, CLAIM_RE)
        enum(r["decision"], "decision", DISAGREEMENT_DECISIONS)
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
    enum(r["action"], "action", tuple(ADMIN_ACTIONS))
    string(r["reason"], "reason", 2000, prose=True)
    wanted = ADMIN_ACTIONS[r["action"]]
    given = tuple(k for k in ("subject", "account") if k in r)
    if given != wanted:
        raise FormError(f"{show(r['action'])} takes {', '.join(wanted)}, and only that")
    if "account" in r:
        string(r["account"], "account", 20, ACCOUNT_RE)
    if "subject" in r:
        ref(r["subject"], "subject")
        if r["action"] in ("close-dispute", "reopen-dispute") and not r["subject"].startswith("dispute/"):
            raise FormError(f"{show(r['action'])} names a dispute")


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


CHECKERS = {"attempt-log": check_attempt_log, "attempt-note": check_attempt_note, "map-entry": check_map_entry, "idea-note": check_idea_note,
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
    # The revision is an integer, never a boolean (True == 1 in Python), before it is compared.
    integer(r.get("revision"), "revision", 1, 9999)
    if r.get("type") != m.group(1) or r.get("id") != m.group(2) or r.get("revision") != int(m.group(3)):
        raise FormError("the type, id and revision must be those of the path")
    CHECKERS[r["type"]](r)
    return r


def report(argv):
    """(exit code, the one line to print)."""
    if len(argv) != 3:
        return 2, "usage: research_form.py <path-in-repository> <file>"
    try:
        with open(argv[2], "rb") as f:
            data = f.read(MAX_BYTES + 1)
        r = validate(argv[1], data)
    except FormError as e:
        return 1, f"REJECTED: {e}"
    except OSError as e:
        return 1, f"REJECTED: cannot read the file ({e.__class__.__name__})"
    except Exception as e:        # reporting is total: an unexpected error is a refusal, never a crash
        return 1, f"REJECTED: internal error ({e.__class__.__name__})"
    route = "machine-admissible" if r["type"] in MACHINE_ADMISSIBLE else "held for the curator"
    return 0, f"ACCEPTED: {r['type']} {r['id']} r{r['revision']} ({route})"


def main(argv):
    try:
        code, line = report(argv)
    except BaseException as e:    # even KeyboardInterrupt or MemoryError ends in one line
        code, line = 1, f"REJECTED: internal error ({e.__class__.__name__})"
    sys.stdout.write(safe_line(line) + "\n")
    sys.stdout.flush()
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv))
