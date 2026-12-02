#!/usr/bin/env python3
"""The research-records page (docs/research.html) and its feed entries (scripts/build_status.py).

  1. On a fixture repository: committed records only; a report bound to the record's current blob
     counts, one bound to an older blob does not; bolded and unbolded fields read alike.
  2. REVIEW231's counterexamples, as regressions, with controls:
     a. unknown claim ids: claims C1, C2 with reports for C1 and C999 is "1 of 2 (partial)", and C999
        is shown as naming a claim the record does not have; it never fills coverage;
     b. zero claims: a record whose claims cannot be read has no coverage, whatever reports exist;
     c. contradictions: a.md "unsupported" and z.md "confirmed" on C1 is "C1 disputed
        (unsupported, confirmed)" with both reports kept, in either filename order; agreeing reports share one
        covered claim and keep both links;
     d. unambiguous fields: a repeated field, a field inside prose, or an outcome that is not one
        token is "unreadable" and counts toward nothing;
     e. ordinary partial and full controls; full coverage is never a whole-record verdict;
     f. republication: a record added in the maintainer's pull request has the maintainer as
        PUBLISHER; its author is what it declares, or "unavailable";
     g. checker versus author: a report's checker is its declared checker and the account whose
        commit added it; neither becomes the record's author.
  3. On main: research records are outside every count and credit total; every link is pinned to
     the feed's commit and each report's blob is carried; every row says "not reviewed by a
     specialist" (notes: "agent-written research note, not reviewed by a specialist").
  4. The page: in the navigation, built only from the feed, fields inserted as text (no innerHTML),
     no unpinned /blob/main/ links, and the Publisher / Author / checker distinction stated.
"""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
import hermetic_git  # noqa: E402

hermetic_git.isolate("qpcp-research-page-")
spec = importlib.util.spec_from_file_location("build_status", ROOT / "scripts" / "build_status.py")
bs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bs)
fails = 0


def check(desc, okay, detail=""):
    global fails
    fails += not okay
    print(f"  {'ok  ' if okay else 'FAIL'}  {desc}" + ("" if okay else f": {str(detail)[:600]}"))


def g(d, *a):
    return subprocess.run(["git", "-C", str(d), *a], capture_output=True, text=True, check=True).stdout.strip()


# 1. a fixture repository
d = Path(tempfile.mkdtemp())
g(d, "init", "-q")
for x in ("map", "notes", "checks"):
    (d / "research" / x).mkdir(parents=True)
MAP = "research/map/x.md"
(d / MAP).write_text("# Map entry x\n\n| Field | Value |\n|---|---|\n| Author | an outside author, by declaration |\n\n"
                     "## Claims\n\n**C1. One.**\n\n**C2. Two.**\n\n**C3. Three.**\n\n## Sources\n\nC9 is not a claim here.\n")
(d / "research" / "notes" / "N9.md").write_text("# N9: a note\n\n## Claims\n\n**N9-C1. Only.**\n")
g(d, "add", "-A")
g(d, "commit", "-qm", "v1")
old_blob = g(d, "rev-parse", f"HEAD:{MAP}")
(d / MAP).write_text((d / MAP).read_text().replace("One.", "One, revised."))
g(d, "add", "-A")
g(d, "commit", "-qm", "v2")
blob = g(d, "rev-parse", f"HEAD:{MAP}")


def report(name, claim, outcome, rec_blob=None, bold=False, extra="", record=MAP):
    b = "**" if bold else ""
    (d / "research" / "checks" / name).write_text(
        f"{b}record:{b} [{record}](https://example.invalid) @ `{rec_blob or blob}`\n\n{b}claim:{b} {claim}\n\n"
        f"{b}outcome for this claim:{b} {outcome}\n{extra}")


def commit_and_read(msg):
    g(d, "add", "-A")
    g(d, "commit", "-qm", msg)
    return {r["path"]: r for r in bs.read_research(d)}


report("x-C1.md", "C1", "**confirmed** — fine.", bold=True)
report("x-C2-old.md", "C2", "**confirmed**", rec_blob=old_blob)
commit_and_read("checks")
(d / "research" / "notes" / "N10.md").write_text("# not committed\n")
recs = {r["path"]: r for r in bs.read_research(d)}
check("1. the committed map entry and note are records; an uncommitted file is not",
      set(recs) == {MAP, "research/notes/N9.md"}, list(recs))
