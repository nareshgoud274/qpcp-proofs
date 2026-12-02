#!/usr/bin/env python3
"""Maintainer-admitted founding steps (MAINTAINERS.md, "Admitting founding steps").

  1. Every step from S061 on has an admission; S001-S060 have none. Each
     admission names a known kind and class and its record at exactly
     admissions/<id>.md, a regular file.
  2. Each record carries the standing line, its stable id, the statement
     exactly as QPCP/Statements.lean has it, the class and count kind of
     steps.json, the Mathlib pin of lake-manifest.json, and every required
     section; it contains no proof.
  3. Statements and steps agree: every `def Sxxx : Prop` has one steps.json
     entry and every entry one definition; ids are unique and in order, so a
     dropped candidate leaves a gap and no id is reused.
  4. admission_of refuses malformed admissions: unknown kind or class, a record
     at another path, a missing record, a record that is a symbolic link.
  5. The feed counts admitted steps by kind, apart from each other and from the
     unclassified earlier steps; retired steps and lemmas are in neither, and a
     step carries its admission and admission commit.
  6. The site's line follows the status: "unproved" while open or claimed,
     never once proved; a formal proof is not called a specialist's review.
     The counts line names the three kinds and the unclassified steps.
  7. create_issues.py puts the standing line and the record in a new issue.
  8. Definitional compatibility exercises (#192): exactly S030 to S033 carry
     the label, keep their exercise designation and have no admission; the
     feed counts them apart from the admitted and the unclassified steps, and
     says how many of the proved they are; an unknown or malformed label is
     ignored; the site shows the label line and the counts. Display only.
  9. Founding batch 3: exactly S062, S067, S069 and S082 are added, each an
     exercise (exercise: true, difficulty 1, no deps) admitted as kind
     exercise, class lemma (the admitted kinds were then 8 exercise, 3 library
     application, 6 program target, and the steps 77; section 10 has the
     current totals). The exercise flag is separate from the kind buckets (S090
     and S104 are exercise-flagged library applications).
 10. Founding batch 4 (REVIEW055): exactly S070, S076, S077, S096, S097 and
     S101 are added, with no deps. S070 is an exercise (flag true, difficulty 1,
     kind exercise, class lemma); S076 a library-application bridge (class
     program-step, no exercise flag); S077, S096 and S097 program targets of
     difficulty 2; S101 a program target of difficulty 3 whose record states its
     dependence on the open S037 (attainment). S106 and S107 are not admitted
     and S066, S068, S083 and S095 are absent. The admitted kinds are then 9
     exercise, 4 library application, 10 program target; classes 8 lemma, 15
     program-step; 16 exercise-flagged steps; and the steps 83.
"""

import importlib.util
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import build_status as bs  # noqa: E402

LINE = "Maintainer-admitted statement; unproved; not reviewed by a specialist."
SECTIONS = ["## Provenance", "## Statement", "## Plain sentence", "## Hypotheses", "## Empty and zero cases",
            "## Narrower scope", "## Relationship to existing steps", "## Relationship to the pinned Mathlib",
            "## Intended use", "## Why it is a separately counted step", "## Not established"]
CLASS_TEXT = {"definitional": "(i) definitional", "lemma": "(ii) genuine lemma", "program-step": "(iii) a specific step"}
KIND_TEXT = {"exercise": "exercise", "library-application": "library application or corollary",
             "program-target": "program target"}

failures = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name)
    if not ok:
        failures.append(name)
        if detail:
            print("     ", str(detail)[:600])


steps = json.loads((ROOT / "steps.json").read_text())
src = (ROOT / "QPCP" / "Statements.lean").read_text()
pin = next(p["rev"] for p in json.loads((ROOT / "lake-manifest.json").read_text())["packages"] if p["name"] == "mathlib")

# 1.
admitted = [s for s in steps if "admission" in s]
check("1. every step from S061 on has an admission, and none before",
      all(("admission" in s) == (int(s["id"][1:]) >= 61) for s in steps), [s["id"] for s in admitted])
valid = {s["id"]: bs.admission_of(s, ROOT) for s in admitted}
check("1. each admission is well formed, with its record at admissions/<id>.md",
      all(valid.values()), [k for k, v in valid.items() if not v])

