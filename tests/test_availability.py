#!/usr/bin/env python3
"""The availability notice shown before workspace setup (review 117, section 7): docs/assets/site.js
availability(), its place on the homepage (docs/index.html) and the README paragraph that points to it.

  1. Zero open: fresh status data with no open, claimed or pending step and no proposal, a current
     verification record and contributed admission off gives the dated "nothing open" notice: no open
     proof or refutation targets, no proposed statements awaiting review, admission not enabled, an agent
     may stop without inventing a task.
  2. Some open: open, claimed or pending steps or proposals are shown as such (accurate counts and
     plurals), never with the "nothing open" wording.
  3. Unreadable status: missing, malformed or stale data (no feed, the API fallback without a generation
     time, a time older than the freshness limit or ahead of the clock, a missing or non-integer count, a
     verification record that is unavailable or not current, unknown step statuses, an unknown admission
     setting) gives "availability unknown", never zero.
  4. No step count is a capacity: the function holds no number but 0, 1, the time units and the date
     slices; the result does not depend on how many steps exist or are proved; the static texts (the
     page's placeholder and the README paragraph) hold no count.
  5. The page shows the notice under "Join with an AI coding agent", before the machine check, with an
     "availability unknown" placeholder, and fills it from the same load (loadCore) on its own branch.

There is no JavaScript runtime in CI's test set: availability() is mirrored here in Python, and the
mirror's words are checked against the script's. When a JavaScript runtime is present (node, or macOS's
jsc), the script itself is also run on every case and must agree with the mirror exactly.
"""
import calendar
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


# ---- The Python mirror of site.js availability(d, nowMs), line by line. ----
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
    try:
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", gen):
            raise ValueError
        t = calendar.timegm(time.strptime(gen, "%Y-%m-%dT%H:%M:%SZ")) * 1000
    except ValueError:
        return unknown("the status data carries no generation time, so it may not be current.")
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
    as_of = "As of " + gen[:16].replace("T", " ") + " UTC"
    parts = []
    if o:
        parts.append(many(o, "step is", "steps are") + " open for a proof or refutation")
    if c:
        parts.append(many(c, "step is", "steps are") + " being worked on (claimed)")
    if p:
        parts.append(many(p, "merged result is", "merged results are") + " pending verification")
    if q:
        parts.append(many(q, "proposed statement is", "proposed statements are") + " awaiting review, not admitted")
    acc = d.get("accepting")
    if parts:
        if not o:
            parts.insert(0, "no step is open to claim")
        return {"state": "open", "text": as_of + ": " + "; ".join(parts) + "."
                + (" Open steps are the plain squares on the map." if o else "")
                + (" Contributed statement admission is not enabled." if isinstance(acc, dict) and acc.get("statements") is False else "")}
    v = d.get("verification")
    if not v or not v.get("available") or v.get("current") is not True or not isinstance(v.get("commit"), str):
        return unknown("the verification record is not current, so results may still change.")
    if unk:
        return unknown("verification status is unavailable for some steps.")
    if not isinstance(acc, dict) or acc.get("statements") is not False:
        return unknown("the status data does not say whether contributed statements can be admitted.")
    return {"state": "none", "text": as_of + " (verification of main commit " + v["commit"][:7] + "): " + NONE}


def js_num(k):
    return str(int(k)) if float(k).is_integer() else str(k)


# ---- Cases. NOW is 2026-12-05 08:00:00 UTC; the base feed is as loadCore returns it. ----
NOW = calendar.timegm((2026, 12, 5, 8, 0, 0)) * 1000
COMMIT = "0e6854253e5d36394e501a8055f73972a7a08606"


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


DROP = object()


def without_count(k):
    d = feed()
    del d["count"][k]
    return d


# The API fallback (site.js build()): no generation time, verification unavailable, zero proposals by default.
API_FALLBACK = {"generatedAt": "", "count": {"proved": 0, "refuted": 0, "pending": 0, "unknown": 88, "claimed": 0,
                                             "open": 0, "retired": 0, "disputed": 0, "proposals": 0},
                "verification": {"available": False}}

