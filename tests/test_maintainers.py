#!/usr/bin/env python3
"""Maintainer identity: one reviewed list of numeric account ids (maintainers.json, scripts/maintainers.py).

  1. The committed list is valid (strict schema, canonical bytes) and today is exactly [40625465].
  2. MAINTAINERS.md's "Maintainer accounts" table mirrors the file, entry for entry.
  3. Every refusal makes the whole list invalid (nobody is a maintainer): not JSON, a repeated key,
     NaN, Infinity, not a list, an empty list, an extra or missing key, a bool, float, string, zero,
     negative or too-large id, a repeated id, ids out of order, a login that is not a login,
     non-canonical bytes, not UTF-8. A missing file is unreadable, not empty.
  4. Event ids: only a positive decimal integer string (or int) in the list is a maintainer. An
     empty, missing, signed, padded, hexadecimal, fractional or login-shaped id is not; the
     login_at_review is never compared (a rename keeps the id, a login alone is nothing).
  5. The command line, run from a copy of the repository: `is-maintainer` prints exactly
     maintainer=true or maintainer=false and exits 0, also when the list is missing or invalid
     (fail closed); `--check` exits 1 on an invalid list.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("maintainers", ROOT / "scripts" / "maintainers.py")
mt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mt)
fails = 0
OWNER_ID = 40625465


def check(desc, okay, detail=""):
    global fails
    fails += not okay
    print(f"  {'ok  ' if okay else 'FAIL'}  {desc}" + ("" if okay else f": {str(detail)[:600]}"))


def refused(text):
    try:
        mt.parse(text)
        return None
    except mt.ListError as e:
        return str(e)


def canon(entries):
    return json.dumps(entries, indent=2) + "\n"


def mirror_rows(md):
    """The (id, login) rows of the table between the mirror markers in MAINTAINERS.md."""
    begin, end = "<!-- maintainers.json mirror: begin -->", "<!-- maintainers.json mirror: end -->"
    if md.count(begin) != 1 or md.count(end) != 1:
        return None
    block = md.split(begin, 1)[1].split(end, 1)[0].strip().splitlines()
    if block[:2] != ["| id | login_at_review |", "|---|---|"]:
        return None
    rows = []
    for line in block[2:]:
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) != 2 or not cells[0].isdigit():
            return None
        rows.append((int(cells[0]), cells[1]))
    return rows


def test_committed():
    text = (ROOT / "maintainers.json").read_text()
    check("1. maintainers.json is valid", refused(text) is None, refused(text))
    check("1. today the list is exactly the maintainer's account id 40625465", mt.load() == frozenset({OWNER_ID}), mt.load())
    rows = mirror_rows((ROOT / "MAINTAINERS.md").read_text())
    check("2. MAINTAINERS.md's table mirrors maintainers.json entry for entry", rows == mt.entries(), (rows, mt.entries()))


def test_refusals():
    good = [{"id": 7, "login_at_review": "alice"}, {"id": 11, "login_at_review": "bob-2"}]
    check("3. control: a small valid list passes", refused(canon(good)) is None and mt.parse(canon(good)) == {7, 11},
          refused(canon(good)))
    g = canon(good)

    def with_(i, **kv):
        e = [dict(x) for x in good]
        e[i].update(kv)
        return canon(e)
    cases = {
        "not JSON": "[{",
        "a repeated key": g.replace('"id": 7,', '"id": 7,\n    "id": 7,'),
        "NaN": g.replace("7", "NaN", 1),
        "Infinity": g.replace("7", "Infinity", 1),
        "an object, not a list": canon({"id": 7, "login_at_review": "alice"}),
        "an empty list": canon([]),
        "a list of ids": canon([7, 11]),
        "an extra key": with_(0, role="admin"),
        "a missing key": canon([{"id": 7}, good[1]]),
        "a bool id": with_(0, id=True),
        "a float id": with_(0, id=7.0),
        "a string id": with_(0, id="7"),
        "a zero id": with_(0, id=0),
        "a negative id": with_(0, id=-7),
        "an id of 2**53": canon([good[0], {"id": 2 ** 53, "login_at_review": "bob"}]),
        "a repeated id": canon([good[0], {"id": 7, "login_at_review": "bob"}]),
        "ids out of order": canon(list(reversed(good))),
        "a login with a space": with_(0, login_at_review="al ice"),
        "an empty login": with_(0, login_at_review=""),
        "a login that is a number": with_(0, login_at_review=7),
        "non-canonical bytes (compact)": json.dumps(good),
        "non-canonical bytes (no final newline)": g.rstrip("\n"),
    }
    for name, text in cases.items():
        check(f"3. refused: {name}", refused(text) is not None)
    check("3. refused: not UTF-8", refused(b"\xff\xfe") is not None)
    try:
        mt.load(Path(tempfile.gettempdir()) / "no-such-dir-qpcp" / "maintainers.json")
        check("3. a missing file is unreadable (ListError), not an empty list", False, "loaded")
    except mt.ListError:
        check("3. a missing file is unreadable (ListError), not an empty list", True)


def test_event_ids():
    ids = frozenset({OWNER_ID})
    yes = ["40625465", OWNER_ID]
    no = ["", " 40625465", "40625465 ", "+40625465", "-40625465", "040625465", "40625465.0", "0x26BE639",
          "nareshgoud274", "7", "0", None, True, 40625465.0, "4062546", "406254650", "40625465\n"]
    check("4. the listed id, as the event's string or as an int, is a maintainer", all(mt.is_maintainer(v, ids) for v in yes))
    bad = [v for v in no if mt.is_maintainer(v, ids)]
    check("4. an empty, missing, padded, signed, leading-zero, fractional, hexadecimal, login-shaped or other id is not",
          not bad, bad)
    check("4. with no list (frozenset()), nobody is a maintainer", not mt.is_maintainer("40625465", frozenset()))


def test_cli():
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        (d / "scripts").mkdir()
        shutil.copy(ROOT / "scripts" / "maintainers.py", d / "scripts" / "maintainers.py")

        def run(*a):
            p = subprocess.run([sys.executable, "-I", str(d / "scripts" / "maintainers.py"), *a],
                               capture_output=True, text=True, cwd=d)
            return p.returncode, p.stdout

        check("5. no list at all: is-maintainer prints maintainer=false, exit 0",
              run("is-maintainer", str(OWNER_ID)) == (0, "maintainer=false\n"))
        check("5. no list at all: --check exits 1", run("--check")[0] == 1)
        shutil.copy(ROOT / "maintainers.json", d / "maintainers.json")
        check("5. the committed list: the maintainer's id prints maintainer=true",
              run("is-maintainer", str(OWNER_ID)) == (0, "maintainer=true\n"))
        check("5. the committed list: another id prints maintainer=false", run("is-maintainer", "84180901") == (0, "maintainer=false\n"))
        check("5. the committed list: an empty id prints maintainer=false", run("is-maintainer", "") == (0, "maintainer=false\n"))
        check("5. the committed list: --check exits 0", run("--check")[0] == 0)
        (d / "maintainers.json").write_text(json.dumps([{"id": OWNER_ID, "login_at_review": "x"}]))
        check("5. a non-canonical list: the listed id prints maintainer=false (fail closed)",
              run("is-maintainer", str(OWNER_ID)) == (0, "maintainer=false\n"))
        check("5. a non-canonical list: --check exits 1", run("--check")[0] == 1)
        check("5. a wrong usage exits 2", run("is-maintainer")[0] == 2 and run()[0] == 2)


def main():
    print("Maintainer identity: one reviewed list of numeric account ids")
    try:
        test_committed()
        test_refusals()
        test_event_ids()
        test_cli()
    except Exception as e:
        import traceback
        traceback.print_exc()
        check("the test ran to completion", False, repr(e))
    print(f"{'FAILED' if fails else 'passed'}: {fails} failure(s)")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
