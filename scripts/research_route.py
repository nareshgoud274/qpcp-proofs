#!/usr/bin/env python3
"""The research-only route of the `check` workflow (lanes addendum section 5, PR B; #176).

    research_route.py classify <base-sha> <merge-sha> <changed-files> <is-maintainer>
    research_route.py validate <base-sha> <merge-sha> <changed-files>

`classify` prints `route=research`, `route=contribution` or `route=maintainer` (for
$GITHUB_OUTPUT) and exits 0, or prints `REJECTED: <reason>` and exits 1.
`validate` re-derives the classification and runs scripts/research_form.py on the one file.

THE COMPARISON, defined once. The workflow checks out nothing from the pull request.
<merge-sha> is the pull request's merge commit for this run (github.sha), and <base-sha> is
the base the event captured (github.event.pull_request.base.sha). The merge commit's first
parent must BE that base: otherwise the run is refused and must be re-run, never compared
against some other base. The delta is then `git diff-tree -r -z --raw --no-renames` from the
base tree to the merge tree: one defined comparison, with modes and object ids read from the
trees, and paths NUL-separated so no file name can be misparsed. No working copy, no text
conversion, no external diff, no API.

COMPLETENESS. Git's delta is complete by construction (no pages). It must also agree with the
event's own count of changed files (`changed_files`), or the run is refused. A one-file research
pull request is therefore an agreement between two independent descriptions of the change.

THE RESEARCH ROUTE (a contributor's pull request only) is taken when, and only when, the delta is
exactly one entry that ADDS a regular file (mode 100644, a blob) at a path of the form
research/<type>/<id>.r<revision>.json known to research_form.py, and `changed_files` is 1.
- Any other change under research/ (a second file, a modification, a deletion, another mode, a
  symlink, a submodule, a name of another form), alone or mixed with other changes, is REFUSED.
- A pull request that touches nothing under research/ takes the contribution route: today's
  gate and full check, unchanged.
- The maintainer's pull requests always take the maintainer route: unchanged.

WHAT THE RESEARCH ROUTE NEVER DOES. It never checks out or executes pull-request content. The
checkout is the base commit, so every script it runs is main's. The pull request's single blob
is read as bytes through `git cat-file`, at most 16 KiB + 1, and passed to research_form.validate
as data; it is never written into the workspace, imported or run. It installs no Lean, fetches
no Mathlib cache, and builds nothing (tests/test_research_route.py checks the workflow).
The residual is as today: a pull request that changes check.yml runs its own copy, so a green
`check` there means nothing; the merger's own classification authorises admission (addendum §5).
"""

import importlib.util
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HEX40 = re.compile(r"^[0-9a-f]{40}$")
MAX_BYTES = 16 * 1024


class RouteError(Exception):
    pass