# 2.
for s in admitted:
    sid, a = s["id"], s["admission"]
    rec = (ROOT / a["record"]).read_text() if (ROOT / a["record"]).is_file() else ""
    body = re.search(rf"^def {sid} : Prop :=\n(.*?)(?=\n\n|\nend )", src, re.S | re.M)
    problems = []
    if LINE not in rec:
        problems.append("standing line")
    if f"| Stable id | `{sid}`" not in rec:
        problems.append("stable id")
    if not body or f"def {sid} : Prop :=\n{body.group(1).rstrip()}\n```" not in rec:
        problems.append("statement differs from QPCP/Statements.lean")
    if f"| Class (reviewer) | {CLASS_TEXT[a['class']]}" not in rec:
        problems.append("class")
    if f"| Counted as | {KIND_TEXT[a['kind']]} |" not in rec:
        problems.append("kind")
    if pin not in rec:
        problems.append("Mathlib pin")
    problems += [h for h in SECTIONS if h not in rec]
    if re.search(r"\btheorem\s+QPCP\.Proof|:=\s*by\b|^\s*(simp|rw|exact|intro|apply)\b", rec, re.M):
        problems.append("proof text")
    check(f"2. {sid}'s record is complete and matches the statement", not problems, problems)

# 3.
defs = re.findall(r"^def (S\d{3}) : Prop", src, re.M)
ids = [s["id"] for s in steps]
check("3. Statements.lean and steps.json name the same steps, in the same order", defs == ids,
      sorted(set(defs) ^ set(ids)))
check("3. ids are unique and increasing (a dropped candidate leaves a gap; no id is reused)",
      len(set(ids)) == len(ids) and [int(i[1:]) for i in ids] == sorted(int(i[1:]) for i in ids))

# 4.
with tempfile.TemporaryDirectory() as t:
    root = Path(t)
    (root / "admissions").mkdir()
    (root / "admissions" / "S900061.md").write_text("x")
    (root / "elsewhere.md").write_text("x")
    (root / "admissions" / "S900062.md").symlink_to(root / "elsewhere.md")

    def adm(sid="S900061", **kw):
        a = {"kind": "exercise", "class": "lemma", "record": f"admissions/{sid}.md"}
        a.update(kw)
        return bs.admission_of({"id": sid, "admission": a}, root)

    check("4. a well-formed admission is accepted", adm() == {"kind": "exercise", "class": "lemma",
                                                              "record": "admissions/S900061.md"}, adm())
    check("4. unknown kind, unknown class, other path, missing record, symbolic link: all refused",
          [adm(kind="target"), adm(**{"class": "ii"}), adm(record="elsewhere.md"), adm("S900063"), adm("S900062"),
           bs.admission_of({"id": "S900061", "admission": "exercise"}, root)] == [None] * 6)

# 5.
tree = {"steps": [{"id": i, "title": i, "section": "S", "difficulty": 1, "deps": [], "program": "foundations"}
                  for i in ("S001", "S002", "S003")] +
                 [{"id": "S900061", "title": "a", "section": "S", "difficulty": 1, "deps": [], "program": "foundations"},
                  {"id": "S900062", "title": "b", "section": "S", "difficulty": 1, "deps": [], "program": "foundations",
                   "retired": True},
                  {"id": "S900063", "title": "c", "section": "S", "difficulty": 2, "deps": [], "program": "foundations"}],
        "admissions": {"S900061": {"kind": "exercise", "class": "lemma", "record": "admissions/S900061.md",
                                   "commit": "a" * 40},
                       "S900062": {"kind": "exercise", "class": "lemma", "record": "admissions/S900062.md",
                                   "commit": "b" * 40},
                       "S900063": {"kind": "program-target", "class": "program-step",
                                   "record": "admissions/S900063.md", "commit": "c" * 40}},
        "programs": [{"id": "foundations", "title": "Foundations", "open": True}], "retired": set(),
        "barriers": [], "lemmas": [{"id": "L7", "program": "foundations", "title": "x"}],
        "proofs": {}, "refutations": {}, "commit": "d" * 40}
doc = bs.assemble(tree, [], [], [], [], record={"commit": "d" * 40, "results": []})
c = doc["count"]
check("5. admitted steps counted by kind, apart from the unclassified earlier steps",
      c["admitted"] == {"exercise": 1, "library-application": 0, "program-target": 1} and c["unclassified"] == 3,
      (c.get("admitted"), c.get("unclassified")))
