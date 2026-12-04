#!/usr/bin/env python3
"""Maintainer identity: one reviewed list of numeric account ids (maintainers.json, scripts/maintainers.py).

Three outcomes, never two: maintainer (a valid list lists the id), contributor (a valid list does not)
and unknown (a missing, unreadable, oversized or invalid list, a reader failure, or a missing or
malformed event id). Unknown waits or refuses; it is never read as either of the others.

  1. The committed list is valid (strict schema, canonical bytes) and today is exactly [40625465].
  2. MAINTAINERS.md's "Maintainer accounts" table mirrors the file, entry for entry.
  3. Every refusal makes the whole list invalid: not JSON, a repeated key, NaN, Infinity, not a list,
     an empty list, an extra or missing key, a bool, float, string, zero, negative or too-large id, a
     repeated id, ids out of order, a login that is not a login, non-canonical bytes, not UTF-8, more
     than 64 KiB, and JSON nested deeply enough to exhaust the parser (a ListError, never a
     RecursionError). A missing file is unreadable, not empty.
  4. Event ids: only a positive decimal integer string (or int) in the list is a maintainer; decide()
     gives the three states, and unknown for a bad event id or a bad list.
  5. The command line, run from a copy: `is-maintainer` prints exactly maintainer=true or
     maintainer=false (exit 0) for a valid list and id, and maintainer=unknown (exit 3) otherwise;
     `--check` exits 1 on an invalid list.
  6. check.yml, executed: the route job's `who` step in a real Git repository, with the reader and
     the list taken from the base commit's objects. The PR AUTHOR's id decides (re-runs by other
     accounts, renames, a move to an organization, the old owner login on another account change
     nothing). A head commit that lists its own author, or replaces the reader with one that says
     yes, in the checked-out tree, does not authorize. Unknown, with a fixed reason: a missing or
     malformed author id or base commit, a base before step 1 (no list or no reader: "update the
     branch"), an invalid, deeply nested or oversized list, a reader that crashes or prints anything
     else. The protocol also works with step 1's reader (the one on main until this merges), whose
     is-maintainer says "false" for an invalid list: --check runs first.
  7. check.yml, executed: `classify` gives route=unknown for unknown; the `check` job fails with
     "maintainer identity unknown: <reason>; see MAINTAINERS.md recovery" and accepts only the three
     defined routes; the pre-merge step refuses a proposed list the base reader refuses. Statically:
     the route job checks out only the base commit, decides once (`who`, first), and exports
     `maintainer` and its reason; the full job runs only on the contribution and maintainer routes.
  8. mandate.yml, executed with a stand-in gh: the holder may close; the comment AUTHOR whose id is
     listed may close whatever their login; another account, even one with the old owner login, may
     not; with a missing, invalid or deeply nested list, or no comment author id, a non-holder's close
     is refused as "maintainer identity unknown" (exit 1, a comment on the issue), and the holder's
     own close goes ahead with the fault logged.
  9. Every consumer reads the same list through scripts/maintainers.py (check.yml, mandate.yml, the
     shadow), and no workflow or script tests the owner's login, github.repository_owner,
     author_association, or the account that started or re-ran a run.
 10. Hermetic: every Git fixture is isolated (tests/hermetic_git.py), and the whole file passes again
     under a hostile Git environment aimed at a decoy, which stays unchanged.
"""
import json
import os
import re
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
sys.path.insert(0, str(ROOT / "tests"))
import hermetic_git  # noqa: E402

hermetic_git.isolate("qpcp-maintainers-")
git = hermetic_git.git
fails = 0
OWNER_ID = 40625465
NESTED = "[" * 200000 + "]" * 200000 + "\n"
WHO = "Is the author a listed maintainer (numeric id; the base commit's reader and list)"
PREMERGE = "The proposed maintainers.json passes the base commit's reader (maintainer pull requests)"
RECOVERY = "see MAINTAINERS.md recovery"
GH_BASH = ["bash", "--noprofile", "--norc", "-eo", "pipefail", "-c"]   # GitHub's default `run` shell

# Step 1's reader (on main until this merges): is-maintainer exits 0 with "false" for an invalid list.
STEP1_STANDIN = '''import json, sys
from pathlib import Path
L = Path(__file__).resolve().parent.parent / "maintainers.json"
def ids():
    try:
        d = json.loads(L.read_text())
        assert isinstance(d, list) and d and json.dumps(d, indent=2) + "\\n" == L.read_text()
        return {e["id"] for e in d}
    except Exception:
        return None
if sys.argv[1:] == ["--check"]:
    sys.exit(0 if ids() is not None else 1)
if len(sys.argv) == 3 and sys.argv[1] == "is-maintainer":
    i = ids() or set()
    print("maintainer=" + ("true" if sys.argv[2].isdigit() and int(sys.argv[2]) in i else "false"))
    sys.exit(0)
sys.exit(2)
'''
CRASHING_READER = "raise SystemExit('boom')\n"
GARBAGE_READER = "import sys\nprint('maintainer=yes' if sys.argv[1:2] != ['--check'] else '')\n"
YES_READER = "print('maintainer=true')\n"
FAILING_DECISION_READER = "import sys\nif sys.argv[1:] != ['--check']:\n    print('maintainer=true')\n    sys.exit(5)\n"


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