def _form():
    spec = importlib.util.spec_from_file_location("research_form", ROOT / "scripts" / "research_form.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def git(*args, check=True, repo=None):
    p = subprocess.run(["git", "-C", str(repo or ROOT), *args], capture_output=True)
    if check and p.returncode != 0:
        raise RouteError(f"git {args[0]} failed")
    return p


def parse_raw(data):
    """`git diff-tree -r -z --raw --no-renames` output -> [(old_mode, new_mode, old_id, new_id, status, path)]."""
    out = []
    parts = data.split(b"\0")
    if parts and parts[-1] == b"":
        parts.pop()
    i = 0
    while i < len(parts):
        head = parts[i]
        if not head.startswith(b":") or i + 1 >= len(parts):
            raise RouteError("unparseable diff-tree output")
        fields = head[1:].split(b" ")
        if len(fields) != 5:
            raise RouteError("unparseable diff-tree entry")
        try:
            path = parts[i + 1].decode("utf-8", errors="strict")
        except UnicodeDecodeError:
            path = None
        out.append((fields[0].decode(), fields[1].decode(), fields[2].decode(), fields[3].decode(),
                    fields[4].decode(), path))
        i += 2
    return out


def delta(base, merge, repo=None):
    for sha in (base, merge):
        if not HEX40.fullmatch(sha):
            raise RouteError("a commit id is not 40 lowercase hex")
    parent = git("rev-parse", "--verify", "--quiet", f"{merge}^1^{{commit}}", check=False, repo=repo)
    if parent.returncode != 0 or parent.stdout.decode().strip() != base:
        raise RouteError("the merge commit's first parent is not the captured base; re-run the check")
    return parse_raw(git("diff-tree", "-r", "-z", "--raw", "--no-renames", "--no-ext-diff", "--no-textconv",
                         base, merge, repo=repo).stdout)


def classify_entries(entries, changed_files, maintainer, form):
    """(route, the one research path or None); RouteError for a refused change. Pure."""
    if maintainer:
        return "maintainer", None
    research = [e for e in entries if e[5] is None or e[5] == "research" or e[5].startswith("research/")]
    if not research:
        return "contribution", None
    if len(entries) != 1 or changed_files != 1:
        raise RouteError(f"a change under research/ must be exactly one added file and nothing else; "
                         f"this pull request changes {len(entries)} (the event counts {changed_files})")
    old_mode, new_mode, _, new_id, status, path = entries[0]
    if path is None:
        raise RouteError("the file name is not valid UTF-8")
    if status != "A" or old_mode != "000000":
        raise RouteError("a research record is only ever added, never modified or deleted")
    if new_mode != "100644":
        raise RouteError(f"a research record must be a regular file (Git mode 100644), not mode {new_mode}")
    if not form.PATH_RE.fullmatch(path):
        raise RouteError("the path is not research/<type>/<id>.r<revision>.json")
    if not HEX40.fullmatch(new_id):
        raise RouteError("the blob id is malformed")
    return "research", path


def read_blob(merge, path, repo=None):
    entry = git("ls-tree", "-z", merge, "--", path, repo=repo).stdout.rstrip(b"\0")
    meta, _, name = entry.partition(b"\t")
    fields = meta.split(b" ")
    if len(fields) != 3 or fields[0] != b"100644" or fields[1] != b"blob" or name.decode("utf-8", "replace") != path:
        raise RouteError("the file is not a regular blob in the merge tree")
    size = int(git("cat-file", "-s", fields[2].decode(), repo=repo).stdout.strip() or b"-1")
    if not 0 <= size <= MAX_BYTES:
        raise RouteError(f"the record is {size} bytes; at most {MAX_BYTES}")
    data = git("cat-file", "blob", fields[2].decode(), repo=repo).stdout
    if len(data) != size:
        raise RouteError("the blob's size changed while it was read")
    return data


def main(argv):
    form = _form()
    try:
        if len(argv) == 6 and argv[1] == "classify":
            entries = delta(argv[2], argv[3])
            route, _ = classify_entries(entries, int(argv[4]), argv[5] == "true", form)
            print(f"route={route}")
            return 0
        if len(argv) == 5 and argv[1] == "validate":
            entries = delta(argv[2], argv[3])
            route, path = classify_entries(entries, int(argv[4]), False, form)
            if route != "research":
                raise RouteError("not a research-only pull request")
            r = form.validate(path, read_blob(argv[3], path))
            admit = "machine-admissible" if r["type"] in form.MACHINE_ADMISSIBLE else "held for the curator"
            print(form.safe_line(f"ACCEPTED: {r['type']} {r['id']} r{r['revision']} ({admit}); "
                                 "the form only: nothing is admitted, and nothing gates a merge on this"))
            return 0
        print("usage: research_route.py classify <base> <merge> <changed-files> <true|false> | "
              "validate <base> <merge> <changed-files>")
        return 2
    except (RouteError, form.FormError, ValueError) as e:
        print(form.safe_line(f"REJECTED: {e}"))
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
