#!/usr/bin/env python3
"""The admissions register, admissions/register.md (#160 amendment, section 4).

    python3 -I tests/test_admissions_register.py

The amendment says what the register records (sections 4.2-4.9) and that
H1-H4 are resolved by register entries (sections 4.9 and 10.2). It states no
tests for the register; these checks are the form this repository keeps, and
they check form only. They cannot tell whether a scan was complete, whether an
attempt was missed, or whether a hold is truly resolved.

  1. The file exists and is a regular file (not a symbolic link).
  2. It names the governing comment exactly as posted: its permalink, comment
     id, author id and creation time, and the effective instant as written
     ("Dec 5, 7:00 PM SGT") with its UTC reading 2026-12-05T11:00:00Z.
  3. Every required section is present.
  4. The entries table: ids E<n>, unique, each with a UTC date, a known kind
     and a summary.
  5. The attempts table: every row is well formed (attempt id A<n>, unique; an
     existing opening entry; account login and numeric id; opening time in
     UTC with the item's numeric id; title, statement and program as first
     proposed; a state of section 4.5). With no row, the section says
     "None found by this scan" and cites a scan entry, and never declares zero
     attempts.
  6. The transitions table: every row names a registered attempt, an existing
     entry, states of section 4.5, an event time and an observed time.
  7. The holds table: exactly H1, H2, H3 and H4, each `open` or `resolved`.
     A resolved hold cites an entry that exists in the entries table; an open
     hold cites none and says what would resolve it. While any hold is open,
     the count is stated as not established and no number of slots is given.
     A resolved hold may not cite a `hold` or `note` entry (that would be
     circular: an entry has to record the evidence).
  8. Negatives: for each check, a mutated copy of a synthetic register (one
     with a well-formed attempt row, so that the row checks are not vacuous)
     reports its expected error; a missing file and a symbolic link are
     refused.
"""

import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REGISTER = ROOT / "admissions" / "register.md"

PERMALINK = "https://github.com/nareshgoud274/qpcp-proofs/issues/160#issuecomment-7436767460"
COMMENT_ID = "7436767460"
AUTHOR_ID = "40625465"
CREATED_AT = "2026-12-05T10:52:40Z"
AS_WRITTEN = "Dec 5, 7:00 PM SGT"
INSTANT_UTC = "2026-12-05T11:00:00Z"
INSTANT_LINE = "Dec 5, 2026, 7:00 PM SGT (+08:00) — as written: 'Dec 5, 7:00 PM SGT'"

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

ENTRY_KINDS = {"scan", "opening", "transition", "hold", "inventory", "correction", "note"}
STATE_PLAIN = {"opened", "statement-pr-open", "awaiting-decision", "rehearsal (archival)",
               "admitted", "withdrawn", "stale-closed", "over-cap"}
STATE_REASON = re.compile(r"(held|declined|refused) \([^()]+\)")
UTC = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ")
ACCOUNT = re.compile(r"`[A-Za-z0-9-]+(\[bot\])?` \(\d+\)")

fails = 0


def check(desc, okay, detail=""):
    global fails
    fails += not okay
    print(f"  {'ok  ' if okay else 'FAIL'}  {desc}" + ("" if okay else f": {detail}"))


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


def table(body):
    """Data rows of the first Markdown table in `body`, as lists of stripped cells."""
    rows, seen_header = [], False
    for line in body.splitlines():
        if not line.startswith("|"):
            if seen_header:
                break
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if not seen_header:
            seen_header = True
            continue
        if all(re.fullmatch(r":?-+:?", c) for c in cells):
            continue
        rows.append(cells)
    return rows


