#!/usr/bin/env python3
"""Who is a maintainer: the reviewed list of numeric GitHub account ids in maintainers.json.

    maintainers.py --check               validate maintainers.json (exit 0 if valid, 1 if not)
    maintainers.py is-maintainer <id>    exit 0 and print exactly `maintainer=true` or `maintainer=false`
                                         when the list is valid and <id> is a well-formed account id;
                                         otherwise print `maintainer=unknown` and exit 3

WHY NUMERIC IDS. A login can be renamed, and the repository's owner changes if it moves to an
organization; an account's numeric id does neither. The maintainer is decided by the id GitHub puts
in the event (the pull request's author, the comment's author), compared with this list. Never by
`github.repository_owner`, a login, or `author_association` (under an organization every member is
MEMBER). An organization member or collaborator who is not listed is a contributor.

AUTHORITY. The reviewed maintainers.json on main is the only list. Every consumer reads main's copy
(or the pull request's base commit, which is on main), never a pull request's own, and runs the
reader of that same commit:
  - check.yml, job `route`: the pull request AUTHOR's id (github.event.pull_request.user.id). The
    reader and the list are taken from the Git objects of the event's base commit into a temporary
    directory and run there with `python3 -I`; nothing of the pull request's is imported;
  - mandate.yml: the comment AUTHOR's id (github.event.comment.user.id), with this script and the
    list from one checkout of main (an issue_comment workflow always runs main's version);
  - scripts/automerge_shadow.py: the pull request author's id, with the list read at the captured
    main M through the API, and only when this file's blob at M is the one it runs.
None of them uses the account that started or re-ran a run. MAINTAINERS.md mirrors the list
("Maintainer accounts"); tests/test_maintainers.py checks the mirror and every consumer, and that no
owner-login, repository-owner or author_association test remains in the workflows or scripts. Adding an id changes
who is trusted: it is a reviewed maintainer pull request, never automatic, and it takes effect only
once merged.

THREE STATES, NEVER TWO. decide() gives MAINTAINER (a valid list lists the well-formed id),
CONTRIBUTOR (a valid list does not list it) or UNKNOWN (the list is missing, unreadable, too large,
invalid, or could not be parsed for any reason, including a resource error such as deeply nested
JSON; or the event's id is missing or malformed). UNKNOWN is neither "contributor" nor
"maintainer": every consumer waits or refuses on it and reports it as a routing fault (check.yml:
the required `check` fails; mandate.yml: the command is refused; the shadow: nothing is eligible).
MAINTAINERS.md ("Recovery") says what to do when main's list is UNKNOWN.

SCHEMA (strict; anything else makes the whole list invalid):
  [{"id": <positive int>, "login_at_review": "<login>"}, ...]
  - at most MAX_BYTES bytes; a non-empty JSON list; strict JSON (no repeated key, no NaN or Infinity);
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
MAX_BYTES = 65536
MAINTAINER, CONTRIBUTOR, UNKNOWN = "maintainer", "contributor", "unknown"


class ListError(ValueError):
    """maintainers.json is not a valid list: the maintainer identity is UNKNOWN."""


def _pairs(pairs):
    keys = [k for k, _ in pairs]
    if len(set(keys)) != len(keys):
        raise ListError("a key is repeated")
    return dict(pairs)


def _constant(name):
    raise ListError(f"{name} is not allowed")


def parse(data):
    """The ids of a maintainers.json given as bytes or text: a frozenset of ints, or ListError.
    Every failure, a resource error included (deep nesting, memory), is a ListError."""
    if len(data) > MAX_BYTES:
        raise ListError(f"larger than {MAX_BYTES} bytes")
    try:
        return _parse(data)
    except ListError:
        raise
    except (RecursionError, MemoryError) as e:
        raise ListError(f"could not be parsed ({e.__class__.__name__})")


def _parse(data):
    if isinstance(data, bytes):
        try:
            data = data.decode("utf-8")
        except UnicodeDecodeError:
            raise ListError("not UTF-8")
    if not isinstance(data, str):
        raise ListError("not bytes or text")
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


def _read(path):
    try:
        with open(path, "rb") as f:
            raw = f.read(MAX_BYTES + 1)
    except OSError as e:
        raise ListError(f"cannot read {Path(path).name} ({e.__class__.__name__})")
    if len(raw) > MAX_BYTES:
        raise ListError(f"larger than {MAX_BYTES} bytes")
    return raw


def entries(path=LIST):
    """[(id, login_at_review)] of a valid list, in file order (for the MAINTAINERS.md mirror)."""
    raw = _read(path)
    parse(raw)
    return [(e["id"], e["login_at_review"]) for e in json.loads(raw)]


def load(path=LIST):
    """The ids of the list at `path`; ListError if it is missing, unreadable, too large or invalid."""
    return parse(_read(path))


def valid_event_id(event_id):
    """An event's account id: an int in (0, 2**53), or exactly a positive decimal integer string."""
    if type(event_id) is int:
        return 0 < event_id < MAX_ID
    return isinstance(event_id, str) and bool(EVENT_ID.fullmatch(event_id)) and int(event_id) < MAX_ID


def is_maintainer(event_id, ids):
    """True only for a well-formed event id (valid_event_id) in `ids`. A False here does NOT say
    "contributor" unless both the id and the list were valid: callers that must tell the two
    apart use decide()."""
    return valid_event_id(event_id) and int(event_id) in ids


def decide(event_id, path=LIST):
    """(MAINTAINER | CONTRIBUTOR | UNKNOWN, reason). UNKNOWN for a missing or malformed event id,
    and for a list that is missing, unreadable, too large or invalid for any reason."""
    if not valid_event_id(event_id):
        return UNKNOWN, "the event's account id is missing or malformed"
    try:
        ids = load(path)
    except ListError as e:
        return UNKNOWN, f"maintainers.json is unusable ({e})"
    return (MAINTAINER, "listed") if int(event_id) in ids else (CONTRIBUTOR, "not listed")


def main(argv):
    if argv[1:] == ["--check"]:
        try:
            print(f"maintainers.json: {len(load())} maintainer id(s), valid")
            return 0
        except ListError as e:
            print(f"maintainers.json is invalid: {e}", file=sys.stderr)
            return 1
    if len(argv) == 3 and argv[1] == "is-maintainer":
        state, reason = decide(argv[2])
        if state == UNKNOWN:
            print(f"maintainer identity unknown: {reason}", file=sys.stderr)
            print("maintainer=unknown")
            return 3
        print(f"maintainer={'true' if state == MAINTAINER else 'false'}")
        return 0
    print("usage: maintainers.py --check | maintainers.py is-maintainer <numeric-account-id>", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