check("1. claims are read from the record: C1 to C3, and N9-C1",
      recs[MAP]["claims"] == ["C1", "C2", "C3"] and recs["research/notes/N9.md"]["claims"] == ["N9-C1"])
check("1. a report on the current blob counts; one on an older blob is not bound at all",
      [(c.get("claim"), c["status"]) for c in recs[MAP]["checks"]] == [("C1", "counted")], recs[MAP]["checks"])
check("2e. partial control: 'published, unchecked; ... (partial)', and the note with no report is unchecked",
      bs.research_label(recs[MAP]) == "published, unchecked; check reports: C1 confirmed; reports cover 1 of 3 claims (partial)"
      and bs.research_label(recs["research/notes/N9.md"]) == "published, unchecked",
      [bs.research_label(r) for r in recs.values()])

# 2a. an unknown claim id never fills coverage
report("x-C999.md", "C999", "confirmed")
r = commit_and_read("unknown claim")[MAP]
check("2a. a report naming C999 is listed as an unknown claim, and coverage stays 1 of 3 (partial)",
      bs.research_label(r) == "published, unchecked; check reports: C1 confirmed; reports cover 1 of 3 claims (partial); "
                              "1 report names a claim the record does not have (not counted)"
      and [c["status"] for c in r["checks"] if c.get("claim") == "C999"] == ["unknown claim"], bs.research_label(r))
(d / "research" / "checks" / "x-C999.md").unlink()

# 2a (the reviewer's exact fixture shape): claims C1, C2; reports C1 and C999
(d / "research" / "map" / "y.md").write_text("# entry y\n\nAuthor account: outside-author\n\n## Claims\n**C1. One.**\n**C2. Two.**\n")
g(d, "add", "-A")
g(d, "commit", "-qm", "y")
yblob = g(d, "rev-parse", "HEAD:research/map/y.md")
report("y-C1.md", "C1", "confirmed", rec_blob=yblob, record="research/map/y.md")
report("y-C999.md", "C999", "confirmed", rec_blob=yblob, record="research/map/y.md")
y = commit_and_read("y checks")["research/map/y.md"]
check("2a. REVIEW231's fixture: C1 and C999 on claims C1, C2 is 1 of 2 (partial), never 2 of 2",
      "reports cover 1 of 2 claims (partial)" in bs.research_label(y) and "2 of 2" not in bs.research_label(y),
      bs.research_label(y))

# 2b. zero claims
(d / "research" / "map" / "z.md").write_text("# entry z, with no claim headings\n\nProse only.\n")
g(d, "add", "-A")
g(d, "commit", "-qm", "z")
zblob = g(d, "rev-parse", "HEAD:research/map/z.md")
report("z-C1.md", "C1", "confirmed", rec_blob=zblob, record="research/map/z.md")
z = commit_and_read("z check")["research/map/z.md"]
check("2b. a record whose claims cannot be read gets no coverage from any report",
      z["claims"] == [] and bs.research_label(z).startswith("published, unchecked; its claims could not be read")
      and "cover" not in bs.research_label(z), bs.research_label(z))

# 2c. contradictions, in both filename orders; agreement keeps both links
for first, second in (("unsupported", "confirmed"), ("confirmed", "unsupported")):
    report("a.md", "C2", first)
    report("zz.md", "C2", second)
    r = commit_and_read(f"conflict {first}")[MAP]
    lab = bs.research_label(r)
    check(f"2c. a.md {first} and zz.md {second} on C2: disputed, both reports kept",
          f"C2 disputed ({first}, {second})" in lab
          and sorted(c["path"] for c in r["checks"] if c.get("claim") == "C2") == ["research/checks/a.md", "research/checks/zz.md"],
          lab)
report("a.md", "C2", "confirmed")
report("zz.md", "C2", "confirmed")
r = commit_and_read("agree")[MAP]
check("2c. two agreeing reports: one covered claim (2 of 3), both links kept",
      "C2 confirmed" in bs.research_label(r) and "reports cover 2 of 3 claims (partial)" in bs.research_label(r)
      and len([c for c in r["checks"] if c.get("claim") == "C2"]) == 2, bs.research_label(r))
report("a.md", "C2", "unknown")
r = commit_and_read("confirmed vs unknown")[MAP]
check("2c. confirmed against unknown is disputed too, not resolved toward the favourable outcome",
      "C2 disputed (unknown, confirmed)" in bs.research_label(r), bs.research_label(r))
(d / "research" / "checks" / "a.md").unlink()
(d / "research" / "checks" / "zz.md").unlink()