ZERO = [("the current feed: nothing open", feed(), NOW)]
CAPACITY = [(f"nothing open, with {k} proved steps", feed(proved=k), NOW) for k in (0, 1, 88, 500)]
BOUNDARY = [("nothing open, generated exactly the freshness limit ago",
             feed(generatedAt=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(NOW / 1000 - (MAX_AGE_HOURS or 0) * 3600))), NOW),
            ("nothing open, generated within the clock-skew allowance ahead",
             feed(generatedAt=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(NOW / 1000 + (SKEW_MINUTES or 0) * 60))), NOW)]
SOME = [
    ("three open steps", feed(open=3), NOW, ["3 steps are open for a proof or refutation",
                                             "Open steps are the plain squares on the map.",
                                             "Contributed statement admission is not enabled."]),
    ("one open step", feed(open=1), NOW, ["1 step is open for a proof or refutation"]),
    ("only claimed steps", feed(claimed=2), NOW, ["no step is open to claim; 2 steps are being worked on (claimed)"]),
    ("only a pending result", feed(pending=1), NOW, ["no step is open to claim; 1 merged result is pending verification"]),
    ("only proposals", feed(proposals=2), NOW, ["no step is open to claim; 2 proposed statements are awaiting review, not admitted"]),
    ("one proposal", feed(proposals=1), NOW, ["1 proposed statement is awaiting review, not admitted"]),
    ("open steps while the verification record is behind main", feed(open=4, verification={"available": True, "commit": COMMIT, "current": False}),
     NOW, ["4 steps are open for a proof or refutation"]),
    ("everything at once", feed(open=5, claimed=1, pending=2, proposals=3), NOW,
     ["5 steps are open for a proof or refutation; 1 step is being worked on (claimed); 2 merged results are pending "
      "verification; 3 proposed statements are awaiting review, not admitted."]),
]
UNKNOWN = [
    ("no feed at all (the load failed)", None, NOW),
    ("an empty object", {}, NOW),
    ("no counts", feed(count=DROP), NOW),
    ("counts not an object", feed(count=[0, 0]), NOW),
    ("the API fallback (no generation time, verification unavailable)", API_FALLBACK, NOW),
    ("no generation time", feed(generatedAt=DROP), NOW),
    ("an empty generation time", feed(generatedAt=""), NOW),
    ("a malformed generation time", feed(generatedAt="yesterday"), NOW),
    ("a generation time without a zone", feed(generatedAt="2026-12-05T07:08:11"), NOW),
    ("an impossible generation time", feed(generatedAt="2026-13-05T07:08:11Z"), NOW),
    ("stale: one second past the freshness limit",
     feed(generatedAt=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(NOW / 1000 - (MAX_AGE_HOURS or 0) * 3600 - 1))), NOW),
    ("stale: a week old", feed(generatedAt="2026-11-28T07:08:11Z"), NOW),
    ("stale with open steps too (a stale count is never shown)", feed(open=3, generatedAt="2026-11-28T07:08:11Z"), NOW),
    ("ahead of the clock beyond the allowance", feed(generatedAt="2026-12-05T09:00:00Z"), NOW),
    ("open count missing", without_count("open"), NOW),
    ("proposal count missing", without_count("proposals"), NOW),
    ("claimed count missing", without_count("claimed"), NOW),
    ("pending count missing", without_count("pending"), NOW),
    ("open count a string", feed(open="0"), NOW),
    ("open count negative", feed(open=-1), NOW),
    ("open count fractional", feed(open=1.5), NOW),
    ("open count null", feed(open=None), NOW),
    ("unknown count malformed", feed(unknown="2"), NOW),
    ("verification unavailable", feed(verification={"available": False}), NOW),
    ("no verification record", feed(verification=DROP), NOW),
    ("verification behind main", feed(verification={"available": True, "commit": COMMIT, "current": False}), NOW),
    ("verification without a commit", feed(verification={"available": True, "current": True}), NOW),
    ("some step statuses unknown", feed(unknown=2), NOW),
    ("no admission setting", feed(accepting=DROP), NOW),
    ("admission setting null", feed(accepting=None), NOW),
    ("admission enabled (the notice's admission sentence would be false)",
     feed(accepting={"proofs": True, "refutations": True, "statements": True}), NOW),
]


