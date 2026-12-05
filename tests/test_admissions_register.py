#!/usr/bin/env python3
"""The admissions register, admissions/register.md (#160 amendment, section 4).

    python3 -I tests/test_admissions_register.py

The amendment says what the register records (sections 4.2-4.9) and that
H1-H4 are resolved by register entries (sections 4.9 and 10.2). It states no
tests for the register; these checks are the form this repository keeps, and
they check form only. They cannot tell whether a scan was complete, whether an
attempt was missed, whether a cited entry really resolves the hold that cites
it, or whether a state is correct. A resolved hold citing an evidence entry is
accepted whatever that entry says.

The real file is checked for structural validity and for the pinned facts of
the posting only. Nothing here depends on the register's current holds, its
entry ids or its count sentence: every negative is built from a synthetic
register written by this test, and the whole negative suite runs against two
lifecycle states, all holds open and all holds resolved by evidence entries.

  1. The file exists and is a regular file (not a symbolic link).
  2. The posting, as the stated-time reading: the permalink, comment id and
     author id; the source line verbatim; the comment's created_at; the year,
     inferred from created_at; the reading "Dec 5, 2026, 7:00 PM SGT (+08:00)",
     whose UTC value (computed from the stated offset, not compared as
     text) is the effective
     instant 2026-12-05T11:00:00Z; the discrepancy from created_at (computed:
     7 min 20 s); and a maintainer clarification line holding either the
     placeholder `<not yet posted>` or a permalink to another #160 comment.
     For the real file, the clarification is pinned to the posted comment
     7441238057 (its permalink, id, author id and creation time).
  3. Every required section is present.
  4. Every table in the file, nested ones included, has a header, a separator
     and rows of the header's width. The record sections 3-6 and 9 hold
     exactly one table each, with the expected header; a second table, a
     stray row, or a row-like line (two or more `|`) outside a table, whether
     indented or without its leading `|`, is an error.
  5. Every full date-time in the file is a real UTC time: it parses, it
     round-trips, it ends in Z (no offset), and it has seconds.
  6. Entries: ids E<n>, unique, a UTC time, a known kind, a summary.
  7. Attempts: each row well formed (A<n>, unique; an existing `opening`
     entry; aliases; account login and numeric id; title, statement and
     program; a state of section 4.5) with a discriminated opening identity:
     a GitHub opening (`github issue|pull request #<n>, id <numeric id>`,
     optional node id; a plain UTC opening time) or a rehearsal (`local
     sha256 <64 hex>, no GitHub item`, or `git commit <hex>, blob <hex>, no
     GitHub item`; a declared UTC opening time; no GitHub id; no event ids).
     With no row, the section says "None found by this scan" and cites a
     scan entry; no zero is declared.
  8. Transitions: an existing `transition` entry, a registered attempt, states
     of section 4.5, an event time and an observed time. An attempt with
     transitions shows the `To` state of its last one (the State column is a
     view, never the only record).
  9. Corrections: an existing `correction` entry, a UTC time, a corrected
     entry that exists.
 10. Holds: exactly H1-H4, each `open` or `resolved`. A resolved hold cites an
     existing entry that is not a `hold` or `note` entry; an open hold cites
     none and says what would resolve it. While any hold is open, no number
     of counted openings or slots used is stated.
"""

import re
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REGISTER = ROOT / "admissions" / "register.md"

# The pinned facts of the posting (comment 7436767460 on #160).
REPO_ISSUE = "https://github.com/nareshgoud274/qpcp-proofs/issues/160"
PERMALINK = REPO_ISSUE + "#issuecomment-7436767460"
COMMENT_ID = "7436767460"
AUTHOR_ID = "40625465"
SOURCE_LINE = "**Effective from Dec 5, 7:00 PM SGT (date, time and time zone of posting).**"
AS_WRITTEN = "Dec 5, 7:00 PM SGT"
CREATED_AT = "2026-12-05T10:52:40Z"
INSTANT_UTC = "2026-12-05T11:00:00Z"
PLACEHOLDER = "`<not yet posted>`"
# The maintainer's clarification as posted (pinned for the real file only; the
# validator itself accepts the placeholder or any other #160 comment permalink).
CLARIFICATION_PERMALINK = REPO_ISSUE + "#issuecomment-7441238057"
CLARIFICATION_FACTS = ["comment id 7441238057", "author id 40625465", "created\n    2026-12-05T16:21:23Z"]

SECTIONS = [
    "## 1. Governing policy and effective instant",
    "## 2. How to read this register",
    "## 3. Entries",
    "## 4. Attempts",
    "## 5. State transitions",
    "## 6. Holds",
    "## 7. Count",
    "## 8. Scans",
    "## 9. Corrections",
    "## 10. Outside this route",
]
HEADERS = {
    "Entries": ["Entry", "Written (UTC)", "Kind", "Summary"],
    "Attempts": ["Attempt", "Entry", "Aliases", "Account", "Opening time (UTC)", "Opening identity",
                 "Event ids", "Title as opened", "Statement as first proposed", "Program named", "State"],
    "State transitions": ["Entry", "Attempt", "From", "To", "Event (kind, id, time UTC)", "Observed (UTC)", "Note"],
    "Holds": ["Hold", "What it covers", "Status", "Entry", "What would resolve it, or how it was resolved"],
    "Corrections": ["Entry", "Date (UTC)", "Corrects entry", "Correction", "Reason"],
}

