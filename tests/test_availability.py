#!/usr/bin/env python3
"""The availability notice shown before workspace setup (review 117, section 7; review 119, A1 and A2):
docs/assets/site.js availability(), its place on the homepage (docs/index.html) and the README paragraph that
points to it.

The contract (the expectations below are written from it, case by case, not computed by the mirror):
  a. "Availability unknown", never zero, unless ALL of: the feed's generated_at is a real UTC calendar time
     (strict round trip: 2026-11-31, 2026-02-30, 2025-02-29, month 13, hour 24, second 60 are refused; leap days
     such as 2028-02-29 are accepted), at most 24 hours old and at most 5 minutes ahead of the clock; the
     open, claimed, pending and proposal counts (and the unknown count, when present) are whole numbers; the
     verification record is available and current and names a full 40-hex commit; no step's status is
     unknown; the admission setting (accepting.statements) is a boolean. These checks precede EVERY decisive
     notice: a positive count never bypasses them.
  b. With all checks passed, positive counts give the "something open" notice (accurate counts and plurals,
     never the "nothing open" wording); all-zero counts give the dated "nothing open" notice, which also
     requires admission to be off (with admission on and nothing open: unknown, as the notice's text would be
     false).
  c. No step count is a capacity: the function holds no number but 0, 1, the time units and the date slices;
     the result does not depend on how many steps exist or are proved; the static texts hold no count.
  d. The page shows the notice under "Join with an AI coding agent", before the machine check, with an
     "availability unknown" placeholder, and fills it from the same load (loadCore) on its own branch.

The script itself (site.js, under node, or macOS's jsc locally) is run on every case and checked against
these expectations; a JavaScript runtime is REQUIRED: without one the test fails, it does not skip. CI's
ubuntu runner has node preinstalled (tests/test_verification_record.py's browser checks need it too, and the
check.yml step prints `node --version` first). A Python mirror of availability() is checked against the same
expectations and must agree with the script exactly.
"""
import calendar
import datetime
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = (ROOT / "docs" / "assets" / "site.js").read_text()
INDEX = (ROOT / "docs" / "index.html").read_text()
README = (ROOT / "README.md").read_text()
fails = 0


def check(desc, okay, detail=""):
    global fails
    fails += not okay
    print(f"  {'ok  ' if okay else 'FAIL'}  {desc}" + ("" if okay else f": {str(detail)[:400]}"))


def js_concat(name):
    """The value of `var NAME = "..." + "...";` in site.js (string pieces joined), or None."""
    m = re.search(rf"var {name} = ((?:\s*\+?\s*\"(?:[^\"\\]|\\.)*\")+);", SITE)
    return "".join(json.loads(p) for p in re.findall(r'"(?:[^"\\]|\\.)*"', m.group(1))) if m else None


def js_int(name):
    m = re.search(rf"var {name} = (\d+);", SITE)
    return int(m.group(1)) if m else None


MAX_AGE_HOURS = js_int("AVAILABILITY_MAX_AGE_HOURS")
SKEW_MINUTES = js_int("AVAILABILITY_SKEW_MINUTES")
UNKNOWN_TAIL = (" This is not a count of zero. Check the open steps on the map, or the repository's issues, before "
                "setting up a workspace for contribution work.")
NONE = ("there are currently no open proof or refutation targets and no proposed statements awaiting review. "
        "Contributed statement admission is not enabled, so a new proposal will remain unadmitted. "
        "You may read the public material or report a specific problem through the existing route (Reports). "
        "Text-only checks require a separate assignment under an adopted policy. "
        "The practice exercises are optional and are not new credited contributions. "
        "An agent may stop here without inventing a task. "
        "Recheck this notice before setting up a workspace for contribution work.")


# ---- The Python mirror of site.js availability(d, nowMs). ----
def strict_utc_ms(gen):
    m = re.fullmatch(r"([0-9]{4})-([0-9]{2})-([0-9]{2})T([0-9]{2}):([0-9]{2}):([0-9]{2})Z", gen, re.ASCII) \
        if isinstance(gen, str) else None
    if not m:
        return None
    try:
        dt = datetime.datetime(*(int(x) for x in m.groups()), tzinfo=datetime.timezone.utc)
    except ValueError:
        return None
    if dt.strftime("%Y-%m-%dT%H:%M:%SZ") != gen:
        return None
    return calendar.timegm(dt.utctimetuple()) * 1000