def run_cases():
    out = []
    for desc, d, now in ZERO + CAPACITY + BOUNDARY:
        out.append((desc, d, now, "none", None))
    for desc, d, now, needles in SOME:
        out.append((desc, d, now, "open", needles))
    for desc, d, now in UNKNOWN:
        out.append((desc, d, now, "unknown", None))
    return out


CASES = run_cases()
check("0. the freshness limit and clock-skew allowance are declared once, as named constants",
      MAX_AGE_HOURS == 24 and SKEW_MINUTES == 5 and SITE.count("var AVAILABILITY_MAX_AGE_HOURS") == 1,
      (MAX_AGE_HOURS, SKEW_MINUTES))
check("0. the mirror's words are the script's words (the nothing-open text and the unknown tail)",
      js_concat("AVAILABILITY_NONE") == NONE and js_concat("AVAILABILITY_UNKNOWN_TAIL") == UNKNOWN_TAIL,
      (js_concat("AVAILABILITY_NONE"), js_concat("AVAILABILITY_UNKNOWN_TAIL")))
body_m = re.search(r"\n  function availability\(d, nowMs\) \{\n(.*?)\n  \}\n", SITE, re.S)
BODY = body_m.group(1) if body_m else ""
for phrase in ("Availability unknown: ", "the status data could not be read.",
               "the status data carries no generation time, so it may not be current.",
               "the status data was generated at ", " UTC, more than ", " hours ago.",
               "the status data's generation time is in the future.",
               "the status data's counts are missing or malformed.", "As of ",
               " open for a proof or refutation", " being worked on (claimed)", " pending verification",
               " awaiting review, not admitted", "no step is open to claim", " Open steps are the plain squares on the map.",
               " Contributed statement admission is not enabled.",
               "the verification record is not current, so results may still change.",
               "verification status is unavailable for some steps.",
               "the status data does not say whether contributed statements can be admitted.",
               " (verification of main commit ", '"step is", "steps are"', '"merged result is", "merged results are"',
               '"proposed statement is", "proposed statements are"', 'parts.join("; ")'):
    check(f"0. the script's availability() has the mirror's wording: {phrase.strip()!r}", phrase in BODY, phrase)

# 1-3: the mirror on every case.
results = {}
for desc, d, now, want, needles in CASES:
    r = availability(json.loads(json.dumps(d)) if d is not None else None, now)
    results[desc] = r
    text = r["text"]
    if want == "none":
        check(f"1. zero open ({desc}): the dated nothing-open notice",
              r["state"] == "none" and text.startswith("As of ") and text.endswith(NONE)
              and f"(verification of main commit {COMMIT[:7]})" in text, r)
    elif want == "open":
        check(f"2. some open ({desc}): shown as open, with accurate counts, never the nothing-open wording",
              r["state"] == "open" and all(nd in text for nd in needles) and "no open proof or refutation targets" not in text
              and "may stop" not in text and not text.startswith("Availability unknown"), r)
    else:
        check(f"3. unreadable ({desc}): availability unknown, never zero",
              r["state"] == "unknown" and text.startswith("Availability unknown: ") and text.endswith(UNKNOWN_TAIL)
              and "no open proof" not in text and "no step is open" not in text and "may stop" not in text
              and not re.search(r"\b0\b", text) and "As of" not in text, r)
zero = results["the current feed: nothing open"]["text"]
check("1. the zero notice is dated with the feed's generation time and says each part of the review's meaning",
      zero.startswith("As of 2026-12-05 07:08 UTC (verification of main commit 0e68542): there are currently no open proof "
                      "or refutation targets and no proposed statements awaiting review.")
      and "Contributed statement admission is not enabled" in zero and "An agent may stop here without inventing a task." in zero
      and "Recheck this notice before setting up a workspace" in zero, zero)