LISTED = canon([{"id": OWNER_ID, "login_at_review": "nareshgoud274"}])
OVERSIZE = LISTED + " " * 70000
WITH_ATTACKER = canon([{"id": 5, "login_at_review": "attacker"}, {"id": OWNER_ID, "login_at_review": "nareshgoud274"}])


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
        "more than 64 KiB": OVERSIZE,
    }
    for name, text in cases.items():
        check(f"3. refused: {name}", refused(text) is not None)
    check("3. refused: not UTF-8", refused(b"\xff\xfe") is not None)
    for what, data in (("text", "[" * 30000 + "]" * 30000), ("bytes", ("[" * 30000 + "]" * 30000).encode()),
                       ("objects", '{"a":' * 30000 + "1" + "}" * 30000)):
        try:
            mt.parse(data)
            got = "accepted"
        except mt.ListError as e:
            got = f"ListError: {e}"
        except BaseException as e:      # a resource error escaping would be a fault here
            got = f"escaped {e.__class__.__name__}"
        check(f"3. deeply nested JSON ({what}, within the size limit) is a ListError, never a RecursionError",
              got.startswith("ListError"), got)
    with tempfile.TemporaryDirectory() as d:
        big = Path(d) / "maintainers.json"
        big.write_text(LISTED + " " * 70000)
        try:
            mt.load(big)
            check("3. load() refuses a file over 64 KiB (bounded read)", False, "loaded")
        except mt.ListError as e:
            check("3. load() refuses a file over 64 KiB (bounded read)", "larger" in str(e), e)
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
    malformed = ["", " 40625465", "+40625465", "040625465", "40625465.0", "nareshgoud274", None, True, 40625465.0,
                 "40625465\n", 0, -1, 2 ** 53, str(2 ** 53), "9" * 17, [OWNER_ID]]
    check("4. valid_event_id: only a positive decimal id below 2**53", all(mt.valid_event_id(v) for v in yes + ["7", 7])
          and not [v for v in malformed if mt.valid_event_id(v)], [v for v in malformed if mt.valid_event_id(v)])
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "maintainers.json"
        p.write_text(LISTED)
        got = {"listed": mt.decide(str(OWNER_ID), p)[0], "unlisted": mt.decide("84180901", p)[0],
               "missing id": mt.decide(None, p)[0], "malformed id": mt.decide("40625465 ", p)[0],
               "login as id": mt.decide("nareshgoud274", p)[0]}
        p.write_text(NESTED)
        got["nested list"] = mt.decide(str(OWNER_ID), p)[0]
        p.write_text("[]\n")
        got["empty list"] = mt.decide(str(OWNER_ID), p)[0]
        p.unlink()
        got["no list"] = mt.decide(str(OWNER_ID), p)[0]
    want = {"listed": "maintainer", "unlisted": "contributor", "missing id": "unknown", "malformed id": "unknown",
            "login as id": "unknown", "nested list": "unknown", "empty list": "unknown", "no list": "unknown"}
    check("4. decide(): maintainer, contributor, and unknown for a bad id or a bad list (never contributor)",
          got == want, got)
    check("4. with no list (frozenset()), is_maintainer is False (decide() says unknown, see above)",
          not mt.is_maintainer("40625465", frozenset()))