by = {s["id"]: s for s in doc["steps"]}
check("5. a step carries its admission and admission commit; an earlier step and a lemma carry none",
      by["S900063"]["admission"]["commit"] == "c" * 40 and by["S900063"]["admission"]["kind"] == "program-target"
      and by["S001"]["admission"] is None and by["L7"]["admission"] is None, by["S900063"])

# 6.
def run_js(expr):
    site = (ROOT / "docs" / "assets" / "site.js").read_text()
    if shutil.which("node"):
        r = subprocess.run(["node", "-e", "var window = {};\n" + site + "\nconsole.log(" + expr + ");"],
                           capture_output=True, text=True, timeout=60)
    else:
        r = subprocess.run(["osascript", "-l", "JavaScript", "-e", "var window = {};\n" + site + "\n" + expr + ";"],
                           capture_output=True, text=True, timeout=60)
    if r.returncode:
        raise RuntimeError(r.stderr)
    return json.loads(r.stdout)


a = '{admission: {kind: "exercise", "class": "lemma", record: "admissions/S061.md"}'
lines = run_js("JSON.stringify([" + ", ".join(
    f"window.QPCP.admissionLine({a}, status: {json.dumps(st)}, reviewed: {rv}}})"
    for st, rv in (("open", "false"), ("claimed", "false"), ("proved", "false"), ("pending", "false"),
                   ("proved", "true"))) + ", window.QPCP.admissionLine({status: 'open'}), "
    "window.QPCP.admissionCounts({admitted: {exercise: 4, 'library-application': 2, 'program-target': 2}, unclassified: 60})])")
check("6. open and claimed: the exact standing line", lines[0] == LINE and lines[1] == LINE, lines[:2])
check("6. proved: never 'unproved', a formal verification only, still not a specialist's review",
      "unproved" not in lines[2] and "formal verification only" in lines[2]
      and "not reviewed by a specialist" in lines[2], lines[2])
check("6. pending says pending; a human specialist's review is named only when recorded",
      "pending verification" in lines[3] and "unproved" not in lines[3]
      and lines[4].endswith("reviewed by a human specialist."), lines[3:5])
check("6. a step without an admission has no line", lines[5] == "", lines[5])
check("6. the counts line: 4 exercises, 2 library applications or corollaries, 2 program targets, 60 unclassified",
      "4 exercises" in lines[6] and "2 library applications or corollaries" in lines[6]
      and "2 program targets" in lines[6] and "60 earlier founding steps unclassified" in lines[6], lines[6])

# 7.
spec = importlib.util.spec_from_file_location("create_issues", ROOT / "scripts" / "create_issues.py")
ci = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ci)
made = []


def fake_gh(*args):
    if args[:2] == ("issue", "list"):
        return json.dumps([{"title": f"{s['id']}: x"} for s in steps if s["id"] != "S098"])
    made.append(args)
    return ""


ci.gh, ci.time.sleep = fake_gh, (lambda s: None)
ci.main()
body = made[0][made[0].index("--body") + 1] if made else ""
check("7. a new issue carries the standing line and its admission record",
      len(made) == 1 and LINE in body and "admissions/S098.md" in body and made[0][3].startswith("S098:"), made)
# 7a. Exercise issues say that no claim is needed (REVIEW207/208 item 5; JOIN.md "Claims").
bodies = {s["id"]: ci.body_for(s) for s in steps if s.get("retired") is not True}
ex = [i for i, s in ((s["id"], s) for s in steps) if s.get("exercise") is True and i in bodies]
non = [i for i in bodies if i not in ex]
check("7a. every exercise issue says no claim is needed and never asks for /claim",
      ex and all("no claim is needed" in bodies[i] and "/claim" not in bodies[i] for i in ex),
      [i for i in ex if "/claim" in bodies[i] or "no claim is needed" not in bodies[i]])
check("7a. every other step's issue still asks for /claim and says nothing about no claim",
      non and all("comment `/claim`" in bodies[i] and "no claim" not in bodies[i] for i in non),
      [i for i in non if "comment `/claim`" not in bodies[i]])
check("7a. the exercise rule it repeats is JOIN.md's (read, not changed)",
      "need no claim and are first-come" in (ROOT / "JOIN.md").read_text())
check("7a. only `exercise: true` counts: a truthy non-boolean is not an exercise",
      "comment `/claim`" in ci.body_for(dict(steps[0], exercise="true"))
      and "comment `/claim`" in ci.body_for({k: v for k, v in steps[0].items() if k != "exercise"}))