def validate(text):
    """A list of error codes; empty if the register is well formed."""
    errs = []
    # 2. The governing comment and the instant, exactly as posted.
    for code, needle in [("permalink", PERMALINK), ("comment-id", f"comment id {COMMENT_ID}"),
                         ("author-id", f"author id {AUTHOR_ID}"), ("created-at", f"created {CREATED_AT}"),
                         ("as-written", f'as written: "{AS_WRITTEN}"'), ("instant-line", INSTANT_LINE),
                         ("instant-utc", f"Effective instant (UTC): {INSTANT_UTC}")]:
        if needle not in text:
            errs.append(code)
    # 3. Sections.
    for h in SECTIONS:
        if section(text, h) is None:
            errs.append("section:" + h.split(" ", 2)[2])
    if any(e.startswith("section:") for e in errs):
        return errs
    # 4. Entries.
    entries = {}
    for r in table(section(text, SECTIONS[2])):
        if (len(r) != 4 or not re.fullmatch(r"E[1-9]\d*", r[0]) or not UTC.fullmatch(r[1])
                or r[2].strip("`") not in ENTRY_KINDS or not r[3]):
            errs.append("entry-row")
            continue
        if r[0] in entries:
            errs.append("entry-duplicate")
        entries[r[0]] = r[2].strip("`")
    if not entries:
        errs.append("entries-empty")
    # 5. Attempts.
    body = section(text, SECTIONS[3])
    attempts = set()
    rows = table(body)
    for r in rows:
        ok = (len(r) == 11 and re.fullmatch(r"A[1-9]\d*", r[0]) and r[1] in entries
              and entries[r[1]] == "opening" and r[2] and ACCOUNT.fullmatch(r[3])
              and UTC.fullmatch(r[4]) and re.fullmatch(r"\d+", r[5]) and r[6] and r[7]
              and r[8] and r[9] and valid_state(r[10]))
        if not ok:
            errs.append("attempt-row")
            continue
        if r[0] in attempts:
            errs.append("attempt-duplicate")
        attempts.add(r[0])
    if not rows:
        m = re.search(r"None found by this scan \(entry (E\d+)\)", body)
        if not m or entries.get(m.group(1)) != "scan":
            errs.append("attempts-empty-unstated")
    if re.search(r"\b(zero|no) attempts (exist|were made|have been made)\b", text, re.I):
        errs.append("zero-declared")
    # 6. Transitions.
    for r in table(section(text, SECTIONS[4])):
        if not (len(r) == 7 and r[0] in entries and r[1] in attempts and valid_state(r[2])
                and valid_state(r[3]) and r[4] and UTC.search(r[4]) and UTC.fullmatch(r[5])):
            errs.append("transition-row")
    # 7. Holds.
    holds = {}
    for r in table(section(text, SECTIONS[5])):
        if len(r) != 5 or not re.fullmatch(r"H[1-4]", r[0]):
            errs.append("hold-row")
            continue
        if r[0] in holds:
            errs.append("hold-duplicate")
        holds[r[0]] = r
    for h in ("H1", "H2", "H3", "H4"):
        if h not in holds:
            errs.append(f"hold-missing:{h}")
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
        elif status == "open":
            if entry not in ("—", "-", ""):
                errs.append(f"hold-open-with-entry:{h}")
            if not resolve:
                errs.append(f"hold-open-unexplained:{h}")
        else:
            errs.append(f"hold-status:{h}")
    any_open = any(holds.get(h, [None, None, "open"])[2].strip("`") != "resolved"
                   for h in ("H1", "H2", "H3", "H4"))
    count = section(text, SECTIONS[6])
    if any_open:
        if "Counted openings: not established" not in count:
            errs.append("count-not-held")
        if re.search(r"Slots used: \d", count):
            errs.append("count-declared-while-held")
    return errs