def test_cli():
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        (d / "scripts").mkdir()
        shutil.copy(ROOT / "scripts" / "maintainers.py", d / "scripts" / "maintainers.py")

        def run(*a):
            p = subprocess.run([sys.executable, "-I", str(d / "scripts" / "maintainers.py"), *a],
                               capture_output=True, text=True, cwd=d)
            return p.returncode, p.stdout

        U = (3, "maintainer=unknown\n")
        check("5. no list at all: is-maintainer prints maintainer=unknown, exit 3", run("is-maintainer", str(OWNER_ID)) == U)
        check("5. no list at all: --check exits 1", run("--check")[0] == 1)
        shutil.copy(ROOT / "maintainers.json", d / "maintainers.json")
        check("5. the committed list: the maintainer's id prints maintainer=true",
              run("is-maintainer", str(OWNER_ID)) == (0, "maintainer=true\n"))
        check("5. the committed list: another id prints maintainer=false", run("is-maintainer", "84180901") == (0, "maintainer=false\n"))
        check("5. the committed list: an empty id is unknown (exit 3)", run("is-maintainer", "") == U)
        check("5. the committed list: a login as id is unknown (exit 3)", run("is-maintainer", "nareshgoud274") == U)
        check("5. the committed list: --check exits 0", run("--check")[0] == 0)
        (d / "maintainers.json").write_text(json.dumps([{"id": OWNER_ID, "login_at_review": "x"}]))
        check("5. a non-canonical list: the listed id is unknown (exit 3)", run("is-maintainer", str(OWNER_ID)) == U)
        check("5. a non-canonical list: --check exits 1", run("--check")[0] == 1)
        (d / "maintainers.json").write_text(NESTED)
        check("5. a deeply nested list: is-maintainer is unknown (exit 3), --check exits 1, no traceback",
              run("is-maintainer", str(OWNER_ID)) == U and run("--check")[0] == 1)
        check("5. a wrong usage exits 2", run("is-maintainer")[0] == 2 and run()[0] == 2)


# ---- workflow plumbing: run a workflow step's script as written ------------------------------------

def jobs(text):
    """{job name: its text}, from the `jobs:` block of a workflow (two-space job keys)."""
    body = text.split("\njobs:\n", 1)[1]
    out, name, buf = {}, None, []
    for line in body.splitlines():
        m = re.match(r"^  ([A-Za-z0-9_-]+):\s*$", line)
        if m:
            if name:
                out[name] = "\n".join(buf)
            name, buf = m.group(1), []
        elif name:
            buf.append(line)
    if name:
        out[name] = "\n".join(buf)
    return out


def block(lines, start, indent):
    """The lines after `start` indented deeper than `indent`, dedented by indent + 2."""
    out = []
    for line in lines[start + 1:]:
        if line.strip() and len(line) - len(line.lstrip()) <= indent:
            break
        out.append(line[indent + 2:])
    while out and not out[-1].strip():
        out.pop()
    return out


def mapping(lines):
    return dict(re.match(r"^([A-Z_]+): (.*)$", l).groups() for l in lines if l.strip() and not l.lstrip().startswith("#"))


def step(job_text, name):
    """(env, run script) of the step called `name` (6-space `- name:` steps)."""
    lines = job_text.splitlines()
    i = next(k for k, l in enumerate(lines) if l == f"      - name: {name}")
    body = block(lines, i, 6)
    env, run = {}, None
    for k, l in enumerate(body):
        if l == "env:":
            env = mapping(block(body, k, 0))
        if l == "run: |":
            run = "\n".join(block(body, k, 0))
    return env, run


def job_env(job_text):
    lines = job_text.splitlines()
    i = lines.index("    env:")
    return mapping(block(lines, i, 4))


def resolve(value, ctx):
    """${{ a.b.c }} against a nested dict; a missing value is an empty string, as on GitHub. Also the
    one compound form check.yml uses to pick a value by event (merge_group):
    ${{ a.b == 'lit' && c.d || e.f }}, with GitHub's semantics: (cond && X) || Y, where X is taken
    only when the condition holds and X is truthy (not null, '', 0 or false)."""
    def path(p):
        v = ctx
        for part in p.split("."):
            v = v.get(part) if isinstance(v, dict) else None
        return v

    def one(m):
        expr = m.group(1).strip()
        sel = re.fullmatch(r"([A-Za-z0-9_.-]+) == '([^']*)' && ([A-Za-z0-9_.-]+) \|\| ([A-Za-z0-9_.-]+)", expr)
        if sel:
            x = path(sel.group(3)) if path(sel.group(1)) == sel.group(2) else None
            v = x if x not in (None, "", 0, False) else path(sel.group(4))
        else:
            assert re.fullmatch(r"[A-Za-z0-9_.-]+", expr), expr
            v = path(expr)
        return "" if v is None else str(v)
    return re.sub(r"\$\{\{\s*(.+?)\s*\}\}", one, value)


def outputs(path):
    return dict(l.split("=", 1) for l in path.read_text().splitlines() if "=" in l) if path.exists() else {}


def tree(d, list_text=LISTED, reader=True):
    """Write a base tree: the list (None: absent) and the reader (True: this one; a string: that source)."""
    (d / "scripts").mkdir(parents=True, exist_ok=True)
    for f in ("maintainers.json", "scripts/maintainers.py"):
        if (d / f).exists():
            (d / f).unlink()
    if reader is True:
        shutil.copy(ROOT / "scripts" / "maintainers.py", d / "scripts" / "maintainers.py")
    elif reader:
        (d / "scripts" / "maintainers.py").write_text(reader)
    if list_text is not None:
        (d / "maintainers.json").write_text(list_text)
    (d / "README").write_text("base\n")


