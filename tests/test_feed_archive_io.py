#!/usr/bin/env python3
"""The feed builder opens nothing under docs/volumes/ while it assembles (review 073 on #284, follow-up).

An instrumented runtime check of the exercised path. It is NOT a proof of an I/O boundary: it sees only
the code this run executes, with this stand-in data, on this Python. A branch the stand-in data does not
reach, a later import, or a read through an interface not listed below would not be seen. Source review
remains needed whenever scripts/build_status.py or anything it imports changes.

What runs: the real scripts/build_status.py, loaded from its file, and its main() end to end: read_tree,
added_commits, resolve_credits, assemble and the JSON it writes. Only the GitHub API (api, api_one) is
replaced by fixed stand-in data, as the other feed tests do, and the clock is fixed. The verification
record is a stand-in made from the tree's own proof blobs, so steps are proved and the feed is not trivial.
Git is hermetic (tests/hermetic_git.py).

What is watched, from before the module is loaded until main() returns:
  * wrappers on builtins.open, io.open, os.open, pathlib.Path.open/read_text/read_bytes/iterdir/glob/rglob,
    os.scandir, os.listdir, os.walk and subprocess.Popen (every argv is recorded);
  * underneath them, a sys.addaudithook hook on the events open, os.listdir, os.scandir, glob.glob and
    subprocess.Popen, which also sees calls that bypass the wrappers (pathlib's own captured references,
    imports), as far as they raise CPython audit events. An audit hook cannot be removed; it records only
    while a flag is set.
Not watched: os.stat, os.path.exists, Path.is_file and other metadata calls (no audit event, no wrapper);
native code that does I/O without raising an audit event; and what a child process reads. For a subprocess
only its argv is checked, so for example `git ls-tree -r`, `git grep` or `git archive` with no docs/volumes
path or object id in its argv would pass unseen.

What fails the test (the "forbidden" set):
  * any path, resolved with realpath against the process's or the git command's directory, under a
    docs/volumes directory (the archive PDF now; the ledger and questions data that pending pull requests
    put there), or the questions generator's input scripts/volumes_questions_input.json;
  * any subprocess argv naming docs/volumes/... (for example `git show HEAD:docs/volumes/x`), any of
    those files' Git object ids (for example `git cat-file -p <blob>`), or a .pdf file.

  1. Positive controls: each kind of access, done on purpose to the archive under the same instrumentation
     (open, io.open, os.open, Path.open/read_bytes/read_text/iterdir/glob, os.listdir/scandir/walk,
     git show HEAD:docs/volumes/<pdf>, git cat-file by blob id), is flagged. Without these a clean run
     would mean nothing.
  2. The real feed run on THIS checkout touches nothing forbidden; it did record its legitimate reads
     (steps.json, the QPCP/Lemmas listing, git ls-tree), so the instrumentation was live.
  3. Invariance, on a fresh clone of this checkout's HEAD (git clone --no-hardlinks, never a worktree):
     the feed bytes are identical with docs/volumes present, absent (moved aside out of the tree), and
     with every file in it replaced by junk plus junk ledger.json, ledger.csv and questions.json added.
     Each variant is also run instrumented and touches nothing forbidden. Only the working tree changes,
     so HEAD and every Git object (including the archive's) stay; the argv check above covers reads of
     those objects. Uncommitted changes in this checkout are covered by (2), not by the clone.
"""
import builtins
import copy
import importlib.util
import io
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
import hermetic_git  # noqa: E402

hermetic_git.isolate("qpcp-feed-archive-io-")
fails = 0


def check(desc, okay, detail=""):
    global fails
    fails += not okay
    print(f"  {'ok  ' if okay else 'FAIL'}  {desc}" + ("" if okay else f": {str(detail)[:900]}"))


# ---------------------------------------------------------------- instrumentation

REC = {"on": False, "events": []}
FORBIDDEN_DIRS = set()   # realpaths of every docs/volumes directory in play (and the moved-aside copy)
FORBIDDEN_FILES = set()  # realpaths of other forbidden files
FORBIDDEN_OIDS = set()   # Git object ids of everything under docs/volumes at HEAD
EXTRA_NAMES = ("volumes_questions_input.json",)
VOLUMES_ARG = re.compile(r"(?:^|[\s:/=])docs/volumes(?:/|$)|^docs/volumes(?:/|$)")


def _note(kind, path, base=None):
    if REC["on"]:
        REC["events"].append((kind, path, base))