ENTRY_KINDS = {"scan", "opening", "transition", "hold", "inventory", "correction", "note"}
STATE_PLAIN = {"opened", "statement-pr-open", "awaiting-decision", "rehearsal (archival)",
               "admitted", "withdrawn", "stale-closed", "over-cap"}
STATE_REASON = re.compile(r"(held|declined|refused) \([^()]+\)")
ACCOUNT = re.compile(r"`[A-Za-z0-9-]+(\[bot\])?` \([1-9]\d*\)")
NONE_CELL = ("—", "-")
# Opening identities (register section 2).
GITHUB_OPENING = re.compile(r"github (issue|pull request) #[1-9]\d*, id [1-9]\d*(, node [A-Za-z0-9_=-]+)?")
LOCAL_OPENING = re.compile(r"local sha256 [0-9a-f]{64}, no GitHub item")
GIT_OPENING = re.compile(r"git commit ([0-9a-f]{40}|[0-9a-f]{64}), blob ([0-9a-f]{40}|[0-9a-f]{64}), no GitHub item")
# Anything that looks like a date-time; each must be a real UTC time with seconds and Z.
DATETIME_LIKE = re.compile(r"\d{4}-\d{1,2}-\d{1,2}T[0-9:.]+(?:Z|[+-]\d{2}:?\d{2})?")
UTC_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
CLARIFICATION = re.compile(r"^ *- Maintainer clarification: (.*)$", re.M)
CLARIFICATION_LINK = re.compile(re.escape(REPO_ISSUE) + r"#issuecomment-([1-9]\d*)")
COUNT_STATED = re.compile(r"(counted openings|slots used)\s*:\s*\d", re.I)

fails = 0


def check(desc, okay, detail=""):
    global fails
    fails += not okay
    print(f"  {'ok  ' if okay else 'FAIL'}  {desc}" + ("" if okay else f": {detail}"))


def parse_utc(s):
    """A real UTC time written YYYY-MM-DDTHH:MM:SSZ, or None (bad shape, impossible date,
    an offset instead of Z, or a form that does not round-trip)."""
    try:
        d = datetime.strptime(s, UTC_FORMAT).replace(tzinfo=timezone.utc)
    except ValueError:
        return None
    return d if d.strftime(UTC_FORMAT) == s else None


def valid_state(s):
    s = s.strip("` ")
    return s in STATE_PLAIN or bool(STATE_REASON.fullmatch(s))


def section(text, heading):
    """The body of the section that starts with `heading`, up to the next `## `."""
    i = text.find("\n" + heading + "\n")
    if i < 0:
        return None
    body = text[i + len(heading) + 2:]
    j = body.find("\n## ")
    return body if j < 0 else body[:j]


def cells(line):
    return [c.strip() for c in line.strip().strip("|").split("|")]


def tables(body):
    """Every Markdown table in `body` (indented ones included), as (header, rows, ok)."""
    out, block = [], []
    for line in body.splitlines() + [""]:
        if line.lstrip().startswith("|"):
            block.append(line)
            continue
        if block:
            head = cells(block[0])
            sep_ok = len(block) >= 2 and all(re.fullmatch(r":?-+:?", c) for c in cells(block[1]))
            sep_ok = sep_ok and len(cells(block[1])) == len(head)
            rows = [cells(l) for l in block[2:]]
            out.append((head, rows, sep_ok and all(len(r) == len(head) for r in rows)))
            block = []
    return out


def section_table(text, name, errs):
    """The rows of the one table of the record section `name`."""
    heading = [h for h in SECTIONS if h.split(" ", 2)[2] == name][0]
    ts = tables(section(text, heading))
    if len(ts) != 1:
        errs.append("table-count:" + name)
    # A row-like line that is not part of a table (a pipe-less or indented stray row).
    for line in section(text, heading).splitlines():
        if line.count("|") >= 2 and not line.startswith("|"):
            errs.append("table-stray:" + name)
            break
    if not ts:
        return []
    head, rows, _ = ts[0]
    if any(h != HEADERS[name] for h, _, _ in ts):
        errs.append("table-header:" + name)
    return [r for t in ts for r in t[1] if len(r) == len(HEADERS[name])] + \
        [None for t in ts for r in t[1] if len(r) != len(HEADERS[name])]