def repo(d, base, head=None):
    """A Git repository whose first commit is `base` (kwargs of tree()) and, if given, a second commit
    `head`, which stays CHECKED OUT (so the working tree is the pull request's). (base sha, head sha)."""
    git(d, "init", "-q", "-b", "main")
    tree(d, **base)
    git(d, "add", "-A")
    git(d, "commit", "-q", "-m", "base")
    b = git(d, "rev-parse", "HEAD")
    h = b
    if head is not None:
        tree(d, **head)
        git(d, "add", "-A")
        git(d, "commit", "-q", "--allow-empty", "-m", "head")
        h = git(d, "rev-parse", "HEAD")
    return b, h


def ctx(author_id, author_login="someone", actor="someone", actor_id=1, owner="nareshgoud274", assoc="NONE",
        comment_id=None, comment_login=None, holder="holder", base_sha="b" * 40, merge_sha="c" * 40):
    return {"github": {
        "repository_owner": owner, "actor": actor, "actor_id": actor_id, "triggering_actor": actor,
        "token": "t", "repository": f"{owner}/qpcp-proofs", "sha": merge_sha,
        "event": {"pull_request": {"user": {"id": author_id, "login": author_login}, "author_association": assoc,
                                   "number": 1, "base": {"sha": base_sha}, "changed_files": 1},
                  "comment": {"user": {"id": comment_id, "login": comment_login}, "body": "/milestone a finding of some length"},
                  "issue": {"number": 5, "user": {"login": holder}}}}}


CHECK_YML = (ROOT / ".github/workflows/check.yml").read_text()
J = jobs(CHECK_YML)


def run_step(env, run, cwd, c, extra=None):
    out = Path(tempfile.mkdtemp()) / "github_output"
    e = {k: resolve(v, c) for k, v in env.items()}
    e.update(extra or {})
    p = subprocess.run(GH_BASH + [run], cwd=cwd, capture_output=True, text=True,
                       env=dict(os.environ, GITHUB_OUTPUT=str(out), **e))
    return p.returncode, outputs(out), p.stdout + p.stderr