def availability(d, now_ms):
    def unknown(why):
        return {"state": "unknown", "text": "Availability unknown: " + why + UNKNOWN_TAIL}

    def n(k):
        v = d["count"].get(k)
        return v if type(v) in (int, float) and v == v and abs(v) != float("inf") and v >= 0 and int(v) == v else None

    def many(k, one, more):
        return f"{js_num(k)} " + (one if k == 1 else more)

    if not d or not isinstance(d.get("count"), dict):
        return unknown("the status data could not be read.")
    gen = d.get("generatedAt") if isinstance(d.get("generatedAt"), str) else ""
    t = strict_utc_ms(gen)
    if t is None:
        return unknown("the status data carries no valid generation time, so it may not be current.")
    age = now_ms - t
    if age > MAX_AGE_HOURS * 3600000:
        return unknown("the status data was generated at " + gen[:16].replace("T", " ") + " UTC, more than "
                       + str(MAX_AGE_HOURS) + " hours ago.")
    if age < -SKEW_MINUTES * 60000:
        return unknown("the status data's generation time is in the future.")
    o, c, p, q = n("open"), n("claimed"), n("pending"), n("proposals")
    unk = 0 if "unknown" not in d["count"] else n("unknown")
    if o is None or c is None or p is None or q is None or unk is None:
        return unknown("the status data's counts are missing or malformed.")
    v = d.get("verification")
    if not isinstance(v, dict) or v.get("available") is not True or v.get("current") is not True:
        return unknown("the verification record is not current, so results may still change.")
    if not isinstance(v.get("commit"), str) or not re.fullmatch(r"[0-9a-f]{40}", v["commit"]):
        return unknown("the verification record does not name a full commit id, so it cannot be checked.")
    if unk:
        return unknown("verification status is unavailable for some steps.")
    acc = d.get("accepting")
    if not isinstance(acc, dict) or type(acc.get("statements")) is not bool:
        return unknown("the status data does not say whether contributed statements can be admitted.")
    as_of = "As of " + gen[:16].replace("T", " ") + " UTC (verification of main commit " + v["commit"][:7] + ")"
    parts = []
    if o:
        parts.append(many(o, "step is", "steps are") + " open for a proof or refutation")
    if c:
        parts.append(many(c, "step is", "steps are") + " being worked on (claimed)")
    if p:
        parts.append(many(p, "merged result is", "merged results are") + " pending verification")
    if q:
        parts.append(many(q, "proposed statement is", "proposed statements are") + " awaiting review, not admitted")
    if parts:
        if not o:
            parts.insert(0, "no step is open to claim")
        return {"state": "open", "text": as_of + ": " + "; ".join(parts) + "."
                + (" Open steps are the plain squares on the map." if o else "")
                + (" Contributed statement admission is enabled." if acc["statements"]
                   else " Contributed statement admission is not enabled.")}
    if acc["statements"] is not False:
        return unknown("contributed statement admission is enabled, and this notice does not yet describe that state.")
    return {"state": "none", "text": as_of + ": " + NONE}


def js_num(k):
    return str(int(k)) if float(k).is_integer() else str(k)


# ---- Cases. NOW is 2026-12-05 08:00:00 UTC; the base feed is as loadCore returns it. ----
NOW = calendar.timegm((2026, 12, 5, 8, 0, 0)) * 1000
COMMIT = "0e6854253e5d36394e501a8055f73972a7a08606"
DROP = object()


def feed(**over):
    d = {"generatedAt": "2026-12-05T07:08:11Z",
         "count": {"proved": 88, "refuted": 0, "pending": 0, "claimed": 0, "open": 0, "retired": 0, "disputed": 0,
                   "proposals": 0},
         "verification": {"available": True, "commit": COMMIT, "verifiedAt": "2026-12-05T07:06:17Z",
                          "mainCommit": COMMIT, "current": True},
         "accepting": {"proofs": True, "refutations": True, "statements": False, "statementReviewers": 0}}
    for k, v in over.items():
        if k in ("open", "claimed", "pending", "proposals", "unknown", "proved"):
            d["count"][k] = v
        elif v is DROP:
            d.pop(k, None)
        else:
            d[k] = v
    return d