def validate_posting(text, errs):
    """The posting facts, the stated-time reading computed from them."""
    for code, needle in [("permalink", f"<{PERMALINK}>"), ("comment-id", f"comment id {COMMENT_ID}"),
                         ("author-id", f"author id {AUTHOR_ID}"),
                         ("source-line", f"Source line, verbatim: `{SOURCE_LINE}`"),
                         ("created-at", f"Comment created_at: {CREATED_AT}")]:
        if needle not in text:
            errs.append(code)
    created = parse_utc(CREATED_AT)
    m = re.search(r"Year: (\d{4}), inferred from the comment's created_at", text)
    if not m or int(m.group(1)) != created.year:
        errs.append("year")
    m = re.search(r"Reading: (\w{3}) (\d{1,2}), (\d{4}), (\d{1,2}):(\d\d) (AM|PM) SGT \(([+-])(\d\d):(\d\d)\)$",
                  text, re.M)
    m_utc = re.search(r"Effective instant \(UTC\): (\S+)$", text, re.M)
    instant = parse_utc(m_utc.group(1)) if m_utc else None
    if not m_utc or m_utc.group(1) != INSTANT_UTC or instant is None:
        errs.append("instant-utc")
    if not m:
        errs.append("reading")
    else:
        mon, day, year, hh, mm, ampm, sign, oh, om = m.groups()
        if f"{mon} {day}, {int(hh)}:{mm} {ampm} SGT" != AS_WRITTEN or int(year) != created.year:
            errs.append("reading")
        try:
            local = datetime.strptime(f"{mon} {day} {year} {hh}:{mm} {ampm}", "%b %d %Y %I:%M %p")
            offset = (1 if sign == "+" else -1) * timedelta(hours=int(oh), minutes=int(om))
            as_utc = local.replace(tzinfo=timezone(offset)).astimezone(timezone.utc)
        except ValueError:
            as_utc = None
        if instant is not None and as_utc != instant:
            errs.append("reading-mismatch")
    m = re.search(r"Discrepancy, preserved: (\d+) min (\d+) s\.", text)
    if not m or instant is None or timedelta(minutes=int(m.group(1)), seconds=int(m.group(2))) != instant - created:
        errs.append("discrepancy")
    found = CLARIFICATION.findall(text)
    if len(found) != 1:
        errs.append("clarification")
    else:
        v = found[0].strip()
        link = CLARIFICATION_LINK.fullmatch(v.strip("<>")) if v.startswith("<") == v.endswith(">") else None
        if not (v == PLACEHOLDER or (link and link.group(1) != COMMENT_ID)):
            errs.append("clarification")