def test_check_who():
    env, run = step(J["route"], WHO)
    # On merge_group the same two values come from the `group` job (the queued pull request's author id
    # from the API, the group's base); tests/test_merge_group.py runs this step for that event.
    check("6. the who step reads only the PR author's id and the base commit from the event",
          env == {"AUTHOR_ID": "${{ github.event_name == 'merge_group' && needs.group.outputs.author_id "
                               "|| github.event.pull_request.user.id }}",
                  "BASE_SHA": "${{ github.event_name == 'merge_group' && needs.group.outputs.base_sha "
                              "|| github.event.pull_request.base.sha }}"}, env)

    def who(c, base=None, head=None, base_sha=None):
        d = Path(tempfile.mkdtemp())
        b, _ = repo(d, base or {}, head)
        c["github"]["event"]["pull_request"]["base"]["sha"] = b if base_sha is None else base_sha
        rc, o, log = run_step(env, run, d, c)
        return rc, o.get("maintainer"), o.get("identity_reason", ""), log

    T, F, U = "true", "false", "unknown"
    cases = [
        ("the maintainer's own pull request today", ctx(OWNER_ID, "nareshgoud274", "nareshgoud274", OWNER_ID, assoc="OWNER"), {}, None, T),
        ("a listed author, re-run by an unlisted account", ctx(OWNER_ID, "nareshgoud274", "other", 99), {}, None, T),
        ("an unlisted author, re-run by the maintainer", ctx(84180901, "volunteer", "nareshgoud274", OWNER_ID), {}, None, F),
        ("a listed author after a rename", ctx(OWNER_ID, "new-login", "new-login", OWNER_ID), {}, None, T),
        ("a listed author after a move to an organization", ctx(OWNER_ID, "nareshgoud274", owner="qpcp-org", assoc="MEMBER"), {}, None, T),
        ("another account now holding the old owner login", ctx(5, "nareshgoud274", "nareshgoud274", 5, assoc="OWNER"), {}, None, F),
        ("an unlisted organization member", ctx(6, "member", owner="qpcp-org", assoc="MEMBER"), {}, None, F),
        ("an unlisted collaborator", ctx(8, "collab", assoc="COLLABORATOR"), {}, None, F),
        ("a head commit that lists its own author (checked out)", ctx(5, "attacker"), {}, {"list_text": WITH_ATTACKER}, F),
        ("a head commit that replaces the reader with one saying yes (checked out)", ctx(5, "attacker"), {},
         {"reader": YES_READER}, F),
        ("a head commit that lists its author and replaces the reader", ctx(5, "attacker"), {},
         {"list_text": WITH_ATTACKER, "reader": YES_READER}, F),
        ("step 1's reader at the base (stand-in): the maintainer", ctx(OWNER_ID), {"reader": STEP1_STANDIN}, None, T),
        ("step 1's reader at the base (stand-in): a contributor", ctx(7), {"reader": STEP1_STANDIN}, None, F),
        ("a missing author id", ctx(None, "nareshgoud274", "nareshgoud274", OWNER_ID), {}, None, U),
        ("a malformed author id (padded)", ctx(" 40625465"), {}, None, U),
        ("a malformed author id (a login)", ctx("nareshgoud274"), {}, None, U),
        ("an author id of 2**53 or more", ctx(str(2 ** 53)), {}, None, U),
        ("a base without maintainers.json (before step 1)", ctx(OWNER_ID, "nareshgoud274"), {"list_text": None}, None, U),
        ("a base without the reader (before step 1)", ctx(OWNER_ID, "nareshgoud274"), {"reader": False}, None, U),
        ("a base without either, whose head adds both", ctx(5), {"list_text": None, "reader": False},
         {"list_text": WITH_ATTACKER}, U),
        ("an invalid list at the base", ctx(OWNER_ID, "nareshgoud274"), {"list_text": "[40625465]\n"}, None, U),
        ("an invalid list at the base, an unlisted author", ctx(7), {"list_text": "[]\n"}, None, U),
        ("a deeply nested list at the base", ctx(OWNER_ID), {"list_text": NESTED}, None, U),
        ("an oversized list at the base", ctx(OWNER_ID), {"list_text": LISTED + " " * 2_000_000}, None, U),
        ("an invalid list at the base, step 1's reader (it says false; --check catches it)", ctx(7),
         {"list_text": "[]\n", "reader": STEP1_STANDIN}, None, U),
        ("a base reader that crashes", ctx(OWNER_ID), {"reader": CRASHING_READER}, None, U),
        ("a base reader that prints something else", ctx(OWNER_ID), {"reader": GARBAGE_READER}, None, U),
        ("a base reader whose --check passes but whose decision exits non-zero (under GitHub's -e shell)", ctx(OWNER_ID),
         {"reader": FAILING_DECISION_READER}, None, U),
    ]
    for what, c, base, head, want in cases:
        rc, got, reason, log = who(c, base, head)
        ok = rc == 0 and got == want and (want != U or (reason and f"maintainer identity unknown: {reason}" in log))
        check(f"6. {what}: maintainer={want}", ok, (rc, got, reason, log[-400:]))
        if what.startswith("a base without maintainers.json"):
            check("6. ... its reason says to update the branch onto current main and re-run fresh checks",
                  "update the branch onto current main and re-run fresh checks" in reason, reason)
    rc, got, reason, _ = who(ctx(OWNER_ID), base_sha="not-a-sha")
    check("6. a malformed base commit in the event: unknown", (rc, got) == (0, U), (rc, got, reason))
    rc, got, reason, _ = who(ctx(OWNER_ID), base_sha="d" * 40)
    check("6. a base commit that is not there: unknown (no list at base)", (rc, got) == (0, U), (rc, got, reason))
    # The reader that runs is the base commit's file, byte for byte: a head reader saying yes is never run.
    d = Path(tempfile.mkdtemp())
    marker = d.parent / "head-reader-ran"
    b, _ = repo(d, {}, {"reader": f"open({str(marker)!r}, 'w').write('x')\nprint('maintainer=true')\n"})
    rc, o, log = run_step(env, run, d, ctx(5, base_sha=b))
    check("6. the head's scripts/maintainers.py is never executed (reader and data come from the base objects)",
          o.get("maintainer") == F and not marker.exists(), (o, log[-300:]))
    # The reader on main today (step 1, b006e1b), when this clone has it: the owner routes as maintainer.
    try:
        step1 = subprocess.run(["git", "-C", str(ROOT), "cat-file", "blob", "b006e1b:scripts/maintainers.py"],
                               capture_output=True, text=True, check=True).stdout
    except (subprocess.CalledProcessError, OSError):
        step1 = None
    if step1:
        for uid, want in ((OWNER_ID, T), (7, F)):
            rc, got, reason, log = who(ctx(uid), {"reader": step1})
            check(f"6. step 1's real reader (b006e1b) at the base: id {uid} is maintainer={want}", (rc, got) == (0, want),
                  (rc, got, reason, log[-300:]))
        rc, got, reason, log = who(ctx(OWNER_ID), {"reader": step1, "list_text": NESTED})
        check("6. step 1's real reader with a deeply nested list: unknown", (rc, got) == (0, U), (rc, got, reason))
    else:
        print("  note  step 1's reader (b006e1b) is not in this clone; its stand-in was used above")