def without_count(k):
    d = feed()
    del d["count"][k]
    return d


def at(gen):
    """A clock one hour after gen's intended instant (gen may be invalid: then its fields are rolled over as
    JavaScript's Date.UTC would, so the old Date.parse check would have treated it as fresh)."""
    y, mo, dd, h, mi, se = (int(x) for x in re.findall(r"[0-9]+", gen)[:6])
    base = datetime.datetime(y, 1, 1, tzinfo=datetime.timezone.utc)
    t = base + datetime.timedelta(days=sum(calendar.monthrange(y + (m - 1) // 12, (m - 1) % 12 + 1)[1]
                                           for m in range(1, mo)) + dd - 1, hours=h, minutes=mi, seconds=se)
    return calendar.timegm(t.utctimetuple()) * 1000 + 3600000


# The API fallback (site.js build()): no generation time, verification unavailable, zero proposals by default.
API_FALLBACK = {"generatedAt": "", "count": {"proved": 0, "refuted": 0, "pending": 0, "unknown": 88, "claimed": 0,
                                             "open": 0, "retired": 0, "disputed": 0, "proposals": 0},
                "verification": {"available": False}}

R_TIME = "the status data carries no valid generation time"
R_STALE = "hours ago."
R_FUTURE = "generation time is in the future"
R_COUNTS = "counts are missing or malformed"
R_VERIF = "the verification record is not current"
R_COMMIT = "does not name a full commit id"
R_UNK = "verification status is unavailable for some steps"
R_ADM = "does not say whether contributed statements can be admitted"
R_ADM_ON = "contributed statement admission is enabled, and this notice does not yet describe that state"

CASES = []  # (desc, feed, now, expected state, needles that must be in the text)


def case(desc, d, now, want, *needles):
    CASES.append((desc, d, now, want, list(needles)))


# 1. Nothing open: only when every check passes and every count is zero.
case("the current feed: nothing open", feed(), NOW, "none")
for k in (0, 1, 88, 500):
    case(f"nothing open, with {k} proved steps", feed(proved=k), NOW, "none")
case("nothing open, generated exactly the freshness limit ago", feed(generatedAt="2026-12-04T08:00:00Z"), NOW, "none")
case("nothing open, generated within the clock-skew allowance ahead", feed(generatedAt="2026-12-05T08:05:00Z"), NOW, "none")
# Leap days are real days (A2).
for gen in ("2028-02-29T07:08:11Z", "2024-02-29T07:08:11Z", "2000-02-29T07:08:11Z"):
    case(f"nothing open, generated on the leap day {gen[:10]}", feed(generatedAt=gen), at(gen), "none",
         f"As of {gen[:10]} 07:08 UTC")
case("nothing open, generated on the last day of a 31-day month", feed(generatedAt="2026-12-31T23:59:59Z"),
     at("2026-12-31T23:59:59Z"), "none")

# 2. Something open: every check passes and some count is positive.
case("three open steps", feed(open=3), NOW, "open", "3 steps are open for a proof or refutation",
     "Open steps are the plain squares on the map.", "Contributed statement admission is not enabled.",
     "(verification of main commit 0e68542)")
case("one open step", feed(open=1), NOW, "open", "1 step is open for a proof or refutation")
case("only claimed steps", feed(claimed=2), NOW, "open", "no step is open to claim; 2 steps are being worked on (claimed)")
case("only a pending result", feed(pending=1), NOW, "open", "no step is open to claim; 1 merged result is pending verification")
case("only proposals", feed(proposals=2), NOW, "open",
     "no step is open to claim; 2 proposed statements are awaiting review, not admitted")
case("one proposal", feed(proposals=1), NOW, "open", "1 proposed statement is awaiting review, not admitted")
case("everything at once", feed(open=5, claimed=1, pending=2, proposals=3), NOW, "open",
     "5 steps are open for a proof or refutation; 1 step is being worked on (claimed); 2 merged results are pending "
     "verification; 3 proposed statements are awaiting review, not admitted.")
case("open steps with admission enabled (a stated setting)",
     feed(open=2, accepting={"proofs": True, "refutations": True, "statements": True}), NOW, "open",
     "2 steps are open for a proof or refutation", "Contributed statement admission is enabled.")

# 3. Unknown: unreadable, stale or malformed data.
case("no feed at all (the load failed)", None, NOW, "unknown", "the status data could not be read.")
case("an empty object", {}, NOW, "unknown", "the status data could not be read.")
case("no counts", feed(count=DROP), NOW, "unknown")
case("counts not an object", feed(count=[0, 0]), NOW, "unknown")
case("the API fallback (no generation time, verification unavailable)", API_FALLBACK, NOW, "unknown", R_TIME)
case("no generation time", feed(generatedAt=DROP), NOW, "unknown", R_TIME)
case("an empty generation time", feed(generatedAt=""), NOW, "unknown", R_TIME)
case("a malformed generation time", feed(generatedAt="yesterday"), NOW, "unknown", R_TIME)
case("a generation time without a zone", feed(generatedAt="2026-12-05T07:08:11"), NOW, "unknown", R_TIME)
case("a generation time with fractional seconds", feed(generatedAt="2026-12-05T07:08:11.000Z"), NOW, "unknown", R_TIME)
case("stale: one second past the freshness limit", feed(generatedAt="2026-12-04T07:59:59Z"), NOW, "unknown", R_STALE)
case("stale: a week old", feed(generatedAt="2026-11-28T07:08:11Z"), NOW, "unknown", R_STALE)
case("stale with open steps too (a stale count is never shown)", feed(open=3, generatedAt="2026-11-28T07:08:11Z"), NOW,
     "unknown", R_STALE)
case("ahead of the clock beyond the allowance", feed(generatedAt="2026-12-05T09:00:00Z"), NOW, "unknown", R_FUTURE)
for k in ("open", "proposals", "claimed", "pending"):
    case(f"{k} count missing", without_count(k), NOW, "unknown", R_COUNTS)
case("open count a string", feed(open="0"), NOW, "unknown", R_COUNTS)
case("open count negative", feed(open=-1), NOW, "unknown", R_COUNTS)
case("open count fractional", feed(open=1.5), NOW, "unknown", R_COUNTS)
case("open count null", feed(open=None), NOW, "unknown", R_COUNTS)
case("unknown count malformed", feed(unknown="2"), NOW, "unknown", R_COUNTS)
case("verification unavailable", feed(verification={"available": False}), NOW, "unknown", R_VERIF)
case("no verification record", feed(verification=DROP), NOW, "unknown", R_VERIF)
case("verification behind main", feed(verification={"available": True, "commit": COMMIT, "current": False}), NOW,
     "unknown", R_VERIF)
case("verification available as a string, not true",
     feed(verification={"available": "yes", "commit": COMMIT, "current": True}), NOW, "unknown", R_VERIF)
case("verification without a commit", feed(verification={"available": True, "current": True}), NOW, "unknown", R_COMMIT)
case("some step statuses unknown", feed(unknown=2), NOW, "unknown", R_UNK)
case("no admission setting", feed(accepting=DROP), NOW, "unknown", R_ADM)
case("admission setting null", feed(accepting=None), NOW, "unknown", R_ADM)
case("admission setting without a statements field", feed(accepting={"proofs": True}), NOW, "unknown", R_ADM)
case("admission statements a string", feed(accepting={"statements": "false"}), NOW, "unknown", R_ADM)
case("nothing open with admission enabled (the notice's admission sentence would be false)",
     feed(accepting={"proofs": True, "refutations": True, "statements": True}), NOW, "unknown", R_ADM_ON)

# 3a. Strict calendar dates (A2): each with a clock one hour after the date JavaScript would roll it over to,
# so only the calendar check can refuse it (the old Date.parse check said "nothing open" for 2026-11-31).
for gen in ("2026-11-31T07:08:11Z", "2026-02-30T07:08:11Z", "2026-02-29T07:08:11Z", "2025-02-29T07:08:11Z",
            "1900-02-29T07:08:11Z", "2026-04-31T07:08:11Z", "2026-06-31T07:08:11Z", "2026-09-31T07:08:11Z",
            "2026-12-32T07:08:11Z", "2026-12-00T07:08:11Z", "2026-12-05T24:00:00Z", "2026-12-05T23:60:00Z",
            "2026-12-05T23:59:60Z"):
    case(f"an impossible calendar time {gen}", feed(generatedAt=gen), at(gen), "unknown", R_TIME)
case("an impossible month 2026-13-01", feed(generatedAt="2026-13-01T07:08:11Z"), at("2027-01-01T07:08:11Z"), "unknown",
     R_TIME)
case("an impossible month 2026-00-10", feed(generatedAt="2026-00-10T07:08:11Z"), at("2025-12-10T07:08:11Z"), "unknown",
     R_TIME)
case("the review's probe: 2026-11-31 seen on 2026-12-01 08:00", feed(generatedAt="2026-11-31T07:08:11Z"),
     calendar.timegm((2026, 12, 1, 8, 0, 0)) * 1000, "unknown", R_TIME)

# 3b. The full commit binding (A2, related hardening): short or empty commit ids are not evidence.
for desc, c in (("an empty commit id", ""), ("a 7-character commit id", COMMIT[:7]),
                ("a 39-character commit id", COMMIT[:39]), ("a 41-character commit id", COMMIT + "0"),
                ("an upper-case commit id", COMMIT.upper()), ("a commit id with a non-hex character", COMMIT[:39] + "g"),
                ("a numeric commit id", 12345)):
    v = {"available": True, "commit": c, "current": True}
    case(f"nothing open, verification bound to {desc}", feed(verification=v), NOW, "unknown", R_COMMIT)
    case(f"three open steps, verification bound to {desc}", feed(open=3, verification=v), NOW, "unknown", R_COMMIT)

# 3c. Mixed counts (A1): each positive count, alone, with each uncertainty condition, alone. Unknown every time,
# with that condition's reason: a positive count never bypasses an uncertainty check.
UNCERTAIN = [
    ("verification not current", {"verification": {"available": True, "commit": COMMIT, "current": False}}, R_VERIF),
    ("verification unavailable", {"verification": {"available": False}}, R_VERIF),
    ("unknown step statuses", {"unknown": 2}, R_UNK),
    ("the admission setting missing", {"accepting": DROP}, R_ADM),
    ("the admission setting null", {"accepting": None}, R_ADM),
]
for k in ("open", "claimed", "pending", "proposals"):
    for amount in (1, 3):
        for cdesc, over, reason in UNCERTAIN:
            case(f"mixed: {amount} {k} with {cdesc}", feed(**{k: amount}, **over), NOW, "unknown", reason)
# The review's three probes, by name.
case("the review's probe: open 0, proposals 1, unknown 2", feed(proposals=1, unknown=2), NOW, "unknown", R_UNK)
case("the review's probe: open 0, pending 1, verification not current",
     feed(pending=1, verification={"available": True, "commit": COMMIT, "current": False}), NOW, "unknown", R_VERIF)
case("the review's probe: open 1, admission setting missing", feed(open=1, accepting=DROP), NOW, "unknown", R_ADM)

check("0. the freshness limit and clock-skew allowance are declared once, as named constants",
      MAX_AGE_HOURS == 24 and SKEW_MINUTES == 5 and SITE.count("var AVAILABILITY_MAX_AGE_HOURS") == 1,
      (MAX_AGE_HOURS, SKEW_MINUTES))
check("0. the mirror's words are the script's words (the nothing-open text and the unknown tail)",
      js_concat("AVAILABILITY_NONE") == NONE and js_concat("AVAILABILITY_UNKNOWN_TAIL") == UNKNOWN_TAIL,
      (js_concat("AVAILABILITY_NONE"), js_concat("AVAILABILITY_UNKNOWN_TAIL")))
check("0. the case descriptions are distinct", len({c[0] for c in CASES}) == len(CASES))
body_m = re.search(r"\n  function availability\(d, nowMs\) \{\n(.*?)\n  \}\n", SITE, re.S)
BODY = body_m.group(1) if body_m else ""
# Source order (A1): every uncertainty check comes before the first count is turned into a notice.
first_notice = BODY.find("parts.push")
check("0. in the script, every uncertainty check precedes every decisive notice",
      first_notice > 0 and all(0 <= BODY.find(r) < first_notice for r in
                               ("strictUtcMs(gen)", R_VERIF, R_COMMIT, R_UNK, R_ADM))
      and BODY.count('state: "open"') == 1 and BODY.count('state: "none"') == 1
      and BODY.find('state: "open"') > first_notice, first_notice)
check("0. the generation time is read with the strict calendar check, never Date.parse",
      "Date.parse" not in BODY and "function strictUtcMs(s)" in SITE and "again === s ? t : NaN" in SITE)

# Run every case through the mirror, and through the script itself.
results = {}
for desc, d, now, *_ in CASES:
    results[desc] = availability(json.loads(json.dumps(d)) if d is not None else None, now)


def runtime():
    for c in ("node", "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"):
        p = shutil.which(c) if "/" not in c else (c if Path(c).exists() else None)
        if p:
            return p
    return None


rt = runtime()
script = None
if rt is None:
    check("6. a JavaScript runtime (node, or macOS's jsc) is present to run the script itself: required, not optional",
          False, "no node and no jsc: the script cannot be run, and the mirror alone is not the contract")
else:
    harness = ("var window = {};\n" + SITE + "\nvar CASES = " + json.dumps([{"d": d, "now": now} for _, d, now, *_ in CASES])
               + ";\nvar out = CASES.map(function (c) { return window.QPCP.availability(c.d, c.now); });\n"
               "var s = JSON.stringify(out);\n"
               "if (typeof console !== 'undefined' && console.log) console.log(s); else print(s);\n")
    with tempfile.TemporaryDirectory() as tmp:
        f = Path(tmp) / "harness.js"
        f.write_text(harness)
        r = subprocess.run([rt, str(f)], capture_output=True, text=True, timeout=60, cwd=tmp)
    try:
        got = json.loads(r.stdout.strip().splitlines()[-1])
        script = {c[0]: g for c, g in zip(CASES, got)} if len(got) == len(CASES) else None
    except (ValueError, IndexError):
        script = None
    check(f"6. the script itself ran under {Path(rt).name} on all {len(CASES)} cases", script is not None,
          r.stderr[-400:] or r.stdout[-400:])

# 1-3: the expectations, applied to the script (when it ran) and to the mirror.
for who, res in (("script", script), ("mirror", results)):
    if res is None:
        continue
    for desc, d, now, want, needles in CASES:
        r = res[desc]
        text = r["text"]
        if want == "none":
            check(f"1. [{who}] nothing open ({desc}): the dated nothing-open notice",
                  r["state"] == "none" and text.startswith("As of ") and text.endswith(NONE)
                  and f"(verification of main commit {COMMIT[:7]})" in text and all(nd in text for nd in needles), r)
        elif want == "open":
            check(f"2. [{who}] some open ({desc}): shown as open, with accurate counts, never the nothing-open wording",
                  r["state"] == "open" and text.startswith("As of ") and all(nd in text for nd in needles)
                  and "no open proof or refutation targets" not in text and "may stop" not in text, r)
        else:
            check(f"3. [{who}] unknown ({desc}): availability unknown, never zero, never a count",
                  r["state"] == "unknown" and text.startswith("Availability unknown: ") and text.endswith(UNKNOWN_TAIL)
                  and all(nd in text for nd in needles)
                  and "no open proof" not in text and "no step is open" not in text and "may stop" not in text
                  and not re.search(r"\b0\b", text) and "As of" not in text and " open for a " not in text, r)
if script is not None:
    diff = [(c[0], script[c[0]], results[c[0]]) for c in CASES if script[c[0]] != results[c[0]]]
    check(f"6. the Python mirror agrees with the script exactly on all {len(CASES)} cases", not diff, diff[:3])

zero = results["the current feed: nothing open"]["text"]
check("1. the zero notice is dated with the feed's generation time and says each part of the review's meaning",
      zero.startswith("As of 2026-12-05 07:08 UTC (verification of main commit 0e68542): there are currently no open proof "
                      "or refutation targets and no proposed statements awaiting review.")
      and "Contributed statement admission is not enabled" in zero and "An agent may stop here without inventing a task." in zero
      and "Recheck this notice before setting up a workspace" in zero, zero)

# 4: no capacity.
cap = [results[f"nothing open, with {k} proved steps"]["text"] for k in (0, 1, 88, 500)]
check("4. the result does not depend on how many steps exist or are proved (0, 1, 88, 500 proved: the same text)",
      len(set(cap)) == 1 and "88" not in cap[0])
code = re.sub(r'"(?:[^"\\]|\\.)*"', '""', BODY)
code = re.sub(r"/\^.*?\$/", "/re/", code)
numbers = sorted({int(x) for x in re.findall(r"(?<![\w.])\d+(?![\w.])", code)})
check("4. availability() holds no number but 0, 1, the date slices (7, 16) and the time units (60000, 3600000)",
      body_m is not None and set(numbers) <= {0, 1, 7, 16, 60000, 3600000}, numbers)
check("4. no count is compared with a number: the only comparisons with numbers are the validity test 'v >= 0' and the plural test 'k === 1'",
      not re.search(r"\b(open|claimed|pending|proposals|unk)\s*(?:[<>]=?|[!=]==?)\s*\d", code)
      and sorted(re.findall(r"\w+\s*[<>!=]=?=?\s*\d+", code)) == ["k === 1", "v >= 0"],
      re.findall(r"[<>!=]=?=?\s*\d+", code))
placeholder = re.search(r'<span id="availability-text">(.*?)</span>', INDEX)
check("4. the page's placeholder holds no count and says availability is unknown, not zero",
      placeholder is not None and not re.search(r"\d", placeholder.group(1))
      and placeholder.group(1).startswith("Availability unknown") and "not a count of zero" in placeholder.group(1),
      placeholder and placeholder.group(1))
para = re.search(r"\*\*Availability: check it before setting up a workspace\.\*\*(.*?)\n\n", README, re.S)
para_text = para.group(1) if para else ""
check("4. the README paragraph exists, holds no count (its only numbers are the freshness limit, the skew allowance "
      "and the commit id's length) and links the status data",
      para is not None and re.findall(r"\d+", re.sub(r"\(https?://[^)]*\)", "", para_text))
      == [str(MAX_AGE_HOURS), str(SKEW_MINUTES), "40"]
      and "(https://raw.githubusercontent.com/qpcpconjecture/qpcp-proofs/site-data/status.json)" in para_text, para_text)
flat = " ".join(para_text.split())
check("4. the README states the notice's whole decision rule: fresh (age and skew), verified-current with a full "
      "commit, no unknown statuses, the admission setting present; otherwise unknown, never zero",
      "This file cannot show a current count." in flat and "dated availability notice" in flat
      and "the same rule as the notice" in flat and "`generated_at`" in flat and "hours old" in flat
      and "minutes ahead" in flat and "`verification.available`" in flat and "`verification.current`" in flat
      and "`verification.commit`" in flat and "`verified`" in flat and "`accepting.statements`" in flat
      and "`count.open`" in flat and "`count.claimed`" in flat and "`count.pending`" in flat
      and "`count.proposals`" in flat and "Otherwise availability is unknown." in flat and "never means zero" in flat, flat)
check("4. the README says 'no open proof or refutation target or proposal review is listed', not 'no task to take'",
      "no open proof or refutation target or proposal review is listed" in flat and "no task to take" not in flat
      and "an agent may stop without inventing one" in flat, flat)
check("4. the README paragraph comes before the setup instructions (before 'The precise question' and the JOIN.md pin)",
      para is not None and README.index(para.group(0)) < README.index("## The precise question")
      < README.index("/JOIN.md"))

# 5: the page.
join = INDEX.index("<h2>Join with an AI coding agent</h2>")
notice = INDEX.find('<p class="note" id="availability"')
check("5. the notice sits directly under 'Join with an AI coding agent', before the machine check and the agent instruction",
      join < notice < INDEX.index('id="check-cmd"') < INDEX.index('id="join-cmd"')
      and INDEX[join:notice].count("<p") == 0, (join, notice))
page_script = INDEX[INDEX.index("<script>\n(function"):]
check("5. the page loads the feed once and fills the notice from it on its own branch, with unknown on failure",
      page_script.count("Q.loadCore()") == 1 and "var core = Q.loadCore();" in page_script
      and 'core.then(function (d) {\n    document.getElementById("availability-text").textContent = Q.availability(d, Date.now()).text;\n  }, function () {\n    document.getElementById("availability-text").textContent = Q.availability(null, Date.now()).text;\n  });' in page_script)
check("5. site.js exports availability", "availability: availability" in SITE)

print(f"{'FAILED' if fails else 'passed'}: {fails} failure(s)")
sys.exit(1 if fails else 0)