# 8.
labelled = {s["id"]: s["label"] for s in steps if "label" in s}
check("8. exactly S030 to S033 are labelled definitional, and S061 and S064 library-application-exercise",
      labelled == {"S030": "definitional", "S031": "definitional", "S032": "definitional", "S033": "definitional",
                   "S061": "library-application-exercise", "S064": "library-application-exercise"}, labelled)
check("8. definitional steps keep their exercise designation and have no admission",
      all(s.get("exercise") is True and "admission" not in s for s in steps if s.get("label") == "definitional"))
check("8. library-application-exercise steps are admitted exercises (kind exercise, class lemma), exercise: true",
      all(s.get("exercise") is True and s.get("admission", {}).get("kind") == "exercise"
          and s["admission"].get("class") == "lemma"
          for s in steps if s.get("label") == "library-application-exercise"))
check("8. label_of accepts only a known string",
      [bs.label_of({"label": v}) for v in ("definitional", "library-application-exercise", "Definitional",
                                           "Library-application exercise", "x", 1, None, ["definitional"])]
      == ["definitional", "library-application-exercise", None, None, None, None, None, None])
tree8 = json.loads(json.dumps({k: v for k, v in tree.items() if k != "retired"}))
tree8["retired"] = set()
tree8["steps"][0]["label"] = "definitional"
tree8["steps"][1]["label"] = "bogus"
doc8 = bs.assemble(tree8, [], [], [], [], record={"commit": "d" * 40, "results": []})
c8, by8 = doc8["count"], {s["id"]: s for s in doc8["steps"]}
check("8. the feed counts definitional exercises apart; a bogus label stays unclassified",
      c8["definitional"] == {"total": 1, "proved": 0} and c8["unclassified"] == 2
      and c8["admitted"] == c["admitted"], (c8.get("definitional"), c8.get("unclassified")))
check("8. a step carries its label; others carry none",
      by8["S001"]["label"] == "definitional" and by8["S002"]["label"] is None and by8["L7"]["label"] is None)
check("8. the label changes no status or credit",
      [(s["id"], s["status"], s["credit"]) for s in doc8["steps"]] ==
      [(s["id"], s["status"], s["credit"]) for s in doc["steps"]])
# The display label on admitted steps moves no count: the admission kind is counted first.
def copy_tree(t):
    out = json.loads(json.dumps({k: v for k, v in t.items() if k != "retired"}))
    out["retired"] = set(t.get("retired", ()))
    return out


tree8b, unlabelled = copy_tree(tree), copy_tree(tree)
for st in tree8b["steps"]:
    if st["id"] == "S900061":           # the fixture's admitted exercise stands in for S061/S064
        st["label"] = "library-application-exercise"
docs8b = [bs.assemble(t, [], [], [], [], record={"commit": "d" * 40, "results": []}) for t in (tree8b, unlabelled)]
lab8b = {st["id"]: st["label"] for st in docs8b[0]["steps"]}
check("8. the library-application-exercise label reaches the admitted step's feed entry",
      lab8b.get("S900061") == "library-application-exercise", lab8b)
check("8. the library-application-exercise label moves no count (admitted, definitional, unclassified)",
      docs8b[0]["count"] == docs8b[1]["count"] and docs8b[0]["count"]["admitted"]["exercise"] >= 1,
      (docs8b[0]["count"], docs8b[1]["count"]))
l8 = run_js("JSON.stringify([window.QPCP.labelLine({label: 'definitional'}), window.QPCP.labelLine({label: 'x'}), "
            "window.QPCP.labelLine({}), window.QPCP.labelLine({label: 'library-application-exercise'}), "
            "window.QPCP.labelLine({label: 'constructor'}), window.QPCP.admissionCounts({admitted: {exercise: 4, 'library-application': 3, "
            "'program-target': 6}, unclassified: 56, definitional: {total: 4, proved: 4}}), "
            "window.QPCP.admissionCounts({admitted: {exercise: 1}, unclassified: 3})])")
check("8. the site's label line names a definitional compatibility exercise, and is empty otherwise",
      l8[0].startswith("Definitional compatibility exercise") and "not a substantive result" in l8[0]
      and l8[1] == "" and l8[2] == "", l8[:3])