def test_check_routes():
    env, run = step(J["route"], "Classify (one defined comparison; modes from the trees)")
    for flag, want in (("true", "maintainer"), ("unknown", "unknown"), ("", "unknown"), ("TRUE", "unknown")):
        rc, o, _ = run_step(env, run, ROOT, ctx(OWNER_ID), {"MAINTAINER_PR": flag})
        check(f"7. classify: maintainer flag {flag!r} gives route={want} (no classification runs)",
              rc == 0 and o.get("route") == want, (rc, o))
    cenv, crun = step(J["check"], "Every needed job succeeded, for its route")
    check("7. the check job reads the route job's reason", cenv.get("IDENTITY_REASON") == "${{ needs.route.outputs.identity_reason }}", cenv)

    def final(route, flag, research, pr, attack, reason="", route_result="success"):
        e = {"ROUTE_RESULT": route_result, "ROUTE": route, "RESEARCH": research, "PULL_REQUEST": pr,
             "ATTACK_TESTS": attack, "MAINTAINER_PR": flag, "IDENTITY_REASON": reason}
        p = subprocess.run(GH_BASH + [crun], capture_output=True, text=True, env=dict(os.environ, **e))
        return p.returncode, p.stdout + p.stderr

    for args, want in ((("research", "false", "success", "skipped", "skipped"), 0),
                       (("contribution", "false", "skipped", "success", "skipped"), 0),
                       (("maintainer", "true", "skipped", "success", "success"), 0),
                       (("contribution", "true", "skipped", "success", "skipped"), 1),
                       (("maintainer", "false", "skipped", "success", "success"), 1),
                       (("contribution", "unknown", "skipped", "success", "skipped"), 1),
                       (("maintainer", "unknown", "skipped", "success", "success"), 1)):
        check(f"7. check job: {args} exits {want}", final(*args)[0] == want, final(*args))
    reason = "maintainers.json at the base commit is missing, unreadable or invalid"
    rc, log = final("unknown", "unknown", "skipped", "skipped", "skipped", reason)
    check("7. check job, unknown identity: fails with 'maintainer identity unknown: <reason>; see MAINTAINERS.md recovery'",
          rc == 1 and f"maintainer identity unknown: {reason}; {RECOVERY}" in log, log)
    rc, log = final("unknown", "unknown", "skipped", "success", "skipped", reason)
    check("7. check job, unknown identity: fails even if a job somehow succeeded", rc == 1, log)
    pr_if = re.search(r"^    if: (.*)$", J["pull-request"], re.M).group(1)
    check("7. the full job runs only on the contribution and maintainer routes (never on unknown)",
          pr_if == "needs.route.outputs.route == 'contribution' || needs.route.outputs.route == 'maintainer'", pr_if)
    check("7. research runs only on the research route; attack-tests only on maintainer=true",
          "    if: needs.route.outputs.route == 'research'" in J["research"]
          and "    needs: route\n    if: needs.route.outputs.maintainer == 'true'" in "\n" + J["attack-tests"])

    # The pre-merge check of a proposed list, with the base commit's reader.
    penv, prun = step(J["route"], PREMERGE)
    for what, head, want in (("an unchanged list", {}, 0), ("a valid new list", {"list_text": WITH_ATTACKER}, 0),
                             ("an invalid proposed list", {"list_text": "[40625465]\n"}, 1),
                             ("a deeply nested proposed list", {"list_text": NESTED}, 1),
                             ("a removed list", {"list_text": None}, 1),
                             ("an invalid list with a head reader that accepts anything",
                              {"list_text": "[]\n", "reader": "import sys; sys.exit(0)\n"}, 1)):
        d = Path(tempfile.mkdtemp())
        b, h = repo(d, {}, head)
        rc, _, log = run_step(penv, prun, d, ctx(OWNER_ID, base_sha=b, merge_sha=h))
        check(f"7. pre-merge: {what} at the merge commit: exit {want}", rc == want, log[-400:])