def _hook(event, args):
    if not REC["on"]:
        return
    if event == "open":
        _note("audit:open", args[0])
    elif event in ("os.listdir", "os.scandir", "glob.glob"):
        _note("audit:" + event, args[0])
    elif event == "subprocess.Popen":
        _note("audit:popen", args[1], args[2])


sys.addaudithook(_hook)


def _wrap(owner, name, kind, argpos=0, method=False):
    orig = getattr(owner, name)

    def wrapper(*a, **k):
        if REC["on"]:
            target = a[0] if method else (a[argpos] if len(a) > argpos else k.get("path", k.get("file", k.get("top", "."))))
            _note(kind, target)
        return orig(*a, **k)
    wrapper.__wrapped__ = orig
    setattr(owner, name, wrapper)


_wrap(builtins, "open", "builtins.open")
if io.open is not builtins.open:
    _wrap(io, "open", "io.open")
else:
    io.open = builtins.open  # the same function object: the wrapper above covers both names
_wrap(os, "open", "os.open")
_wrap(os, "scandir", "os.scandir")
_wrap(os, "listdir", "os.listdir")
_wrap(os, "walk", "os.walk")
for _m in ("open", "read_text", "read_bytes", "iterdir", "glob", "rglob"):
    _wrap(pathlib.Path, _m, "Path." + _m, method=True)
_popen_init = subprocess.Popen.__init__


def _popen(self, args, *a, **k):
    if REC["on"]:
        _note("subprocess", list(args) if isinstance(args, (list, tuple)) else [args], k.get("cwd"))
    return _popen_init(self, args, *a, **k)


subprocess.Popen.__init__ = _popen


def _text(x):
    if isinstance(x, bytes):
        return os.fsdecode(x)
    if isinstance(x, os.PathLike):
        return os.fspath(x) if not isinstance(os.fspath(x), bytes) else os.fsdecode(os.fspath(x))
    return x if isinstance(x, str) else None


def _under(path_text, base=None):
    """Is this path, resolved against `base` (or the current directory), forbidden?"""
    if not path_text:
        return False
    p = path_text if os.path.isabs(path_text) else os.path.join(base or os.getcwd(), path_text)
    real = os.path.realpath(p)
    if real in FORBIDDEN_FILES or any(real == d or real.startswith(d + os.sep) for d in FORBIDDEN_DIRS):
        return True
    norm = os.path.normpath(p).replace(os.sep, "/")
    return ("/docs/volumes/" in norm + "/" or norm.endswith(".pdf")
            or os.path.basename(norm) in EXTRA_NAMES)


def _argv_bad(argv, cwd):
    argv = [_text(a) for a in argv]
    argv = [a for a in argv if a is not None]
    bases = [_text(cwd) or os.getcwd()]
    if argv and os.path.basename(argv[0]) == "git":
        for i, a in enumerate(argv[:-1]):
            if a == "-C":
                bases.append(argv[i + 1] if os.path.isabs(argv[i + 1]) else os.path.join(bases[0], argv[i + 1]))
    for a in argv[1:]:
        if VOLUMES_ARG.search(a) or a.endswith(".pdf") or any(o in a for o in FORBIDDEN_OIDS):
            return True
        if "/" in a or "." in a:
            spec = a.split(":", 1)[1] if re.match(r"^[^/:]*:", a) else a  # rev:path
            if any(_under(spec, b) for b in bases):
                return True
    return False


def forbidden(events):
    bad = []
    for kind, target, base in events:
        if kind in ("subprocess", "audit:popen"):
            argv = target if isinstance(target, (list, tuple)) else [target]
            if _argv_bad(argv, base):
                bad.append((kind, [_text(a) for a in argv]))
        else:
            t = _text(target)
            if t is not None and _under(t):
                bad.append((kind, t))
    return bad


class recording:
    def __enter__(self):
        REC["events"] = []
        REC["on"] = True
        return REC["events"]

    def __exit__(self, *exc):
        REC["on"] = False
        return False


# ---------------------------------------------------------------- stand-in data and one feed run

NOW = datetime(2026, 12, 2, 12, 0, 0, tzinfo=timezone.utc)
REPO = "example/qpcp-proofs"


class FixedDatetime(datetime):
    @classmethod
    def now(cls, tz=None):
        return NOW if tz else NOW.replace(tzinfo=None)