# 2d. unambiguous fields
cases = {
    "dup-claim.md": f"record: [{MAP}](https://example.invalid) @ `{blob}`\nclaim: C3\nclaim: C2\noutcome for this claim: confirmed\n",
    "dup-outcome.md": f"record: [{MAP}](https://example.invalid) @ `{blob}`\nclaim: C3\noutcome for this claim: refuted\n"
                      "outcome for this claim: confirmed\n",
    "prose.md": f"record: [{MAP}](https://example.invalid) @ `{blob}`\nclaim: C3\nThe outcome for this claim: confirmed, "
                "said nobody.\n",
    "word.md": f"record: [{MAP}](https://example.invalid) @ `{blob}`\nclaim: C3\noutcome for this claim: confirmedish\n",
}
for name, text in cases.items():
    (d / "research" / "checks" / name).write_text(text)
r = commit_and_read("ambiguous")[MAP]
st = {c["path"].split("/")[-1]: c["status"] for c in r["checks"]}
check("2d. a repeated field, a field inside prose and a non-token outcome are unreadable and count for nothing",
      all(st.get(n) == "unreadable" for n in cases) and "C3" not in bs.research_label(r).split(";")[1]
      and "4 reports unreadable (not counted)" in bs.research_label(r), (st, bs.research_label(r)))
for name in cases:
    (d / "research" / "checks" / name).unlink()

# 2h. one unambiguous outcome token (REVIEW231 round 2): alternatives or a second outcome are unreadable;
# ordinary explanations after a dash or in parentheses, and the real reports' shapes, still read
outs = {"alt-or.md": "confirmed or unknown", "two-words.md": "confirmed unsupported", "comma.md": "confirmed, unsupported",
        "dash-second.md": "confirmed — unsupported", "paren-alt.md": "confirmed (or unknown)"}
outs.update({"paren.md": "unknown (inaccessible)", "hyphen.md": "unsupported - contradicts equation 3",
             "em-under.md": "confirmed — _unsupported_", "paren-under.md": "confirmed (_or unknown_)",
             "under-colon.md": "confirmed — _unknown_: source missing", "half-bold.md": "**confirmed*", "case.md": "Confirmed"})
oks = {"plain.md": ("C1", "confirmed.", "confirmed"), "em.md": ("C1", "**confirmed**—the attributed statement matches", "confirmed"),
       "spaced.md": ("C1", "**confirmed** — attribution only", "confirmed"), "under.md": ("C1", "_unknown_", "unknown"),
       "bold-under.md": ("C1", "__unsupported__", "unsupported")}
for name, v in outs.items():
    report(name, "C3", v)
r = commit_and_read("ambiguous outcomes")[MAP]
st = {c["path"].split("/")[-1]: c for c in r["checks"]}
check("2h. outside the grammar, all unreadable and C3 uncovered: 'confirmed or unknown', 'confirmed unsupported', "
      "'confirmed, unsupported', second outcomes after a dash or in parentheses (plain and under _emphasis_, "
      "REVIEW231 r3 P2-2), a parenthesised reason, a hyphen, unbalanced emphasis and 'Confirmed'",
      all(st[n]["status"] == "unreadable" for n in outs) and "C3" not in bs.research_label(r).split(";")[1],
      {n: st[n]["status"] for n in outs})
for name in outs:
    (d / "research" / "checks" / name).unlink()
for name, (claim, v, _) in oks.items():
    report(name, claim, v)
r = commit_and_read("explained outcomes")[MAP]
st = {c["path"].split("/")[-1]: c for c in r["checks"]}
check("2h. controls: a bare token (with a final period), *, **, _ and __ emphasis, and the two real reports' legacy "
      "dash explanations each read as exactly one outcome",
      all(st[n]["status"] == "counted" and st[n]["outcome"] == want for n, (_, _, want) in oks.items()),
      {n: (st[n]["status"], st[n].get("outcome")) for n in oks})
for name in oks:
    (d / "research" / "checks" / name).unlink()
commit_and_read("cleanup 2h")