def test_check_static():
    ro = J["route"]
    check("7. route exports `maintainer` and its reason from the who step",
          "      maintainer: ${{ steps.who.outputs.maintainer }}" in ro
          and "      identity_reason: ${{ steps.who.outputs.identity_reason }}" in ro)
    checkouts = re.findall(r"uses: actions/checkout@.*\n((?:\s{8,}.*\n)+)", ro + "\n")
    check("7. route has one checkout: the base commit, no credentials, unconditional",
          len(checkouts) == 1 and "ref: ${{ github.event_name == 'merge_group' && needs.group.outputs.base_sha "
          "|| github.event.pull_request.base.sha }}" in checkouts[0]
          and "persist-credentials: false" in checkouts[0] and "if:" not in checkouts[0], checkouts)
    steps_ = [l.strip() for l in ro.splitlines() if l.startswith("      - ")]
    check("7. the who step is the first step after the checkout",
          len(steps_) >= 2 and steps_[0].startswith("- uses: actions/checkout@") and steps_[1] == f"- name: {WHO}", steps_)
    _, run = step(ro, WHO)
    check("7. the who step runs the reader from a temporary directory with python3 -I, from base objects",
          'git cat-file blob "$BASE_SHA:$p"' in run and "python3 -I scripts/maintainers.py --check" in run
          and 'python3 -I scripts/maintainers.py is-maintainer "$AUTHOR_ID"' in run and 'cd "$d"' in run, run)
    uses = re.findall(r".*\bmaintainer\b.*(?:==|!=).*|.*MAINTAINER_PR: .*", CHECK_YML)
    allowed = {"steps.who.outputs.maintainer", "needs.route.outputs.maintainer"}
    bad = [u.strip() for u in uses if not any(a in u for a in allowed) and not u.strip().startswith("#")
           and "$MAINTAINER_PR" not in u and "route: $ROUTE" not in u]
    check("7. every maintainer test in check.yml reads the route job's decision", not bad, bad)
    check("7. every MAINTAINER_PR is the who step's or the route job's output",
          all(v in ("${{ steps.who.outputs.maintainer }}", "${{ needs.route.outputs.maintainer }}")
              for v in re.findall(r"MAINTAINER_PR: (.*)", CHECK_YML)), re.findall(r"MAINTAINER_PR: (.*)", CHECK_YML))
    check("7. the check job takes the maintainer flag from route", "needs: [route, research, pull-request, attack-tests]" in J["check"]
          and "MAINTAINER_PR: ${{ needs.route.outputs.maintainer }}" in J["check"])


def test_mandate():
    text = (ROOT / ".github/workflows/mandate.yml").read_text()
    Jm = jobs(text)["command"]
    env = job_env(Jm)
    _, run = step(Jm, "Handle the command")
    check("8. mandate reads the comment AUTHOR's id and login, and the issue author as holder; no owner",
          env.get("ACTOR_ID") == "${{ github.event.comment.user.id }}" and env.get("ACTOR") == "${{ github.event.comment.user.login }}"
          and env.get("HOLDER") == "${{ github.event.issue.user.login }}" and "OWNER" not in env, env)
    co = re.search(r"uses: actions/checkout@.*\n((?:\s{8,}.*\n)+)", Jm + "\n").group(1)
    check("8. mandate checks out main only, with the list and the reader, no credentials",
          "ref: main" in co and "persist-credentials: false" in co
          and all(f"            {x}\n" in co for x in ("barriers.json", "maintainers.json", "scripts/maintainers.py")), co)

    def command(c, **t):
        d = Path(tempfile.mkdtemp())
        tree(d, **t)
        (d / "bin").mkdir()
        log = d / "gh.log"
        gh = d / "bin" / "gh"
        gh.write_text(f"#!/bin/sh\nprintf '%s\\n' \"$*\" >> '{log}'\n"
                      "case \"$1 $2\" in 'issue view') echo old body ;; esac\n")
        gh.chmod(0o755)
        e = {k: resolve(v, c) for k, v in env.items()}
        p = subprocess.run(GH_BASH + [run], cwd=d, capture_output=True, text=True,
                           env=dict(os.environ, PATH=f"{d / 'bin'}:{os.environ['PATH']}", **e))
        calls = log.read_text() if log.exists() else ""
        out = p.stdout + p.stderr
        what = ("closed" if "issue close" in calls else
                "unknown" if "Maintainer identity unknown" in calls and "MAINTAINERS.md" in calls else
                "refused" if "Only the mandate's holder or the maintainer" in calls else calls)
        return p.returncode, what, "maintainer identity unknown:" in out

    M = dict(comment_id=OWNER_ID, comment_login="nareshgoud274")
    cases = [
        ("the holder", ctx(None, comment_id=7, comment_login="holder"), {}, (0, "closed", False)),
        ("the maintainer (listed id), not the holder", ctx(None, **M), {}, (0, "closed", False)),
        ("the maintainer after a rename and a move", ctx(None, owner="qpcp-org", comment_id=OWNER_ID, comment_login="new-login"), {},
         (0, "closed", False)),
        ("another account with the old owner login", ctx(None, comment_id=5, comment_login="nareshgoud274"), {}, (0, "refused", False)),
        ("an unlisted organization member", ctx(None, owner="qpcp-org", comment_id=6, comment_login="qpcp-org"), {},
         (0, "refused", False)),
        ("a listed comment author, with an unlisted workflow actor", ctx(None, actor="other", actor_id=99, **M), {},
         (0, "closed", False)),
        ("an unlisted comment author, with the maintainer as workflow actor",
         ctx(None, actor="nareshgoud274", actor_id=OWNER_ID, comment_id=9, comment_login="x"), {}, (0, "refused", False)),
        ("the maintainer, with no list on main", ctx(None, **M), {"list_text": None}, (1, "unknown", True)),
        ("the maintainer, with an invalid list", ctx(None, **M), {"list_text": "[]\n"}, (1, "unknown", True)),
        ("the maintainer, with a deeply nested list", ctx(None, **M), {"list_text": NESTED}, (1, "unknown", True)),
        ("the maintainer, with no reader on main", ctx(None, **M), {"reader": False}, (1, "unknown", True)),
        ("an unlisted account, with an invalid list (not 'only the holder')", ctx(None, comment_id=9, comment_login="x"),
         {"list_text": "[]\n"}, (1, "unknown", True)),
        ("an account with no comment author id", ctx(None, comment_id=None, comment_login="x"), {}, (1, "unknown", True)),
        ("an account with a malformed comment author id", ctx(None, comment_id="40625465 ", comment_login="x"), {},
         (1, "unknown", True)),
        ("the holder, with no list on main (fault logged)", ctx(None, comment_id=7, comment_login="holder"), {"list_text": None},
         (0, "closed", True)),
    ]
    for what, c, t, want in cases:
        got = command(c, **t)
        check(f"8. /milestone from {what}: {want[1]}", got == want, got)