def issue(n, title, labels, state="open", assignees=(), pr=False):
    i = {"number": n, "title": title, "state": state, "labels": [{"name": l} for l in labels],
         "html_url": f"https://example.invalid/issues/{n}", "assignees": [{"login": a} for a in assignees],
         "created_at": "2026-11-20T00:00:00Z", "updated_at": "2026-11-21T00:00:00Z", "user": {"login": f"user{n}"},
         "body": ""}
    if pr:
        i["pull_request"] = {"url": "https://example.invalid"}
    return i


def stand_in_api(tree):
    """Fixed GitHub data: a claim with a holder comment, a report, two proposals, an open pull request with
    its files, a release, and a merged pull request for every contribution commit."""
    open_steps = [s["id"] for s in tree["steps"] if s["id"] not in tree["proofs"]]
    claimed = open_steps[0] if open_steps else "S001"
    issues = [issue(9001, f"{claimed}: claimed", ("step", "claimed"), assignees=("holder",)),
              issue(9002, f"report {claimed}: a typo", ("report",)),
              issue(9003, "Proposal: one", ("proposal",)),
              issue(9004, "Proposal: two", ("proposal",), state="closed")]
    open_pulls = [{"number": 9100, "user": {"login": "holder"}, "title": f"Prove {claimed}",
                   "html_url": "https://example.invalid/pull/9100", "base": {"ref": "main"},
                   "created_at": "2026-11-22T00:00:00Z", "head": {"sha": "0" * 40}, "draft": False}]
    files = {9100: [{"filename": f"QPCP/Proofs/{claimed}.lean", "status": "added"}]}
    releases = [{"tag_name": "v-test", "name": "Test release", "published_at": "2026-11-01T00:00:00Z",
                 "html_url": "https://example.invalid/releases/v-test", "body": "notes"}]

    def api(path, token, repo):
        if path.startswith("/commits/") and path.endswith("/pulls"):
            sha = path.split("/")[2]
            return [{"number": int(sha[:4], 16), "html_url": f"https://example.invalid/pull/{sha[:7]}",
                     "merged_at": "2026-11-15T00:00:00Z", "base": {"ref": "main"}, "user": {"login": "prover"}}]
        if path == "/pulls?state=open":
            return copy.deepcopy(open_pulls)
        m = re.fullmatch(r"/pulls/(\d+)/files", path)
        if m:
            return copy.deepcopy(files.get(int(m.group(1)), []))
        if path == "/issues?state=all":
            return copy.deepcopy(issues)
        if re.fullmatch(r"/issues/\d+/comments", path):
            return [{"user": {"login": "holder"}, "created_at": "2026-11-25T00:00:00Z", "body": "working"}]
        if path == "/releases":
            return copy.deepcopy(releases)
        raise AssertionError(f"unexpected API path in the stand-in: {path}")

    def api_one(path, token, repo):
        return {"author": {"login": "committer"}, "commit": {"author": {"name": "Committer"}}}
    return api, api_one


def stand_in_record(root):
    """A verification record that accepts every proof file at HEAD by its Git blob."""
    out = hermetic_git.git(root, "ls-tree", "HEAD", "--", "QPCP/Proofs/", "QPCP/Refutations/")
    items = []
    for line in out.splitlines():
        meta, path = line.split("\t", 1)
        if path.endswith(".lean"):
            kind = "proof" if path.startswith("QPCP/Proofs/") else "refutation"
            ns = "QPCP.Proof" if kind == "proof" else "QPCP.Refutation"
            items.append({"kind": kind, "id": Path(path).stem, "declaration": f"{ns}.{Path(path).stem}",
                          "path": path, "blob": meta.split()[2], "verdict": "ACCEPTED",
                          "statementDigest": "d" * 64, "dependsOn": [],
                          "statementPath": "QPCP/Statements.lean", "statementLine": 1})
    head = hermetic_git.git(root, "rev-parse", "HEAD")
    return {"format": 1, "run": {"url": "https://example.invalid/run/1", "attempt": 1},
            "verifiedAt": "2026-12-01T00:00:00Z",
            "evidence": {"commit": head, "toolchain": "", "mathlib": "", "items": items}}