# 4: no capacity.
check("4. the result does not depend on how many steps exist or are proved (0, 1, 88, 500 proved: the same text)",
      len({results[d]["text"] for d, *_ in CAPACITY}) == 1 and "88" not in results[CAPACITY[2][0]]["text"])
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
check("4. the README paragraph exists, holds no count (its only number is the freshness limit) and links the status data",
      para is not None and re.findall(r"\d+", re.sub(r"\(https?://[^)]*\)", "", para_text)) == [str(MAX_AGE_HOURS)]
      and "(https://raw.githubusercontent.com/nareshgoud274/qpcp-proofs/site-data/status.json)" in para_text, para_text)
flat = " ".join(para_text.split())
check("4. the README says: no current count here; check the dated notice; stop without inventing a task; unknown is never zero",
      "This file cannot show a current count." in flat and "dated availability notice" in flat
      and "an agent may stop without inventing one" in flat and "it never means zero" in flat
      and "count.open" in flat and "count.proposals" in flat and "generated_at" in flat, flat)
check("4. the README paragraph comes before the setup instructions (before 'The precise question' and the JOIN.md pin)",
      para is not None and README.index(para.group(0)) < README.index("## The precise question")
      < README.index("/JOIN.md"))

# 5: the page.
join = INDEX.index("<h2>Join with an AI coding agent</h2>")
notice = INDEX.find('<p class="note" id="availability"')
check("5. the notice sits directly under 'Join with an AI coding agent', before the machine check and the agent instruction",
      join < notice < INDEX.index('id="check-cmd"') < INDEX.index('id="join-cmd"')
      and INDEX[join:notice].count("<p") == 0, (join, notice))
script = INDEX[INDEX.index("<script>\n(function"):]
check("5. the page loads the feed once and fills the notice from it on its own branch, with unknown on failure",
      script.count("Q.loadCore()") == 1 and "var core = Q.loadCore();" in script
      and 'core.then(function (d) {\n    document.getElementById("availability-text").textContent = Q.availability(d, Date.now()).text;\n  }, function () {\n    document.getElementById("availability-text").textContent = Q.availability(null, Date.now()).text;\n  });' in script)
check("5. site.js exports availability", "availability: availability" in SITE)


# Optional: run the script itself, when a JavaScript runtime is present, and compare with the mirror.
def runtime():
    for c in ("node", "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"):
        p = shutil.which(c) if "/" not in c else (c if Path(c).exists() else None)
        if p:
            return p
    return None


rt = runtime()
if rt is None:
    print("  note  no JavaScript runtime here: the mirror was checked, the script itself was not run")
else:
    cases = [{"desc": desc, "d": d, "now": now} for desc, d, now, _, _ in CASES]
    harness = ("var window = {};\n" + SITE + "\nvar CASES = " + json.dumps(cases) + ";\n"
               "var out = CASES.map(function (c) { return window.QPCP.availability(c.d, c.now); });\n"
               "var s = JSON.stringify(out);\n"
               "if (typeof console !== 'undefined' && console.log) console.log(s); else print(s);\n")
    with tempfile.TemporaryDirectory() as tmp:
        f = Path(tmp) / "harness.js"
        f.write_text(harness)
        r = subprocess.run([rt, str(f)], capture_output=True, text=True, timeout=60, cwd=tmp)
    try:
        got = json.loads(r.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        got = None
    check(f"6. the script itself ({Path(rt).name}) agrees with the mirror on all {len(CASES)} cases",
          got is not None and len(got) == len(CASES)
          and all(g == results[c["desc"]] for g, c in zip(got, cases)),
          r.stderr or [(c["desc"], g, results[c["desc"]]) for g, c in zip(got or [], cases) if g != results[c["desc"]]][:3])

print(f"{'FAILED' if fails else 'passed'}: {fails} failure(s)")
sys.exit(1 if fails else 0)
