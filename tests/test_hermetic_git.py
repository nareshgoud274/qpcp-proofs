#!/usr/bin/env python3
"""The shared hermetic-Git helper (tests/hermetic_git.py) does what the other tests rely on.

  1. isolate() removes every inherited GIT_* variable, turns off system and
     global config, gives a private HOME, and puts temporary folders under
     one private root with a Git ceiling there.
  2. The decoy self-check passes for a fixture that commits in its own
     temporary repository after isolate().
  3. It FAILS for a fixture that obeys an inherited GIT_DIR (here, one that
     restores the variables isolate() removed): the decoy's HEAD, refs,
     index, objects and status change, and the check names them.
"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
import hermetic_git  # noqa: E402

LEAKY = os.environ.get("QPCP_HERMETIC_TEST_LEAKY") == "1"
inherited = {k: v for k, v in os.environ.items() if k.startswith("GIT_")}
base = hermetic_git.isolate("qpcp-hermetic-test-")
fails = 0


def check(desc, okay, detail=""):
    global fails
    fails += not okay
    print(f"  {'ok  ' if okay else 'FAIL'}  {desc}" + ("" if okay else f": {str(detail)[:800]}"))


if LEAKY:  # the careless fixture: it brings back what it inherited
    os.environ.update(inherited)
d = Path(tempfile.mkdtemp())
(d / "f").write_text("x\n")
for args in (["init", "-q"], ["add", "-A"], ["commit", "-qm", "fixture"]):
    subprocess.run(["git", "-C", str(d), *args], check=True, capture_output=True)

if not hermetic_git.is_child():
    print("The hermetic-Git helper")
    check("1. no inherited GIT_* variable survives except the helper's own",
          {k for k in os.environ if k.startswith("GIT_")} <=
          {"GIT_CONFIG_NOSYSTEM", "GIT_CONFIG_GLOBAL", "GIT_CEILING_DIRECTORIES", "GIT_TERMINAL_PROMPT",
           "GIT_CONFIG_COUNT", "GIT_CONFIG_KEY_0", "GIT_CONFIG_VALUE_0", "GIT_CONFIG_KEY_1", "GIT_CONFIG_VALUE_1",
           *hermetic_git.IDENTITY}, sorted(k for k in os.environ if k.startswith("GIT_")))
    check("1. private HOME and temporary root, with the ceiling there",
          os.environ["HOME"].startswith(str(base)) and tempfile.gettempdir().startswith(str(base))
          and os.environ["GIT_CEILING_DIRECTORIES"] == str(base) and os.environ["GIT_CONFIG_GLOBAL"] == os.devnull, "")
    check("1. background auto-gc and maintenance are off (they race a fixture's commits)",
          subprocess.run(["git", "config", "gc.auto"], capture_output=True, text=True).stdout.strip() == "0"
          and subprocess.run(["git", "config", "maintenance.auto"], capture_output=True, text=True).stdout.strip() == "false", "")
    hermetic_git.self_check(Path(__file__).resolve(), check)
    # 3. the same file, leaky, must be caught.
    os.environ["QPCP_HERMETIC_TEST_LEAKY"] = "1"
    caught = []
    hermetic_git.self_check(Path(__file__).resolve(), lambda n, ok, det="": caught.append((ok, det)))
    del os.environ["QPCP_HERMETIC_TEST_LEAKY"]
    check("3. a fixture that obeys an inherited GIT_DIR is caught: the decoy's HEAD, index and objects changed",
          len(caught) == 1 and not caught[0][0] and all(k in caught[0][1] for k in ("'head'", "'index'", "'objects'")),
          caught)
    print(f"{'FAILED' if fails else 'passed'}: {fails} failure(s)")
sys.exit(1 if fails else 0)