def feed(root, workdir, instrument=True):
    """Load root's scripts/build_status.py from its file and run its main(); return (bytes, events)."""
    workdir.mkdir(parents=True, exist_ok=True)
    record_path, out_path = workdir / "record.json", workdir / "status.json"
    record_path.write_text(json.dumps(stand_in_record(root)))
    proofs = {Path(p).stem for p in hermetic_git.git(root, "ls-tree", "--name-only", "HEAD", "--",
                                                     "QPCP/Proofs/").splitlines()}
    api, api_one = stand_in_api({"steps": json.loads((root / "steps.json").read_text()), "proofs": proofs})
    os.environ.update(GH_TOKEN="stand-in", GITHUB_REPOSITORY=REPO)
    old_cwd = os.getcwd()
    os.chdir(root)  # a relative path would resolve against the tree being built
    try:
        events = []
        ctx = recording() if instrument else None
        if ctx:
            events = ctx.__enter__()
        try:
            name = f"build_status_{abs(hash(str(root)))}"
            spec = importlib.util.spec_from_file_location(name, root / "scripts" / "build_status.py")
            bs = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(bs)
            # Only the network and the clock are replaced; everything else is the real module.
            bs.datetime = FixedDatetime
            bs.api, bs.api_one = api, api_one
            sink = io.StringIO()
            real_stdout, sys.stdout = sys.stdout, sink
            try:
                rc = bs.main(["build_status.py", str(out_path), str(record_path)])
            finally:
                sys.stdout = real_stdout
        finally:
            if ctx:
                ctx.__exit__(None, None, None)
        assert rc == 0, f"main returned {rc}: {sink.getvalue()[-400:]}"
        return out_path.read_bytes(), list(events)
    finally:
        os.chdir(old_cwd)


def register_volumes(root):
    d = root / "docs" / "volumes"
    FORBIDDEN_DIRS.add(os.path.realpath(d))
    FORBIDDEN_FILES.add(os.path.realpath(root / "scripts" / "volumes_questions_input.json"))


def legit(events, root):
    """Did the run record its ordinary reads? (The instrumentation was live.)"""
    texts = []
    for kind, target, base in events:
        if kind in ("subprocess", "audit:popen"):
            texts.append(" ".join(_text(a) or "" for a in (target if isinstance(target, (list, tuple)) else [target])))
        else:
            texts.append(_text(target) or "")
    return {"steps.json read": any(t.endswith("steps.json") for t in texts),
            "QPCP/Lemmas listed": any(t.rstrip("/").endswith("QPCP/Lemmas") for t in texts),
            "git ls-tree run": any(" ls-tree " in f" {t} " for t in texts)}


# ---------------------------------------------------------------- 1. positive controls

base = Path(tempfile.mkdtemp())
clone = base / "clone"
subprocess.run(["git", "clone", "-q", "--no-hardlinks", str(ROOT), str(clone)], check=True, capture_output=True)
register_volumes(ROOT)
register_volumes(clone)
vol = clone / "docs" / "volumes"
ls = hermetic_git.git(clone, "ls-tree", "-r", "HEAD", "--", "docs/volumes/")
for line in ls.splitlines():
    FORBIDDEN_OIDS.add(line.split("\t", 1)[0].split()[2])
vol_files = sorted(p for p in vol.iterdir() if p.is_file())
check("0. the archive directory exists in the clone and Git lists its objects (the controls have a target)",
      vol_files and FORBIDDEN_OIDS, (vol_files, FORBIDDEN_OIDS))
target = vol_files[0] if vol_files else vol / "missing"
rel = target.relative_to(clone).as_posix()
oid = sorted(FORBIDDEN_OIDS)[0] if FORBIDDEN_OIDS else "0" * 40


def _os_open():
    fd = os.open(str(target), os.O_RDONLY)
    os.close(fd)


def _relative_open():
    cwd = os.getcwd()
    os.chdir(clone)
    try:
        with open(rel, "rb") as f:
            f.read(1)
    finally:
        os.chdir(cwd)


controls = {
    "builtins.open": lambda: open(target, "rb").close(),
    "open with a relative path": _relative_open,
    "io.open": lambda: io.open(str(target), "rb").close(),
    "os.open": _os_open,
    "Path.open": lambda: target.open("rb").close(),
    "Path.read_bytes": lambda: target.read_bytes(),
    "Path.read_text": lambda: target.read_text(errors="replace"),
    "Path.iterdir": lambda: list(vol.iterdir()),
    "Path.glob": lambda: list(vol.glob("*")),
    "os.listdir": lambda: os.listdir(vol),
    "os.scandir": lambda: list(os.scandir(vol)),
    "os.walk": lambda: list(os.walk(vol)),
    "git show HEAD:docs/volumes/<file>": lambda: subprocess.run(["git", "-C", str(clone), "show", f"HEAD:{rel}"],
                                                                 capture_output=True),
    "git cat-file -t <archive blob id>": lambda: subprocess.run(["git", "-C", str(clone), "cat-file", "-t", oid],
                                                                 capture_output=True),
    "git log -- docs/volumes/<file>": lambda: subprocess.run(
        ["git", "-C", str(clone), "log", "-1", "--format=%H", "--", rel], capture_output=True),
}
missed = []
for name, act in controls.items():
    with recording() as ev:
        act()
    if not forbidden(ev):
        missed.append(name)
