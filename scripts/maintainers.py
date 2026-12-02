#!/usr/bin/env python3
"""Who is a maintainer: the reviewed list of numeric GitHub account ids in maintainers.json.

    maintainers.py --check               validate maintainers.json (exit 0 if valid, 1 if not)
    maintainers.py is-maintainer <id>    print `maintainer=true` or `maintainer=false` (exit 0)

WHY NUMERIC IDS. A login can be renamed, and the repository's owner changes if it moves to an
organization; an account's numeric id does neither. The maintainer is decided by the id GitHub puts
in the event (the pull request's author, the comment's author), compared with this list. Never by
`github.repository_owner`, a login, or `author_association` (under an organization every member is
MEMBER). An organization member or collaborator who is not listed is a contributor.

AUTHORITY. The reviewed maintainers.json on main is the only list. Every consumer reads main's copy
(or the pull request's base commit, which is on main), never a pull request's own. NOT YET WIRED
IN: until a second pull request switches them, check.yml, mandate.yml and the shadow still use their
earlier tests, so this list changes nothing yet (it must be on main before check.yml can read it at
a pull request's base). MAINTAINERS.md mirrors it ("Maintainer accounts"); tests/test_maintainers.py
checks the mirror. Adding an id changes
who is trusted: it is a reviewed maintainer pull request, never automatic, and it takes effect only
once merged.

FAIL CLOSED. A missing, unreadable or invalid list, or an id that is not a positive decimal
integer, means "not a maintainer" (is-maintainer prints maintainer=false). The shadow, for which
"maintainer" is the restrictive outcome, treats an unreadable list as incomplete instead.

SCHEMA (strict; anything else makes the whole list invalid):
  [{"id": <positive int>, "login_at_review": "<login>"}, ...]
  - a non-empty JSON list; strict JSON (no repeated key, no NaN or Infinity);
  - each entry has exactly the keys `id` and `login_at_review`;
  - id: a positive int below 2**53 (never a bool, float or string); ids are distinct and sorted;
  - login_at_review: the account's login when the entry was reviewed. It is for the reader only
    and is never compared with anything: a later rename does not change who is a maintainer;
  - the file's bytes are canonical: json.dumps(list, indent=2) plus a newline.
"""

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LIST = ROOT / "maintainers.json"
KEYS = {"id", "login_at_review"}
LOGIN = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9]|-(?=[A-Za-z0-9])){0,38}")
EVENT_ID = re.compile(r"[1-9][0-9]{0,15}")
MAX_ID = 2 ** 53


class ListError(ValueError):
    """maintainers.json is not a valid list: nobody is a maintainer."""


def _pairs(pairs):
    keys = [k for k, _ in pairs]
    if len(set(keys)) != len(keys):
        raise ListError("a key is repeated")
    return dict(pairs)


def _constant(name):
    raise ListError(f"{name} is not allowed")


def parse(data):
    """The ids of a maintainers.json given as bytes or text: a frozenset of ints, or ListError."""
    if isinstance(data, bytes):
        try:
            data = data.decode("utf-8")
        except UnicodeDecodeError:
            raise ListError("not UTF-8")
    try:
        entries = json.loads(data, object_pairs_hook=_pairs, parse_constant=_constant)
    except ListError:
        raise
    except ValueError as e:
        raise ListError(f"not JSON ({e.__class__.__name__})")
    if not isinstance(entries, list) or not entries:
        raise ListError("not a non-empty list")
    ids = []
    for e in entries:
        if not isinstance(e, dict) or set(e) != KEYS:
            raise ListError(f"an entry does not have exactly the keys {sorted(KEYS)}")
        i, login = e["id"], e["login_at_review"]
        if type(i) is not int or not 0 < i < MAX_ID:
            raise ListError("an id is not a positive integer")
        if not isinstance(login, str) or not LOGIN.fullmatch(login):
            raise ListError("a login_at_review is not a GitHub login")
        ids.append(i)
    if ids != sorted(set(ids)):
        raise ListError("the ids are repeated or not in increasing order")
    if data != json.dumps(entries, indent=2) + "\n":
        raise ListError("the bytes are not canonical (json.dumps(list, indent=2) and a newline)")
    return frozenset(ids)


def entries(path=LIST):
    """[(id, login_at_review)] of a valid list, in file order (for the MAINTAINERS.md mirror)."""
    raw = Path(path).read_bytes()
    parse(raw)
    return [(e["id"], e["login_at_review"]) for e in json.loads(raw)]


def load(path=LIST):
    """The ids of the list at `path`; ListError if it is missing, unreadable or invalid."""
    try:
        raw = Path(path).read_bytes()
    except OSError as e:
        raise ListError(f"cannot read {Path(path).name} ({e.__class__.__name__})")
    return parse(raw)


def is_maintainer(event_id, ids):
    """True only for an event id that is exactly a positive decimal integer string (or int) in `ids`."""
    if type(event_id) is int:
        return 0 < event_id < MAX_ID and event_id in ids
    if not isinstance(event_id, str) or not EVENT_ID.fullmatch(event_id):
        return False
    return int(event_id) in ids


def main(argv):
    if argv[1:] == ["--check"]:
        try:
            print(f"maintainers.json: {len(load())} maintainer id(s), valid")
            return 0
        except ListError as e:
            print(f"maintainers.json is invalid: {e}", file=sys.stderr)
            return 1
    if len(argv) == 3 and argv[1] == "is-maintainer":
        try:
            ids = load()
        except ListError as e:
            print(f"maintainers.json unusable ({e}): nobody is a maintainer", file=sys.stderr)
            ids = frozenset()
        print(f"maintainer={'true' if is_maintainer(argv[2], ids) else 'false'}")
        return 0
    print("usage: maintainers.py --check | maintainers.py is-maintainer <numeric-account-id>", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