def validate(text):
    """A list of error codes; empty if the register is well formed."""
    errs = []
    validate_posting(text, errs)
    for h in SECTIONS:
        if section(text, h) is None:
            errs.append("section:" + h.split(" ", 2)[2])
    if any(e.startswith("section:") for e in errs):
        return errs
    # Every table in the file is well shaped.
    if not all(ok for _, _, ok in tables(text)):
        errs.append("table-shape")
    # Every date-time is a real UTC time.
    for s in DATETIME_LIKE.findall(text):
        if parse_utc(s) is None:
            errs.append("utc-invalid")
            break
    # Entries.
    entries = {}
    for r in section_table(text, "Entries", errs):
        if (r is None or not re.fullmatch(r"E[1-9]\d*", r[0]) or not parse_utc(r[1])
                or r[2].strip("`") not in ENTRY_KINDS or not r[3]):
            errs.append("entry-row")
            continue
        if r[0] in entries:
            errs.append("entry-duplicate")
        entries[r[0]] = r[2].strip("`")
    if not entries:
        errs.append("entries-empty")
    # Attempts.
    attempts = {}
    rows = section_table(text, "Attempts", errs)
    for r in rows:
        if r is None:
            errs.append("attempt-row")
            continue
        a, entry, aliases, account, opened, ident, events, title, statement, program, state = r
        if not (re.fullmatch(r"A[1-9]\d*", a) and entries.get(entry) == "opening" and aliases
                and ACCOUNT.fullmatch(account) and title and statement and program and valid_state(state)):
            errs.append("attempt-row")
            continue
        ident = ident.strip("`")
        if GITHUB_OPENING.fullmatch(ident):
            ok = parse_utc(opened) is not None and bool(events)
        elif LOCAL_OPENING.fullmatch(ident) or GIT_OPENING.fullmatch(ident):
            ok = (opened.endswith(" (declared)") and parse_utc(opened[:-len(" (declared)")]) is not None
                  and events in NONE_CELL)
        else:
            ok = False
        if not ok:
            errs.append("attempt-opening")
            continue
        if a in attempts:
            errs.append("attempt-duplicate")
        attempts[a] = state.strip("` ")
    body = section(text, SECTIONS[3])
    if not rows:
        m = re.search(r"None found by this scan \(entry (E\d+)\)", body)
        if not m or entries.get(m.group(1)) != "scan":
            errs.append("attempts-empty-unstated")
    if re.search(r"\b(zero|no) attempts (exist|were made|have been made)\b", text, re.I):
        errs.append("zero-declared")
    # Transitions.
    last = {}
    for r in section_table(text, "State transitions", errs):
        ev_time = re.search(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", r[4]) if r else None
        if not (r and entries.get(r[0]) == "transition" and r[1] in attempts and valid_state(r[2])
                and valid_state(r[3]) and ev_time and parse_utc(ev_time.group(0)) and parse_utc(r[5])):
            errs.append("transition-row")
            continue
        last[r[1]] = r[3].strip("` ")
    for a, to in last.items():
        if attempts[a] != to:
            errs.append(f"state-view:{a}")
    # Corrections.
    for r in section_table(text, "Corrections", errs):
        if not (r and entries.get(r[0]) == "correction" and parse_utc(r[1]) and r[2] in entries
                and r[3] and r[4]):
            errs.append("correction-row")
    # Holds.
    holds = {}
    for r in section_table(text, "Holds", errs):
        if r is None or not re.fullmatch(r"H[1-4]", r[0]):
            errs.append("hold-row")
            continue
        if r[0] in holds:
            errs.append("hold-duplicate")
        holds[r[0]] = r
    any_open = False
    for h in ("H1", "H2", "H3", "H4"):
        if h not in holds:
            errs.append(f"hold-missing:{h}")
            any_open = True
            continue
        _, _, status, entry, resolve = holds[h]
        status = status.strip("`")
        if status == "resolved":
            if not re.fullmatch(r"E[1-9]\d*", entry):
                errs.append(f"hold-resolved-without-entry:{h}")
            elif entry not in entries:
                errs.append(f"hold-entry-unknown:{h}")
            elif entries[entry] in ("hold", "note"):
                errs.append(f"hold-entry-circular:{h}")
        else:
            any_open = True
            if status != "open":
                errs.append(f"hold-status:{h}")
                continue
            if entry not in NONE_CELL + ("",):
                errs.append(f"hold-open-with-entry:{h}")
            if not resolve:
                errs.append(f"hold-open-unexplained:{h}")
    if any_open and COUNT_STATED.search(section(text, SECTIONS[6])):
        errs.append("count-declared-while-held")
    return errs


# ---------------------------------------------------------------------------
# Self-contained fixtures: synthetic registers written here, never derived from
# the real file. Entry ids are deliberately not E1, E2, ...

HEX64 = "3f" * 32
HEX40 = "a1" * 20
HEX40B = "b2" * 20
POSTING = f"""## 1. Governing policy and effective instant

- **Policy:** <{PERMALINK}> (comment id {COMMENT_ID}, author id {AUTHOR_ID}).
- **Effective instant: the stated-time reading.**
  - Source line, verbatim: `{SOURCE_LINE}`
  - Comment created_at: {CREATED_AT}
  - Year: 2026, inferred from the comment's created_at; the source line states no year.
  - Reading: Dec 5, 2026, 7:00 PM SGT (+08:00)
  - Effective instant (UTC): {INSTANT_UTC}
  - Discrepancy, preserved: 7 min 20 s. Synthetic.
  - Maintainer clarification: {PLACEHOLDER}
"""
ROW_GITHUB = ("| A4 | E12 | issue #901 (id 5001); pull request #902 (id 5002) | `someone` (123) "
              "| 2026-12-06T01:00:00Z | github issue #901, id 5001 | 9001 | Proposal: x "
              f"| blob `{HEX40}` | foundations | `held (admission not enabled)` |")
ROW_LOCAL = ("| A7 | E13 | rehearsal record (E13) | `other` (456) | 2026-12-01T09:30:00Z (declared) "
             f"| local sha256 {HEX64}, no GitHub item | — | (none: a local draft) "
             f"| sha256 `{HEX64}` | foundations | `rehearsal (archival)` |")
ROW_GIT = ("| A9 | E14 | rehearsal record (E14) | `third` (789) | 2026-12-02T09:30:00Z (declared) "
           f"| git commit {HEX40}, blob {HEX40B}, no GitHub item | — | (none: a draft commit) "
           f"| blob `{HEX40B}` | geometry | `rehearsal (archival)` |")
ROW_TRANSITION = ("| E15 | A4 | `opened` | `held (admission not enabled)` | issue event 9002, "
                  "2026-12-06T01:00:05Z | 2026-12-06T02:00:00Z | synthetic |")
ROW_CORRECTION = "| E19 | 2026-12-07T00:00:00Z | E7 | synthetic correction | synthetic |"
HOLD_TEXT = {"H1": "declared inventory", "H2": "openings before the instant",
             "H3": "deleted or transferred openings", "H4": "unlisted contents"}
RESOLVER = {"H1": "E16", "H2": "E7", "H3": "E17", "H4": "E18"}


def hold_row(h, state):
    if state == "resolved":
        return f"| {h} | {HOLD_TEXT[h]} | `resolved` | {RESOLVER[h]} | resolved by {RESOLVER[h]} |"
    return f"| {h} | {HOLD_TEXT[h]} | `open` | — | a dated evidence entry |"


def build(state, with_attempts=True):
    """A complete synthetic register; `state` is "open" (all holds open) or "resolved"
    (all holds resolved by evidence entries)."""
    def tbl(name, rows):
        h = HEADERS[name]
        return "| " + " | ".join(h) + " |\n|" + "---|" * len(h) + "\n" + "".join(r + "\n" for r in rows)
    entries = [
        "| E5 | 2026-12-05T12:00:00Z | `note` | synthetic note |",
        "| E7 | 2026-12-05T12:00:00Z | `scan` | synthetic scan |",
        "| E8 | 2026-12-05T12:00:00Z | `hold` | synthetic hold status |",
    ]
    if with_attempts:
        entries += [
            "| E12 | 2026-12-06T03:00:00Z | `opening` | synthetic GitHub opening, A4 |",
            "| E13 | 2026-12-06T03:00:00Z | `opening` | synthetic local rehearsal, A7 |",
            "| E14 | 2026-12-06T03:00:00Z | `opening` | synthetic commit-and-blob rehearsal, A9 |",
            "| E15 | 2026-12-06T03:00:00Z | `transition` | synthetic transition, A4 |",
        ]
    entries += [
        "| E16 | 2026-12-06T04:00:00Z | `inventory` | synthetic declared inventory |",
        "| E17 | 2026-12-06T04:00:00Z | `scan` | synthetic deletion evidence |",
        "| E18 | 2026-12-06T04:00:00Z | `scan` | synthetic contents read |",
        "| E19 | 2026-12-07T00:00:00Z | `correction` | synthetic correction |",
    ]
    attempts = tbl("Attempts", [ROW_GITHUB, ROW_LOCAL, ROW_GIT] if with_attempts else [])
    if not with_attempts:
        attempts += "\nNone found by this scan (entry E7).\n"
    count = ("Counted openings: 3. Slots used: 3." if state == "resolved"
             else "No number is given while a hold is open.")
    return "\n".join([
        "# Admissions register (synthetic)\n",
        POSTING,
        "## 2. How to read this register\n\nSynthetic.\n",
        "## 3. Entries\n\n" + tbl("Entries", entries),
        "## 4. Attempts\n\n" + attempts,
        "## 5. State transitions\n\n" + tbl("State transitions", [ROW_TRANSITION] if with_attempts else []),
        "## 6. Holds\n\n" + tbl("Holds", [hold_row(h, state) for h in ("H1", "H2", "H3", "H4")]),
        "## 7. Count\n\n" + count + "\n",
        "## 8. Scans\n\n- A nested table:\n\n  | Read | Time (UTC) |\n  |---|---|\n  | items | 2026-12-05T12:00:00Z |\n",
        "## 9. Corrections\n\n" + tbl("Corrections", [ROW_CORRECTION]),
        "## 10. Outside this route\n\nSynthetic.\n",
    ])


def sub(s, old, new):
    assert s.count(old) == 1, old
    return s.replace(old, new, 1)


def suite(state):
    """The whole negative suite against the fixture in lifecycle state `state`."""
    base = build(state)
    check(f"[{state}] the synthetic register (GitHub, local and commit-and-blob openings) is valid",
          validate(base) == [], validate(base))
    empty = build(state, with_attempts=False)
    check(f"[{state}] the synthetic register with no attempt is valid", validate(empty) == [], validate(empty))

    def neg(desc, mutated, expected):
        got = validate(mutated)
        check(f"[{state}] {desc} -> {expected}", expected in got, got)

    def pos(desc, mutated):
        got = validate(mutated)
        check(f"[{state}] {desc} is accepted", got == [], got)

    # The posting.
    neg("permalink altered", sub(base, PERMALINK, PERMALINK[:-1] + "1"), "permalink")
    neg("comment id altered", sub(base, f"comment id {COMMENT_ID}", "comment id 7436767461"), "comment-id")
    neg("author id altered", sub(base, f"author id {AUTHOR_ID}", "author id 40625466"), "author-id")
    neg("source line without its Markdown markers",
        sub(base, f"`{SOURCE_LINE}`", f"`{SOURCE_LINE.strip('*')}`"), "source-line")
    neg("created_at altered", sub(base, f"created_at: {CREATED_AT}", "created_at: 2026-12-05T10:52:41Z"),
        "created-at")
    neg("year inferred wrongly", sub(base, "Year: 2026", "Year: 2025"), "year")
    neg("reading with another year", sub(base, "Dec 5, 2026, 7:00", "Dec 5, 2025, 7:00"), "reading")
    neg("reading with another time", sub(base, "2026, 7:00 PM", "2026, 7:30 PM"), "reading")
    neg("reading with another offset", sub(base, "SGT (+08:00)", "SGT (+09:00)"), "reading-mismatch")
    neg("reading with a negative offset", sub(base, "SGT (+08:00)", "SGT (-08:00)"), "reading-mismatch")
    neg("reading with no offset", sub(base, "SGT (+08:00)", "SGT"), "reading")
    neg("UTC instant altered", sub(base, f"(UTC): {INSTANT_UTC}", "(UTC): 2026-12-05T10:52:40Z"), "instant-utc")
    neg("UTC instant written with an offset", sub(base, f"(UTC): {INSTANT_UTC}", "(UTC): 2026-12-05T19:00:00+08:00"),
        "instant-utc")
    neg("discrepancy altered", sub(base, "7 min 20 s.", "7 min 0 s."), "discrepancy")
    neg("discrepancy missing", sub(base, "Discrepancy, preserved: 7 min 20 s.", "Synthetic."), "discrepancy")
    good = f"{REPO_ISSUE}#issuecomment-7499999999"
    pos("a clarification permalink to another #160 comment", sub(base, PLACEHOLDER, good))
    pos("a clarification permalink in angle brackets", sub(base, PLACEHOLDER, f"<{good}>"))
    neg("clarification line missing", sub(base, f"  - Maintainer clarification: {PLACEHOLDER}\n", ""),
        "clarification")
    neg("clarification neither placeholder nor permalink", sub(base, PLACEHOLDER, "pending"), "clarification")
    neg("clarification citing the amendment itself", sub(base, PLACEHOLDER, PERMALINK), "clarification")
    neg("clarification on another issue", sub(base, PLACEHOLDER, good.replace("/160#", "/161#")), "clarification")
    neg("clarification line twice", sub(base, f"clarification: {PLACEHOLDER}\n",
                                        f"clarification: {PLACEHOLDER}\n  - Maintainer clarification: {PLACEHOLDER}\n"),
        "clarification")
    # Sections and tables.
    neg("a section missing", sub(base, SECTIONS[5] + "\n", "## 6. Hold list\n"), "section:Holds")
    neg("a second attempts table after a blank line",
        sub(base, ROW_GIT + "\n", ROW_GIT + "\n\n" + "| " + " | ".join(HEADERS["Attempts"]) + " |\n|"
            + "---|" * 11 + "\n" + ROW_GIT + "\n"), "table-count:Attempts")
    neg("a pipe-less stray attempt row", sub(base, ROW_GIT + "\n", ROW_GIT + "\n\n" + ROW_GIT.strip("| ") + "\n"),
        "table-stray:Attempts")
    neg("an indented stray attempt row", sub(base, ROW_GIT + "\n", ROW_GIT + "\n\n  " + ROW_GIT + "\n"),
        "table-stray:Attempts")
    neg("a stray duplicate attempt row after a blank line", sub(base, ROW_GIT + "\n", ROW_GIT + "\n\n" + ROW_GIT + "\n"),
        "table-shape")
    neg("a holds table with another header", sub(base, "| Hold | What it covers |", "| Hold | Covers |"),
        "table-header:Holds")
    neg("a row wider than its header in a nested table",
        sub(base, "  | items | 2026-12-05T12:00:00Z |", "  | items | 2026-12-05T12:00:00Z | extra |"), "table-shape")
    neg("an attempt row with a missing column", sub(base, "| foundations | `held", "| `held"), "table-shape")
    # Times.
    neg("an impossible date in prose", base + "\nRead at 2026-02-31T25:61:99Z.\n", "utc-invalid")
    neg("an offset instead of Z in prose", base + "\nRead at 2026-12-05T19:00:00+08:00.\n", "utc-invalid")
    neg("a time without seconds in prose", base + "\nRead at 2026-12-05T11:00Z.\n", "utc-invalid")
    neg("a date that does not round-trip", base + "\nRead at 2026-1-05T11:00:00Z.\n", "utc-invalid")
    # Entries.
    neg("entry with a malformed id", sub(base, "\n| E7 |", "\n| X7 |"), "entry-row")
    neg("entry with an unknown kind", sub(base, "| `scan` | synthetic scan |", "| `vote` | synthetic scan |"),
        "entry-row")
    neg("entry with an impossible time", sub(base, "| E5 | 2026-12-05T12:00:00Z", "| E5 | 2026-02-30T12:00:00Z"),
        "entry-row")
    neg("duplicate entry id", sub(base, "\n| E8 |", "\n| E7 |"), "entry-duplicate")
    ent = section(base, SECTIONS[2])
    neg("no entries at all", base.replace(ent, "\n" + "| " + " | ".join(HEADERS["Entries"]) + " |\n|---|---|---|---|\n\n", 1),
        "entries-empty")
    # Attempts: ordinary identity.
    neg("attempt id malformed", sub(base, "| A4 | E12 |", "| B4 | E12 |"), "attempt-row")
    neg("attempt cites a missing entry", sub(base, "| A4 | E12 |", "| A4 | E99 |"), "attempt-row")
    neg("attempt cites a non-opening entry", sub(base, "| A4 | E12 |", "| A4 | E7 |"), "attempt-row")
    neg("attempt account without numeric id", sub(base, "`someone` (123)", "`someone`"), "attempt-row")
    neg("attempt without a title as opened", sub(base, "| Proposal: x |", "|  |"), "attempt-row")
    neg("attempt with an unknown state", sub(base, "| foundations | `held (admission not enabled)` |",
                                             "| foundations | `pending` |"), "attempt-row")
    neg("attempt held without a reason", sub(base, "| foundations | `held (admission not enabled)` |",
                                             "| foundations | `held` |"), "attempt-row")
    neg("duplicate attempt id", sub(base, "| A9 | E14 |", "| A4 | E14 |"), "attempt-duplicate")
    # Attempts: the discriminated opening identity, GitHub form.
    neg("GitHub opening without its numeric id", sub(base, "github issue #901, id 5001", "github issue #901"),
        "attempt-opening")
    neg("GitHub opening with a non-decimal id", sub(base, "#901, id 5001", "#901, id x5001"), "attempt-opening")
    neg("GitHub opening with id 0", sub(base, "#901, id 5001", "#901, id 0"), "attempt-opening")
    neg("GitHub opening with no item kind", sub(base, "github issue #901, id 5001", "github #901, id 5001"),
        "attempt-opening")
    neg("GitHub opening time not UTC", sub(base, "| 2026-12-06T01:00:00Z | github", "| Dec 6 | github"),
        "attempt-opening")
    neg("GitHub opening time impossible", sub(base, "| 2026-12-06T01:00:00Z | github", "| 2026-12-32T01:00:00Z | github"),
        "attempt-opening")
    neg("GitHub opening with a declared time", sub(base, "| 2026-12-06T01:00:00Z | github",
                                                   "| 2026-12-06T01:00:00Z (declared) | github"), "attempt-opening")
    pos("a GitHub opening with a node id", sub(base, "github issue #901, id 5001", "github issue #901, id 5001, node I_kwDO12"))
    pos("a GitHub opening by a pull request with no event ids",
        sub(base, "github issue #901, id 5001 | 9001 |", "github pull request #902, id 5002 | — |"))
    # Attempts: the discriminated opening identity, local and commit-and-blob forms.
    lid = f"local sha256 {HEX64}, no GitHub item"
    neg("local rehearsal with a GitHub id", sub(base, lid, lid + ", id 5003"), "attempt-opening")
    neg("local rehearsal with an issue number", sub(base, lid, f"local sha256 {HEX64}, issue #903"), "attempt-opening")
    neg("local rehearsal with a short hash", sub(base, lid, lid.replace(HEX64, HEX64[:12])), "attempt-opening")
    neg("local rehearsal with an uppercase hash", sub(base, lid, lid.replace(HEX64, HEX64.upper())), "attempt-opening")
    neg("local rehearsal with no hash", sub(base, lid, "local sha256, no GitHub item"), "attempt-opening")
    neg("local rehearsal with no opening time", sub(base, "| 2026-12-01T09:30:00Z (declared) |", "| — |"),
        "attempt-opening")
    neg("local rehearsal time not marked declared", sub(base, "| 2026-12-01T09:30:00Z (declared) |",
                                                        "| 2026-12-01T09:30:00Z |"), "attempt-opening")
    neg("local rehearsal with an impossible declared time",
        sub(base, "| 2026-12-01T09:30:00Z (declared) |", "| 2026-11-31T09:30:00Z (declared) |"), "attempt-opening")
    neg("local rehearsal with event ids", sub(base, "no GitHub item | — | (none: a local draft)",
                                              "no GitHub item | 9003 | (none: a local draft)"), "attempt-opening")
    neg("local rehearsal with id 0 as its GitHub id", sub(base, lid, lid + ", id 0"), "attempt-opening")
    gid = f"git commit {HEX40}, blob {HEX40B}, no GitHub item"
    neg("commit-and-blob rehearsal with a short commit", sub(base, gid, gid.replace(HEX40, HEX40[:7], 1)),
        "attempt-opening")
    neg("commit-and-blob rehearsal without its blob", sub(base, gid, f"git commit {HEX40}, no GitHub item"),
        "attempt-opening")
    neg("commit-and-blob rehearsal with a GitHub id", sub(base, gid, gid + ", id 5004"), "attempt-opening")
    pos("a commit-and-blob rehearsal with 64-digit object ids", sub(base, gid, f"git commit {HEX64}, blob {HEX64}, no GitHub item"))
    # Attempts: none entered.
    neg("attempts empty without the scan statement", sub(empty, "None found by this scan", "Nothing here"),
        "attempts-empty-unstated")
    neg("attempts empty citing a non-scan entry", sub(empty, "(entry E7)", "(entry E5)"), "attempts-empty-unstated")
    neg("attempts empty citing a missing entry", sub(empty, "(entry E7)", "(entry E99)"), "attempts-empty-unstated")
    neg("a declaration of zero attempts", base + "\nZero attempts exist.\n", "zero-declared")
    # Transitions.
    neg("transition for an unregistered attempt", sub(base, "| E15 | A4 |", "| E15 | A5 |"), "transition-row")
    neg("transition with an unknown state", sub(base, "| E15 | A4 | `opened` |", "| E15 | A4 | `open` |"),
        "transition-row")
    neg("transition citing a missing entry", sub(base, "| E15 | A4 |", "| E77 | A4 |"), "transition-row")
    neg("transition citing a non-transition entry", sub(base, "| E15 | A4 |", "| E7 | A4 |"), "transition-row")
    neg("transition with an impossible event time", sub(base, "9002, 2026-12-06T01:00:05Z", "9002, 2026-12-06T01:00:65Z"),
        "transition-row")
    neg("transition with an impossible observed time", sub(base, "| 2026-12-06T02:00:00Z | synthetic |",
                                                           "| 2026-13-06T02:00:00Z | synthetic |"), "transition-row")
    neg("a State view that is not the last transition's To state",
        sub(base, "| foundations | `held (admission not enabled)` |", "| foundations | `opened` |"), "state-view:A4")
    # Corrections.
    neg("correction of a missing entry", sub(base, "| E19 | 2026-12-07T00:00:00Z | E7 |",
                                             "| E19 | 2026-12-07T00:00:00Z | E99 |"), "correction-row")
    neg("correction citing a non-correction entry", sub(base, "| E19 | 2026-12-07T00:00:00Z | E7 |",
                                                        "| E7 | 2026-12-07T00:00:00Z | E13 |"), "correction-row")
    # Holds, in this lifecycle state.
    for h in ("H1", "H2", "H3", "H4"):
        line = hold_row(h, state)
        neg(f"{h} missing", sub(base, line + "\n", ""), f"hold-missing:{h}")
        neg(f"{h} resolved with no entry", sub(base, line, f"| {h} | x | `resolved` | — | x |"),
            f"hold-resolved-without-entry:{h}")
        neg(f"{h} resolved citing a nonexistent entry", sub(base, line, f"| {h} | x | `resolved` | E999 | x |"),
            f"hold-entry-unknown:{h}")
        for circular in ("E5", "E8"):
            neg(f"{h} resolved citing the non-evidence entry {circular}",
                sub(base, line, f"| {h} | x | `resolved` | {circular} | x |"), f"hold-entry-circular:{h}")
        neg(f"{h} with an unknown status", sub(base, line, f"| {h} | x | `closed` | — | x |"), f"hold-status:{h}")
        neg(f"{h} open but citing an entry", sub(base, line, f"| {h} | x | `open` | E7 | x |"),
            f"hold-open-with-entry:{h}")
        neg(f"{h} open with nothing said about what resolves it", sub(base, line, f"| {h} | x | `open` | — |  |"),
            f"hold-open-unexplained:{h}")
    neg("a hold row H5", sub(base, "\n| H1 |", "\n| H5 | x | `open` | — | x |\n| H1 |"), "hold-row")
    neg("duplicate hold row", sub(base, "\n| H1 |", "\n| H1 | x | `open` | — | x |\n| H1 |"), "hold-duplicate")
    # The count, in this lifecycle state.
    if state == "open":
        neg("a count stated while holds are open", sub(base, "No number is given while a hold is open.",
                                                       "Counted openings: 0"), "count-declared-while-held")
        neg("slots stated while holds are open", sub(base, "No number is given while a hold is open.",
                                                     "Slots used: 2"), "count-declared-while-held")
        resolved_all = base
        for h in ("H1", "H2", "H3", "H4"):
            resolved_all = sub(resolved_all, hold_row(h, "open"), hold_row(h, "resolved"))
        pos("resolving every hold by an evidence entry", resolved_all)
    else:
        pos("a count stated once every hold is resolved", base)
        neg("a count stated after one hold is reopened",
            sub(base, hold_row("H3", "resolved"), hold_row("H3", "open")), "count-declared-while-held")
        neg("a count stated with one hold missing",
            sub(base, hold_row("H2", "resolved") + "\n", ""), "count-declared-while-held")


def file_ok(path):
    return path.is_file() and not path.is_symlink()


def main():
    print("1. The file")
    check("admissions/register.md exists and is a regular file", file_ok(REGISTER))
    with tempfile.TemporaryDirectory() as d:
        missing, link = Path(d) / "register.md", Path(d) / "link.md"
        check("negative: a missing register is refused", not file_ok(missing))
        link.symlink_to(REGISTER)
        check("negative: a register that is a symbolic link is refused", not file_ok(link))
    if not REGISTER.is_file():
        return
    text = REGISTER.read_text()

    print("2-10. The register on this tree: structure and the pinned posting facts")
    errs = validate(text)
    check("validate(register.md) reports no error", errs == [], errs)
    check("the maintainer's clarification is the posted comment 7441238057",
          f"Maintainer clarification: <{CLARIFICATION_PERMALINK}>" in text
          and all(f in text for f in CLARIFICATION_FACTS))

    for state in ("open", "resolved"):
        print(f"Negatives against a synthetic register with every hold {state}")
        suite(state)


main()
print("FAIL" if fails else "all register checks passed")
sys.exit(1 if fails else 0)