check(f"1. every deliberate access to the archive is flagged ({len(controls)} kinds: "
      + ", ".join(controls) + ")", not missed, missed)
# The second layer on its own: the original functions, called past the wrappers, are still seen.
def _bypass_popen():
    p = subprocess.Popen.__new__(subprocess.Popen)
    _popen_init(p, ["git", "-C", str(clone), "show", f"HEAD:{rel}"], stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL)
    p.wait()


bypass = {"the original open, past the wrapper": lambda: builtins.open.__wrapped__(target, "rb").close(),
          "the original os.scandir, past the wrapper": lambda: list(os.scandir.__wrapped__(vol)),
          "the original os.listdir, past the wrapper": lambda: os.listdir.__wrapped__(vol),
          "the original Popen, past the wrapper": _bypass_popen}
missed = []
for name, act in bypass.items():
    with recording() as ev:
        act()
    found = forbidden(ev)
    if not found or any(not k.startswith("audit:") for k, _ in found):
        missed.append((name, found))
check("1. the audit hook alone catches accesses that bypass the wrappers (" + ", ".join(bypass) + ")",
      not missed, missed)

# ---------------------------------------------------------------- 2. the real feed on this checkout

out_root, ev_root = feed(ROOT, base / "run-root")
bad = forbidden(ev_root)
check(f"2. the feed built from this checkout touches nothing under docs/volumes/ ({len(ev_root)} accesses recorded)",
      not bad, bad[:10])
seen = legit(ev_root, ROOT)
check("2. the instrumentation was live: it recorded the feed's ordinary reads (steps.json, the QPCP/Lemmas listing, "
      "git ls-tree)", all(seen.values()), seen)
status = json.loads(out_root)
steps_json = json.loads((ROOT / "steps.json").read_text())
proved = sum(1 for s in status["steps"] if s.get("status") == "proved")
check(f"2. the feed is not trivial: every steps.json step is listed and {proved} are proved from the stand-in record",
      len([s for s in status["steps"] if s["id"].startswith("S")]) == len(steps_json) and proved > 0,
      (len(status["steps"]), len(steps_json), proved))

# ---------------------------------------------------------------- 3. invariance on a fresh clone

out_present, ev_present = feed(clone, base / "run-present")
aside = base / "aside" / "volumes"
aside.parent.mkdir()
FORBIDDEN_DIRS.add(os.path.realpath(aside))
shutil.move(str(vol), str(aside))
was_absent = not vol.exists() and not (clone / "docs" / "volumes").exists() and aside.is_dir()
out_absent, ev_absent = feed(clone, base / "run-absent")
shutil.copytree(str(aside), str(vol))
junked = []
for p in sorted(vol.rglob("*")):
    if p.is_file():
        p.write_bytes(b"junk, not the archive\x00\xff" * 7)
        junked.append(p.name)
for name in ("ledger.json", "ledger.csv", "questions.json"):
    (vol / name).write_bytes(b"{ junk: not json,,, \xff\n")
    junked.append(name)
out_junk, ev_junk = feed(clone, base / "run-junk")
check("3. the archive was really absent, then junk, in the clone's working tree (and HEAD unchanged)",
      was_absent and len(junked) >= 4 and all((vol / n).read_bytes().startswith(b"{ junk") for n in ("ledger.json",))
      and hermetic_git.git(clone, "rev-parse", "HEAD") == hermetic_git.git(ROOT, "rev-parse", "HEAD"),
      junked)
check("3. the feed is byte-identical with docs/volumes present, absent, and replaced by junk "
      f"({len(out_present)} bytes)",
      out_present == out_absent == out_junk,
      [len(out_present), len(out_absent), len(out_junk)])
check("3. none of the three clone runs touches anything forbidden",
      not (forbidden(ev_present) or forbidden(ev_absent) or forbidden(ev_junk)),
      (forbidden(ev_present)[:3], forbidden(ev_absent)[:3], forbidden(ev_junk)[:3]))

hermetic_git.self_check(Path(__file__).resolve(), check)
print(f"{'FAILED' if fails else 'passed'}: {fails} failure(s)")
sys.exit(1 if fails else 0)