# 2i. a partially readable claim inventory is not an inventory
for name, body, why in (("p.md", "# p\n\n## Claims\n\n**C1. One.**\n\n**C2: Two.**\n", "not in the form"),
                        ("q.md", "# q\n\n## Claims\n\n**C1. One.**\n\n**C1. Again.**\n", "more than once"),
                        ("i1.md", "# i1\n\n## Claims\n**C1. One.**\n **C2. Two.**\n", "not in the form"),
                        ("i3.md", "# i3\n\n## Claims\n**C1. One.**\n   **C2. Two.**\n", "not in the form"),
                        ("idup.md", "# idup\n\n## Claims\n**C1. One.**\n  **C1. Again.**\n", "not in the form"),
                        ("nospace.md", "# ns\n\n## Claims\n**C1. One.**\n**C2.Two.**\n", "not in the form"),
                        ("nosection.md", "# none\n\n**C1. One.**\n", "no single")):
    (d / "research" / "map" / name).write_text(body)
    g(d, "add", "-A")
    g(d, "commit", "-qm", name)
    b = g(d, "rev-parse", f"HEAD:research/map/{name}")
    report(f"{name}-C1.md", "C1", "confirmed", rec_blob=b, record=f"research/map/{name}")
    rr = commit_and_read(f"{name} check")[f"research/map/{name}"]
    check(f"2i. {name}: an inventory with a claim heading {why} is unreadable; the lone C1 report never shows "
          "'reports cover all 1 claims'", rr["claims"] == [] and why in bs.research_label(rr)
          and "cover" not in bs.research_label(rr), bs.research_label(rr))

# 2j. the field grammar: a separate explanation field; an indented or mis-marked field name is unreadable
(d / "research" / "checks" / "expl.md").write_text(
    f"record: [{MAP}](https://example.invalid) @ `{blob}`\nclaim: C1\noutcome for this claim: confirmed\n"
    "explanation: the statement and hypotheses match the cited version.\nchecker: outside-checker\n")
(d / "research" / "checks" / "indent-field.md").write_text(
    f"record: [{MAP}](https://example.invalid) @ `{blob}`\nclaim: C3\n  outcome for this claim: confirmed\n")
(d / "research" / "checks" / "misbold.md").write_text(
    f"record: [{MAP}](https://example.invalid) @ `{blob}`\nclaim: C3\n**outcome for this claim**: confirmed\n")
r = commit_and_read("field grammar")[MAP]
st = {c["path"].split("/")[-1]: c for c in r["checks"]}
check("2j. an explanation field is read separately from the one-token outcome",
      st["expl.md"]["status"] == "counted" and st["expl.md"]["outcome"] == "confirmed"
      and st["expl.md"]["explanation"].startswith("the statement and hypotheses"), st["expl.md"])
check("2j. an indented field name and '**outcome for this claim**:' are outside the grammar: unreadable",
      st["indent-field.md"]["status"] == "unreadable" and st["misbold.md"]["status"] == "unreadable",
      (st["indent-field.md"], st["misbold.md"]))
for n in ("expl.md", "indent-field.md", "misbold.md"):
    (d / "research" / "checks" / n).unlink()

# 2k. a declared "refuted" is shown verbatim, marked outside the policy's vocabulary, and never counted
report("ref.md", "C3", "refuted")
r = commit_and_read("refuted")[MAP]
c3 = [c for c in r["checks"] if c.get("claim") == "C3"]
lab = bs.research_label(r)
check("2k. 'refuted' is kept verbatim with status 'outside vocabulary', counts toward no coverage, and the label says so",
      c3 and c3[0]["outcome"] == "refuted" and c3[0]["status"] == "outside vocabulary"
      and "C3 refuted (outside the policy's vocabulary)" in lab and "C3 refuted," not in lab.split(";")[1]
      and "reports cover 1 of 3" in lab, lab)
(d / "research" / "checks" / "ref.md").unlink()
commit_and_read("cleanup 2j 2k")

# 2e. full coverage is not a verdict
report("x-C2.md", "C2", "unsupported")
report("x-C3.md", "C3", "**unknown**", bold=True)
r = commit_and_read("full")[MAP]
check("2e. full control: every claim reported is 'published; ... reports cover all 3 claims', never 'checked'",
      bs.research_label(r) == "published; check reports: C1 confirmed, C2 unsupported, C3 unknown; reports cover all 3 claims"
      and "checked" not in bs.research_label(r), bs.research_label(r))

# 2f/2g. publisher, declared author and checker are kept apart (the maintainer republishes an outside record)
report("x-C1.md", "C1", "confirmed", extra="checker: outside-checker\nprovenance: an outside agent\n")
recs = commit_and_read("checker field")
tree = {"commit": "c" * 40, "research": list(recs.values()),
        "researchCredits": {MAP: {"who": "maintainer", "prUrl": "https://example.invalid/9"}},
        "researchCheckCredits": {"research/checks/x-C1.md": {"who": "maintainer", "prUrl": "https://example.invalid/9",
                                                            "commitAuthor": "outside-checker-account"}}}