SCANNED = sorted([*(ROOT / ".github" / "workflows").glob("*.yml"), *(ROOT / "scripts").glob("*.py"),
                  *(ROOT / "scripts").glob("*.sh")])
FORBIDDEN = {
    "github.repository_owner": re.compile(r"repository_owner"),
    "author_association": re.compile(r"author_association"),
    "an owner's login (owner.login)": re.compile(r"owner\.login|owner\[.login.\]"),
    "the owner's login as a literal": re.compile(r"nareshgoud274"),
    "who started or re-ran a run": re.compile(r"github\.actor|actor_id|triggering_actor|github\.event\.sender|\bsender\."),
}


def test_consumers():
    mandate = (ROOT / ".github/workflows/mandate.yml").read_text()
    shadow = (ROOT / "scripts/automerge_shadow.py").read_text()
    check("9. check.yml decides through scripts/maintainers.py at the base",
          'python3 -I scripts/maintainers.py is-maintainer "$AUTHOR_ID"' in CHECK_YML)
    check("9. mandate.yml decides through scripts/maintainers.py on main",
          'python3 -I scripts/maintainers.py is-maintainer "$ACTOR_ID"' in mandate)
    check("9. the shadow reads maintainers.json at M through scripts/maintainers.py",
          '"maintainers.py"' in shadow and "contents/maintainers.json?ref={main_sha}" in shadow
          and "maintainer_ids=maintainer_ids" in shadow and "contents/scripts/maintainers.py?ref={main_sha}" in shadow)
    hits = []
    for f in SCANNED:
        if f.name == "maintainers.py":
            continue
        code = f.read_text()
        if f.suffix == ".py":        # prose in docstrings and comments may name what is not used
            code = re.sub(r'"""[\s\S]*?"""', "", code)
        lines = [l.split("#", 1)[0] if f.suffix != ".py" or not l.lstrip().startswith("#") else "" for l in code.splitlines()]
        for k, l in enumerate(lines, 1):
            for what, rx in FORBIDDEN.items():
                if rx.search(l):
                    hits.append(f"{f.relative_to(ROOT)}:{k}: {what}")
    check(f"9. no workflow or script ({len(SCANNED)} files) tests the owner's login, repository_owner, author_association, "
          "or the account that started or re-ran a run", not hits, hits)


def main():
    print("Maintainer identity: one reviewed list of numeric account ids; maintainer, contributor or unknown")
    for t in (test_committed, test_refusals, test_event_ids, test_cli, test_check_who, test_check_routes,
              test_check_static, test_mandate, test_consumers):
        try:
            t()
        except Exception as e:      # one part failing does not hide the others
            import traceback
            traceback.print_exc()
            check(f"{t.__name__} ran to completion", False, repr(e))
    hermetic_git.self_check(Path(__file__).resolve(), check)
    print(f"{'FAILED' if fails else 'passed'}: {fails} failure(s)")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
