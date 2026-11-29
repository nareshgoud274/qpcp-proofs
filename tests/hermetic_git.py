"""Hermetic Git for every test that creates a repository (#188's isolation, shared).

A test that runs git must never read or write a repository it did not make.
Setting `-C` or HOME for one call is not enough: an inherited GIT_DIR,
GIT_WORK_TREE or GIT_INDEX_FILE overrides `-C`, and a system or global config
can add hooks, templates or aliases. The internal review reproduced fixtures
writing commits into a decoy repository through exactly those variables.

`isolate()`, called once at import time before any fixture exists:
  * removes every inherited GIT_* variable from os.environ, so every child
    process (including `env=dict(os.environ, ...)`) starts clean;
  * disables system and global config (GIT_CONFIG_NOSYSTEM, GIT_CONFIG_GLOBAL
    = /dev/null) and gives a private HOME and XDG_CONFIG_HOME;
  * makes one private root and puts every temporary folder under it
    (tempfile.tempdir), with GIT_CEILING_DIRECTORIES at that root, so no
    fixture can discover a repository above it;
  * sets a fixed identity, turns off prompts, and turns off background auto-gc and
    maintenance, which otherwise pack a fixture's objects concurrently with the test.

`self_check(script, check)` is the decoy self-check: it reruns the whole test
script in a child whose environment points GIT_DIR, GIT_WORK_TREE,
GIT_INDEX_FILE, GIT_OBJECT_DIRECTORY, HOME and the global config at a decoy
repository, and then requires that the child passed and that the decoy's
HEAD, refs, packed refs, index, config, object count, status and working
tree are byte-for-byte unchanged.
"""

import atexit
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

CHILD = "QPCP_HERMETIC_CHILD"
IDENTITY = {"GIT_AUTHOR_NAME": "qpcp-test", "GIT_AUTHOR_EMAIL": "qpcp-test@example.invalid",
            "GIT_COMMITTER_NAME": "qpcp-test", "GIT_COMMITTER_EMAIL": "qpcp-test@example.invalid"}
BASE = None


def isolate(prefix="qpcp-test-"):
    """Scrub the Git environment and move every fixture under one private root. Idempotent."""
    global BASE
    if BASE is not None:
        return BASE
    for k in [k for k in os.environ if k.startswith("GIT_")]:
        del os.environ[k]
    # The Lean toolchain stays where it was installed: elan finds it through ELAN_HOME, not the new HOME.
    os.environ.setdefault("ELAN_HOME", str(Path.home() / ".elan"))
    BASE = Path(tempfile.mkdtemp(prefix=prefix)).resolve()
    home, tmp = BASE / "home", BASE / "tmp"
    home.mkdir()
    tmp.mkdir()
    os.environ.update(HOME=str(home), XDG_CONFIG_HOME=str(home / ".config"), GIT_CONFIG_NOSYSTEM="1",
                      GIT_CONFIG_GLOBAL=os.devnull, GIT_CEILING_DIRECTORIES=str(BASE), GIT_TERMINAL_PROMPT="0",
                      # No background auto-gc or maintenance: after a few hundred fixture commits, git
                      # packs objects in a detached process while the test goes on committing and then
                      # deletes the folder ("bad tree object HEAD", "Directory not empty: objects").
                      GIT_CONFIG_COUNT="2", GIT_CONFIG_KEY_0="gc.auto", GIT_CONFIG_VALUE_0="0",
                      GIT_CONFIG_KEY_1="maintenance.auto", GIT_CONFIG_VALUE_1="false",
                      **IDENTITY)
    tempfile.tempdir = str(tmp)
    atexit.register(shutil.rmtree, BASE, True)
    return BASE


def git(repo, *args):
    """git in `repo`, with the isolated environment, failing loudly."""
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True,
                          env=dict(os.environ)).stdout.strip()


def _hash(p):
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None


def snapshot(repo):
    """Everything a stray write could change: HEAD, refs, packed refs, index, config, objects, status, files."""
    repo = Path(repo)
    gd = repo / ".git"
    files = {}
    for p in sorted(repo.rglob("*")):
        if gd in p.parents or p == gd or not p.is_file():
            continue
        files[str(p.relative_to(repo))] = _hash(p)
    return {
        "HEAD file": (gd / "HEAD").read_text(),
        "head": git(repo, "rev-parse", "HEAD"),
        "refs": git(repo, "for-each-ref", "--format=%(refname) %(objectname)"),
        "packed-refs": _hash(gd / "packed-refs"),
        "index": _hash(gd / "index"),
        "config": _hash(gd / "config"),
        "objects": git(repo, "count-objects", "-v"),
        "status": git(repo, "status", "--porcelain=v1", "-uall", "--ignored"),
        "files": files,
    }


def make_decoy(where):
    """A small repository with one commit and one untracked file, to be left alone."""
    decoy = Path(where) / "decoy"
    decoy.mkdir()
    git(decoy, "init", "-q", "-b", "main")
    (decoy / "tracked").write_text("decoy\n")
    git(decoy, "add", "tracked")
    git(decoy, "commit", "-q", "-m", "decoy")
    (decoy / "untracked-marker").write_text("must stay untracked\n")
    (decoy / "home").mkdir()
    (decoy / "home" / ".gitconfig").write_text("[user]\n\tname = hostile\n")
    return decoy


def hostile_env(decoy):
    """The parent's environment with every selector a careless fixture might obey aimed at the decoy."""
    d = Path(decoy)
    return dict(os.environ, **{CHILD: "1"}, GIT_DIR=str(d / ".git"), GIT_WORK_TREE=str(d),
                GIT_INDEX_FILE=str(d / ".git" / "index"), GIT_OBJECT_DIRECTORY=str(d / ".git" / "objects"),
                GIT_CEILING_DIRECTORIES="/", GIT_CONFIG_GLOBAL=str(d / "home" / ".gitconfig"),
                GIT_CONFIG_NOSYSTEM="0", HOME=str(d / "home"), GIT_CONFIG_COUNT="1",
                GIT_CONFIG_KEY_0="user.name", GIT_CONFIG_VALUE_0="hostile")


def is_child():
    return os.environ.get(CHILD) == "1"


def self_check(script, check, args=(), timeout=1800):
    """Rerun `script` under a hostile Git environment; the child must pass and the decoy stay unchanged.

    `check(name, ok, detail)` is the calling test's own reporter. Does nothing in the child."""
    if is_child():
        return
    decoy = make_decoy(Path(tempfile.mkdtemp()))
    before = snapshot(decoy)
    r = subprocess.run([sys.executable, "-I", str(script), *args], env=hostile_env(decoy), capture_output=True,
                       text=True, timeout=timeout)
    after = snapshot(decoy)
    changed = sorted(k for k in before if before[k] != after[k])
    check("hermetic: the whole test passes again under GIT_DIR, GIT_WORK_TREE, GIT_INDEX_FILE, "
          "GIT_OBJECT_DIRECTORY, HOME and a global config aimed at a decoy, and the decoy's HEAD, refs, "
          "index, config, objects, status and files are unchanged",
          r.returncode == 0 and not changed,
          f"child exit {r.returncode}; changed {changed}; tail: {(r.stdout + r.stderr)[-800:]}")