row = bs.research_row(recs[MAP], tree, "o/r")
yrow = bs.research_row(recs["research/map/y.md"], dict(tree, researchCredits={}), "o/r")
zrow = bs.research_row(recs["research/map/z.md"], dict(tree, researchCredits={"research/map/z.md": {"who": "maintainer"}}), "o/r")
c1 = [c for c in row["checks"] if c.get("claim") == "C1"][0]
check("2f. republished by the maintainer: Publisher is the maintainer; Author is the record's declaration, labelled",
      row["publisher"] == "maintainer" and row["author"] == "declared, unverified: an outside author, by declaration", row)
check("2f. an 'Author account:' line is read as a declaration; no declaration is 'unavailable', never the publisher",
      yrow["author"] == "declared, unverified: outside-author" and zrow["author"] == "unavailable"
      and zrow["publisher"] == "maintainer", (yrow["author"], zrow["author"]))
check("2g. the report's checker is its declaration and the account whose commit added it; neither is the author",
      c1["checker"] == "outside-checker" and c1["addedBy"] == "outside-checker-account" and c1["publisher"] == "maintainer"
      and "outside-checker" not in row["author"], c1)
check("2g. links are pinned to the feed's commit, for the record and each report, and each report carries its blob",
      row["url"] == f"https://github.com/o/r/blob/{'c' * 40}/{MAP}"
      and all(c["url"].startswith(f"https://github.com/o/r/blob/{'c' * 40}/research/checks/") and len(c["blob"]) == 40
              for c in row["checks"]), row["checks"])

# 3. on main
tree = bs.read_tree(ROOT)
with_r = bs.assemble(dict(tree, commit="d" * 40), [], [], [], [], record=None, repo="o/r")
without = bs.assemble(dict(tree, research=[], commit="d" * 40), [], [], [], [], record=None, repo="o/r")
check("3. the feed lists main's research records, each with a label and a pinned link",
      len(with_r["research"]) == len(tree["research"]) >= 1
      and all(r["label"] and r["url"].startswith(f"https://github.com/o/r/blob/{'d' * 40}/") for r in with_r["research"]),
      with_r["research"][:1])
check("3. research records change no count, step or credit total",
      with_r["count"] == without["count"] and with_r["steps"] == without["steps"]
      and with_r.get("people") == without.get("people"), (with_r["count"], without["count"]))
paths = {r["path"] for r in with_r["research"]}
check("3. no research record appears among the steps", not any(s.get("path") in paths for s in with_r["steps"]))
check("3. every row carries the specialist line; notes say 'agent-written research note, not reviewed by a specialist'",
      all(r["specialist"] == ("agent-written research note, not reviewed by a specialist" if r["kind"] == "note"
                              else "not reviewed by a specialist") for r in with_r["research"]))
ps = {r["path"]: r for r in with_r["research"]}.get("research/map/product-states.md")
check("3. main today: product-states has C1 and C3 confirmed, 2 of 6 claims (partial); N1 has no report",
      ps and bs.research_label(ps) == "published, unchecked; check reports: C1 confirmed, C3 confirmed; reports cover 2 of 6 claims (partial)"
      and bs.research_label({r["path"]: r for r in with_r["research"]}["research/notes/N1.md"]) == "published, unchecked",
      ps and bs.research_label(ps))

# 4. the page
site = (ROOT / "docs" / "assets" / "site.js").read_text()
page = (ROOT / "docs" / "research.html").read_text()
script = page[page.index("<script>"):]
check("4. the page is in the navigation", '["research.html", "Research"]' in site)
check("4. the page reads only the published feed, inserts fields as text (no innerHTML), and links nothing unpinned",
      "Q.loadStatus()" in script and "innerHTML" not in script and "s.research" in script and "/blob/main/" not in page)
check("4. the page says records are not proofs, not counted, admit nothing, and are not a whole-record outcome",
      "not proofs" in page and "not counted among the proved steps" in page and "admit nothing" in page
      and "not a whole-record outcome" in page and "not a review by a" in page)
check("4. the page separates Publisher from Author and shows each report's checker",
      "<th>Publisher</th>" in page and "<th>Author</th>" in page and "checker (declared)" in script and "added by" in script)

hermetic_git.self_check(Path(__file__).resolve(), check)
print(f"{'FAILED' if fails else 'passed'}: {fails} failure(s)")
sys.exit(1 if fails else 0)