check("8. the site's library-application-exercise line says routine library algebra, not novel, not a target",
      l8[3].startswith("Library-application exercise") and "not a novel result or a program target" in l8[3]
      and l8[4] == "", l8[3:5])
check("8. the counts line shows the definitional exercises apart, with how many of the proved they are",
      "4 definitional compatibility exercises (4 of the proved), counted apart" in l8[5]
      and "56 earlier founding steps unclassified" in l8[5] and "definitional" not in l8[6], l8[5:])

# 9.
B3 = ["S062", "S067", "S069", "S082"]
by_id = {s["id"]: s for s in steps}
check("9. batch 3: the four steps exist", all(i in by_id for i in B3), [i for i in B3 if i not in by_id])
check("9. batch 3: each is an exercise of difficulty 1 with no dependencies, admitted as kind exercise, class lemma",
      all(by_id[i].get("exercise") is True and by_id[i]["difficulty"] == 1 and by_id[i]["deps"] == []
          and by_id[i]["admission"]["kind"] == "exercise" and by_id[i]["admission"]["class"] == "lemma"
          and by_id[i]["admission"]["record"] == f"admissions/{i}.md" for i in B3 if i in by_id))
kinds = {}
for s in admitted:
    kinds[s["admission"]["kind"]] = kinds.get(s["admission"]["kind"], 0) + 1
check("9. the exercise flag is not the kind: S090 and S104 are exercise-flagged library applications",
      all(by_id[i].get("exercise") is True and by_id[i]["admission"]["kind"] == "library-application"
          for i in ("S090", "S104")))

# 10.
B4 = ["S070", "S076", "S077", "S096", "S097", "S101"]
check("10. batch 4: the six steps exist", all(i in by_id for i in B4), [i for i in B4 if i not in by_id])
want4 = {"S070": (1, True, "exercise", "lemma", "foundations"),
         "S076": (1, None, "library-application", "program-step", "foundations"),
         "S077": (2, None, "program-target", "program-step", "foundations"),
         "S096": (2, None, "program-target", "program-step", "classical"),
         "S097": (2, None, "program-target", "program-step", "classical"),
         "S101": (3, None, "program-target", "program-step", "commuting")}
got4 = {i: (by_id[i]["difficulty"], by_id[i].get("exercise"), by_id[i]["admission"]["kind"],
            by_id[i]["admission"]["class"], by_id[i]["program"]) for i in B4 if i in by_id}
check("10. batch 4: difficulty, exercise flag, kind, class and program of each step as the review decided", got4 == want4,
      got4)
check("10. batch 4: no deps, each record at admissions/<id>.md",
      all(by_id[i]["deps"] == [] and by_id[i]["admission"]["record"] == f"admissions/{i}.md" for i in B4 if i in by_id))
r076 = (ROOT / "admissions" / "S076.md").read_text() if (ROOT / "admissions" / "S076.md").is_file() else ""
check("10. S076's record cites the pinned library lemmas it applies",
      "submatrix_mulVec_equiv" in r076 and "comp_equiv_dotProduct_comp_equiv" in r076 and "library-application bridge" in r076)
r101 = (ROOT / "admissions" / "S101.md").read_text() if (ROOT / "admissions" / "S101.md").is_file() else ""
check("10. S101's record states its dependence on the open S037 (attainment), and S037 is in its background",
      "S037 is open" in r101 and "attainment" in r101 and "S037" in by_id.get("S101", {}).get("background", []))
check("10. S106 and S107 are not admitted; dropped S066, S068, S095 and unselected S083 stay absent",
      not {"S066", "S068", "S083", "S095", "S106", "S107"} & set(by_id))
classes = {}
for s in admitted:
    classes[s["admission"]["class"]] = classes.get(s["admission"]["class"], 0) + 1
check("10. the admitted kinds: 9 exercise, 4 library application, 10 program target; classes 8 lemma, 15 program-step; "
      "16 exercise-flagged; 83 steps",
      kinds == {"exercise": 9, "library-application": 4, "program-target": 10}
      and classes == {"lemma": 8, "program-step": 15}
      and sum(1 for s in steps if s.get("exercise") is True) == 16 and len(steps) == 83,
      (kinds, classes, sum(1 for s in steps if s.get("exercise") is True), len(steps)))

print()
print(f"{len(failures)} failed" if failures else "all passed")
sys.exit(1 if failures else 0)