def synthetic(base):
    """`base` with one attempt, its opening entry E90 and a transition entry E91."""
    s = base.replace(
        "\n| E1 |",
        "\n| E90 | 2026-12-06T00:00:00Z | `opening` | Synthetic opening, A1 |"
        "\n| E91 | 2026-12-06T00:00:00Z | `transition` | Synthetic transition, A1 |\n| E1 |", 1)
    row = ("| A1 | E90 | issue #999 (id 1) | `someone` (123) | 2026-12-06T00:00:00Z | 1 | 1 "
           "| Proposal: x | blob `abc` | foundations | `held (admission not enabled)` |")
    body = section(s, SECTIONS[3])
    new = re.sub(r"(\|---.*\|\n)", lambda m: m.group(1) + row + "\n", body, count=1)
    new = new.replace("None found by this scan", "Listed above (was: none found by this scan)")
    s = s.replace(body, new, 1)
    tbody = section(s, SECTIONS[4])
    trow = ("| E91 | A1 | `opened` | `held (admission not enabled)` | issue event 1, "
            "2026-12-06T00:00:00Z | 2026-12-06T00:00:00Z | synthetic |")
    s = s.replace(tbody, re.sub(r"(\|---.*\|\n)", lambda m: m.group(1) + trow + "\n", tbody, count=1), 1)
    return s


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

    print("2-7. The register on this tree is well formed")
    errs = validate(text)
    check("validate(register.md) reports no error", errs == [], errs)
    check("the permalink, comment id and instant are exactly as posted",
          PERMALINK in text and AS_WRITTEN in text and INSTANT_UTC in text)

    print("8. Negatives (each mutation reports its expected error)")
    base = synthetic(text)
    check("the synthetic register with one attempt and one transition is valid",
          validate(base) == [], validate(base))
    check("the synthetic register has an attempt row (the row checks are not vacuous)",
          any(r[0] == "A1" for r in table(section(base, SECTIONS[3]))))

    def neg(desc, mutated, expected):
        got = validate(mutated)
        check(f"{desc} -> {expected}", expected in got, got)

    def sub(s, old, new):
        assert old in s, old
        return s.replace(old, new, 1)

    neg("permalink altered", sub(base, PERMALINK, PERMALINK[:-1] + "1"), "permalink")
    neg("comment id altered", sub(base, f"comment id {COMMENT_ID}", "comment id 7436767461"), "comment-id")
    neg("author id altered", sub(base, f"author id {AUTHOR_ID}", "author id 40625466"), "author-id")
    neg("creation time altered", sub(base, f"created {CREATED_AT}", "created 2026-12-05T10:52:41Z"),
        "created-at")
    neg("instant as written altered", sub(base, f'as written: "{AS_WRITTEN}"', 'as written: "Dec 5, 7:00 PM"'),
        "as-written")
    neg("UTC instant altered", sub(base, f"Effective instant (UTC): {INSTANT_UTC}",
                                   "Effective instant (UTC): 2026-12-05T10:52:40Z"), "instant-utc")
    neg("a section missing", sub(base, SECTIONS[5] + "\n", "## 6. Hold list\n"), "section:Holds")
    neg("entry with a malformed id", sub(base, "\n| E90 |", "\n| X90 |"), "entry-row")
    neg("entry with an unknown kind", sub(base, "| `opening` | Synthetic", "| `vote` | Synthetic"), "entry-row")
    ent = section(base, SECTIONS[2])
    neg("no entries at all", base.replace(ent, "\n| Entry | Written (UTC) | Kind | Summary |\n|---|---|---|---|\n\n", 1),
        "entries-empty")
    neg("instant line altered", sub(base, INSTANT_LINE, INSTANT_LINE.replace("(+08:00)", "(UTC)")), "instant-line")
    neg("duplicate entry id", sub(base, "\n| E91 |", "\n| E90 |"), "entry-duplicate")
    arow = "| A1 | E90 | issue #999 (id 1) | `someone` (123) | 2026-12-06T00:00:00Z | 1 | 1 "
    neg("attempt id malformed", sub(base, arow, arow.replace("| A1 |", "| B1 |")), "attempt-row")
    neg("attempt cites a missing entry", sub(base, arow, arow.replace("| E90 |", "| E99 |")), "attempt-row")
    neg("attempt cites a non-opening entry", sub(base, arow, arow.replace("| E90 |", "| E1 |")), "attempt-row")
    neg("attempt account without numeric id", sub(base, "`someone` (123)", "`someone`"), "attempt-row")
    neg("attempt opening time not UTC", sub(base, arow, arow.replace("2026-12-06T00:00:00Z", "Dec 6")),
        "attempt-row")
    neg("attempt without the item's numeric id", sub(base, arow, arow.replace("| 1 | 1 ", "| x | 1 ")),
        "attempt-row")
    neg("attempt without a title as opened", sub(base, "| Proposal: x |", "|  |"), "attempt-row")
    neg("attempt with an unknown state", sub(base, "| foundations | `held (admission not enabled)` |",
                                             "| foundations | `pending` |"), "attempt-row")
    neg("attempt held without a reason", sub(base, "| foundations | `held (admission not enabled)` |",
                                             "| foundations | `held` |"), "attempt-row")
    neg("attempt with a missing column", sub(base, "| foundations | `held", "| `held"), "attempt-row")
    full = [l for l in base.splitlines() if l.startswith(arow)][0]
    two = sub(base, full + "\n", full + "\n" + full + "\n")
    neg("duplicate attempt id", two, "attempt-duplicate")
    neg("attempts empty without the scan statement",
        text.replace("None found by this scan", "Nothing here"), "attempts-empty-unstated")
    neg("attempts empty citing a non-scan entry",
        re.sub(r"None found by this scan \(entry E\d+\)", "None found by this scan (entry E99)", text),
        "attempts-empty-unstated")
    neg("a declaration of zero attempts", base + "\nZero attempts exist.\n", "zero-declared")
    trow = "| E91 | A1 | `opened` |"
    neg("transition for an unregistered attempt", sub(base, trow, "| E91 | A7 | `opened` |"), "transition-row")
    neg("transition with an unknown state", sub(base, trow, "| E91 | A1 | `open` |"), "transition-row")
    neg("transition citing a missing entry", sub(base, trow, "| E77 | A1 | `opened` |"), "transition-row")
    hrows = {r[0]: r for r in table(section(base, SECTIONS[5]))}
    for h in ("H1", "H2", "H3", "H4"):
        line = "| " + " | ".join(hrows[h]) + " |"
        check(f"{h} row found in the holds table", line in base, line)
        neg(f"{h} missing", sub(base, line + "\n", ""), f"hold-missing:{h}")
        neg(f"{h} resolved with no entry", sub(base, line, f"| {h} | {hrows[h][1]} | `resolved` | — | x |"),
            f"hold-resolved-without-entry:{h}")
        neg(f"{h} resolved citing a nonexistent entry",
            sub(base, line, f"| {h} | {hrows[h][1]} | `resolved` | E999 | x |"), f"hold-entry-unknown:{h}")
        neg(f"{h} with an unknown status", sub(base, line, f"| {h} | {hrows[h][1]} | `closed` | — | x |"),
            f"hold-status:{h}")
        neg(f"{h} open but citing an entry", sub(base, line, f"| {h} | {hrows[h][1]} | `open` | E1 | x |"),
            f"hold-open-with-entry:{h}")
        neg(f"{h} open with nothing said about what resolves it",
            sub(base, line, f"| {h} | {hrows[h][1]} | `open` | — |  |"), f"hold-open-unexplained:{h}")
    neg("a hold row H5", sub(base, "\n| H1 |", "\n| H5 | x | `open` | — | x |\n| H1 |"), "hold-row")
    h1 = "| " + " | ".join(hrows["H1"]) + " |"
    neg("a hold row with a missing column", sub(base, h1, "| H1 | `open` | — | x |"), "hold-row")
    for kind_entry in ("E1", "E3"):
        neg(f"H2 resolved citing the non-evidence entry {kind_entry}",
            sub(base, "| " + " | ".join(hrows["H2"]) + " |", f"| H2 | x | `resolved` | {kind_entry} | x |"),
            "hold-entry-circular:H2")
    neg("duplicate hold row", sub(base, "\n| H1 |", "\n| H1 | x | `open` | — | x |\n| H1 |"), "hold-duplicate")
    neg("count stated while a hold is open",
        sub(base, "Counted openings: not established", "Counted openings: 0"), "count-not-held")
    neg("slots stated while a hold is open", base.replace(SECTIONS[6] + "\n", SECTIONS[6] + "\nSlots used: 0\n", 1),
        "count-declared-while-held")
    # With every hold resolved by an existing entry, a count may be stated.
    allres = base
    for h in ("H1", "H2", "H3", "H4"):
        line = "| " + " | ".join(hrows[h]) + " |"
        allres = sub(allres, line, f"| {h} | {hrows[h][1]} | `resolved` | E2 | x |")
    check("with every hold resolved by an existing entry, the holds checks pass",
          not [e for e in validate(allres) if e.startswith("hold")], validate(allres))


main()
print("FAIL" if fails else "all register checks passed")
sys.exit(1 if fails else 0)
