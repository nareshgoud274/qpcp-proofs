# Admissions register

The register of attempts on the manual admission route for contributed statements
(#160 amendment, section 4). The amendment fixes what the register records. It does
not fix a file layout. The layout below (numbered sections, tables, entry ids `E<n>`)
is this file's own; where the amendment is silent, the choice is labelled as such.

- **Admission is not enabled.** Posting the amendment enabled nothing (amendment §10).
  Only a later dated comment that links every §10 prerequisite does that. None has
  been posted.
- **No program is selected,** so admission stays off in any case (§3).
- **Append-only, by discipline (§4.1).** This file changes only through reviewed
  maintainer pull requests. A change adds entries; an old entry is never edited or
  deleted, and a mistake is corrected by a new dated entry in section 9. Git history
  keeps every earlier version. This is not tamper-proof storage.

## 1. Governing policy and effective instant

- **Policy:** "Amendment: a manual admission route for contributed statements",
  <https://github.com/nareshgoud274/qpcp-proofs/issues/160#issuecomment-7436767460>
  (comment id 7436767460, author id 40625465, the maintainer's account; created 2026-12-05T10:52:40Z;
  not edited when the comments were read at 2026-12-05T11:01:19Z, after the instant:
  `updated_at` equals `created_at`, and its body was identical to a copy read at 10:56:08Z).
- **Effective instant: the stated-time reading.** The comment states a time, and this
  register reads that stated time. Each part of the reading is recorded on its own line:
  - Source line, verbatim: `**Effective from Dec 5, 7:00 PM SGT (date, time and time zone of posting).**`
    (the first sentence of the comment's first paragraph, Markdown markers included).
  - Comment created_at: 2026-12-05T10:52:40Z
  - Year: 2026, inferred from the comment's created_at; the source line states no year.
  - Reading: Dec 5, 2026, 7:00 PM SGT (+08:00)
  - Effective instant (UTC): 2026-12-05T11:00:00Z
  - Discrepancy, preserved: 7 min 20 s. The stated time is that long after the comment's
    created_at, although the line calls it the time "of posting". The register reads the
    stated time, and the maintainer's clarification (next line) confirms that reading; the
    discrepancy itself is kept as recorded. So events from 10:52:40Z up to
    11:00:00Z precede the instant: the amendment governs events at or after the instant,
    and only those (its opening paragraph). Section 8 records what this scan found in that
    interval (nothing but the comment itself).
  - Maintainer clarification: <https://github.com/nareshgoud274/qpcp-proofs/issues/160#issuecomment-7441238057>
    (comment id 7441238057, author id 40625465, the maintainer's account; created
    2026-12-05T16:21:23Z; not edited when read at 2026-12-05T16:37:03Z: `updated_at` equals
    `created_at`; recorded by entry E4). It states that the effective time is 5 December
    2026, 19:00 SGT (UTC+08:00), i.e. 2026-12-05T11:00:00Z; that the instant is
    deliberately later than the comment's creation at 2026-12-05T10:52:40Z and the
    parenthetical "of posting" was imprecise; that the omitted year is 2026; and that it
    confirms the stated effective instant, changes no earlier record or counted opening,
    and does not enable admission. The amendment comment itself is unchanged.
    The clarification agrees with the reading above, so no correction entry is needed.

## 2. How to read this register

- **Attempt id `A<n>`** is assigned when the attempt is entered (§4.2). The number says
  nothing about order. Order is by opening time, then by the numeric GitHub id of the
  item that opened it (§4.3). An attempt's aliases are its proposal issue, its statement
  pull request, on admission the lemma id its file uses, and for a rehearsal the
  rehearsal record. An issue and its pull request are one attempt and use one slot.
- **Opening time** of a GitHub opening is the earliest GitHub `created_at` among the
  attempt's aliases, with that item's numeric GitHub id; a rehearsal's is its declared
  opening time (§4.6; ties, below). It does not depend on an "opened" event being returned
  and does not change if the title is later edited (§4.3, §4.4).
- **Opening identity** (section 4's column; the forms are this file's own convention,
  from §4.3 and §4.6). Exactly one of:
  - a GitHub opening: `github issue #<n>, id <numeric id>` or
    `github pull request #<n>, id <numeric id>`, optionally followed by `, node <node id>`.
    Its opening time is that item's `created_at`, written as a plain UTC time. Event ids
    are entered where GitHub returns them, otherwise `—`.
  - a rehearsal never on GitHub (§4.6): `local sha256 <64 lowercase hex digits>, no GitHub item`,
    the SHA-256 of its bytes as the maintainer declares them. Its opening time is the
    declared one, written `<UTC time> (declared)`. It has no GitHub id and no event ids
    (`—`); none is invented, and `0` is not used as one.
  - a rehearsal identified by commit and blob (§4.6): `git commit <hex>, blob <hex>, no GitHub item`
    (full 40- or 64-digit object ids), with a declared opening time as above, no GitHub id
    and no event ids.

  A rehearsal later proposed for real keeps its opening identity and opening time (§4.6);
  the continuation's issue or pull request is added to its aliases, with a transition
  recording the link.
- **Ties** (this file's own convention). Equal opening times are ordered by the opening
  item's numeric GitHub id only when both openings are GitHub openings. A tie involving a
  local or commit-and-blob opening is not ordered: every count-dependent decision it
  affects is `held (unresolved tie)` until a dated entry resolves it. No GitHub id is
  invented to order it.
- **Late processing.** An event processed late is entered with its own time and the time
  it was observed; order uses the event's own time (§4.3).
- **States** (§4.5): active `opened`, `statement-pr-open`, `awaiting-decision`,
  `held (<reason>)`; counted but not active `rehearsal (archival)`; terminal `admitted`,
  `declined (<reason>)`, `withdrawn`, `stale-closed`, `refused (<reason>)`, `over-cap`.
  Every transition is entered in section 5 with its time and the event it came from.
- **Entry ids `E<n>`** (this file's own convention; the amendment is silent) number the
  entries of section 3 in the order they were written, so that an attempt, a transition,
  a hold's resolution or a correction can cite one. They are not attempt ids.
- **Records and views.** The entries (section 3), the opening rows (section 4, except
  their Aliases and State columns), the transitions (section 5), the scans (section 8)
  and the corrections (section 9) are records: once merged, they are never edited. Three
  kinds of column are current-state views: an attempt's Aliases and State (section 4) and
  a hold's Status, Entry and "What would resolve it, or how it was resolved" (section 6). A view changes only in the pull request that
  appends the dated record behind the change: a transition row for a state or a recorded
  alias or continuation, a resolving entry for a hold. The view is never the only record
  of a change; an attempt's State is the `To` state of its last transition, when it has
  one.
- **Times** are UTC, `YYYY-MM-DDTHH:MM:SSZ`, real calendar times. A declared opening time
  of a rehearsal is written `<UTC time> (declared)`.

## 3. Entries

| Entry | Written (UTC) | Kind | Summary |
|---|---|---|---|
| E1 | 2026-12-05T11:12:27Z | `note` | Day-one evidence as the amendment states it (§4.9): read-only on 2026-12-02 at about 23:45 +08:00, against `main` 99458038; items 1–292 (145 pull requests), no title starting `Proposal:`, no `proposal` label on any item, no `proposal` label event or proposal-like rename among 1,120 issue events, only `QPCP/Lemmas/.gitkeep` under `QPCP/Lemmas/` (in #92), no rehearsal draft found. Copied from the amendment, not re-derived here. |
| E2 | 2026-12-05T11:12:27Z | `scan` | Read-only re-read through the effective instant (section 8): items 1–314, all created before 2026-12-05T11:00:00Z; every item from #293 to #314 classified; no proposal-like item, label, label event, rename, file or comment found; no read failed. No attempt is entered from it. |
| E4 | 2026-12-05T16:37:03Z | `note` | The maintainer's clarification of the effective instant, comment 7441238057 on #160 (created 2026-12-05T16:21:23Z, not edited when read): 5 December 2026, 19:00 SGT = 2026-12-05T11:00:00Z, deliberately later than the posting; "of posting" imprecise; year 2026; it changes no earlier record or counted opening and enables nothing. It confirms the reading of section 1; it resolves no hold and enters no attempt. |
| E3 | 2026-12-05T11:12:27Z | `hold` | Hold status at this version (section 6): H2 resolved by E2; H1, H3 and H4 open. |

## 4. Attempts

Opening entries (§4.3). Columns: attempt; its opening entry; aliases (kind, number,
numeric id); account (login, numeric id); opening time; opening identity (section 2: a
GitHub opening with its numeric id, or a rehearsal's SHA-256 or commit and blob with no
GitHub id); event ids where GitHub returns them; title as opened; statement as first
proposed (blob or SHA-256); program named; current state (a view, section 2).

| Attempt | Entry | Aliases | Account | Opening time (UTC) | Opening identity | Event ids | Title as opened | Statement as first proposed | Program named | State |
|---|---|---|---|---|---|---|---|---|---|---|

None found by this scan (entry E2).

This is not a declaration that there were none (§4.9: "The register does not declare
zero attempts. A search that found nothing establishes nothing beyond itself."). Holds
H1, H3 and H4 (section 6) stay open.

## 5. State transitions

| Entry | Attempt | From | To | Event (kind, id, time UTC) | Observed (UTC) | Note |
|---|---|---|---|---|---|---|

None.

## 6. Holds

From §4.9. A hold is `resolved` only by citing the register entry that resolves it;
otherwise it is `open` and says what would resolve it. While any hold is open, every
eligibility decision that depends on the count is held.

| Hold | What it covers | Status | Entry | What would resolve it, or how it was resolved |
|---|---|---|---|---|
| H1 | The maintainer's declared inventory of private or local rehearsal drafts and any other proposal-like work not on GitHub, each with the SHA-256 of its bytes and its opening date. | `open` | — | An `inventory` entry declared by the maintainer: each item with its SHA-256 and opening date, or a dated declaration that there is none. A search cannot stand in for it, and the account that writes this file does not declare it on the maintainer's behalf. |
| H2 | Openings between the day-one scan (2026-12-02, items 1–292) and the effective instant. | `resolved` | E2 | Resolved by E2, once this version merges: the item list was read at 2026-12-05T11:01:02Z, after the instant; every item #293–#314 (all created before the instant; none from 11:00:00Z to the read) was classified in section 8; no read failed. What E2 cannot see within that interval belongs to H1 (private work), H3 (deleted, transferred or edited items) and H4 (unlisted contents), which stay open. |
| H3 | Deleted, transferred or edited openings. It is not established that the issue-events API returns events for a deleted issue, nor that the repository event listing is complete. | `open` | — | Suggested here, for the maintainer to decide (the amendment says only that a register entry resolves a hold): evidence that numbers 1–314 are the complete set of items ever opened and that no item was deleted or transferred out (for example, GitHub's own confirmation, or a repository audit source the maintainer can read), entered as a dated entry. Contiguous numbering, 1–314 here, is evidence, not proof. |
| H4 | Unlisted contents: pull request branch contents beyond the file listings read (including earlier heads of force-pushed pull requests), and draft statements posted only as comments, including earlier versions of edited or deleted comments. | `open` | — | Suggested here, for the maintainer to decide (the amendment says only that a register entry resolves a hold): a dated entry recording a read of every pull request's commits (not only its final file listing), including the earlier heads of the force-pushed pull requests #183, #184, #218, #231, #278, #286, #294 and #296, and a determination about comment edit history that the current comment read cannot show. E2 narrows this hold (no `QPCP/Lemmas/L<N>` file in any listing; no statement-like comment from another account) but does not close it. |

## 7. Count

Counted openings: not established. While any hold is open, no number of counted
openings or slots used is stated here (§4.9).

## 8. Scans

### E2: re-read through the effective instant

**Method.** Read-only: `gh api` GET calls and `git ls-remote` on a fresh clone; nothing
was written to GitHub. Pattern tests are lexical.

| Read | Time (UTC) |
|---|---|
| `main` (`git ls-remote`) before | `0e6854253e5d36394e501a8055f73972a7a08606` |
| Item list, `issues?state=all`, paginated | 2026-12-05T11:01:02Z |
| Issue events, `issues/events`, paginated | 2026-12-05T11:01:07Z |
| Issue comments, `issues/comments`, paginated | 2026-12-05T11:01:19Z |
| Pull request review comments, `pulls/comments` | 2026-12-05T11:01:23Z |
| File listings and reviews of every pull request | 2026-12-05T11:01:23Z to 11:04:32Z |
| Pull request heads (`pulls/<n>`) | 2026-12-05T11:04:32Z to 11:05:59Z |
| Search API | 2026-12-05T11:05:59Z |
| End; `main` after | 2026-12-05T11:06:03Z; `0e6854253e5d36394e501a8055f73972a7a08606`, unchanged |

The local clock agreed with GitHub's `Date` header to within one second (checked at
2026-12-05T10:58:30Z).

**Coverage.** Everything GitHub returned up to the reads above, which began after the
effective instant; so every item, event and comment created up to 2026-12-05T11:00:00Z
and still returned is covered. The tree read is `main` at `0e68542` (the merge of #283,
committed 2026-12-05T06:30:05Z), unchanged through the scan.

**Results.**

1. **Items.** 314 items, numbers 1–314, contiguous: 147 issues and 167 pull requests.
   The latest was created at 2026-12-05T08:56:43Z (#314). None was created at or after
   10:52:40Z, so none in the interval between the comment and the instant, and none
   between the instant and the read.
   - No title starts with "Proposal" (case-insensitive). The one near match is #262,
     "Proposals are "proposed, not admitted"; …", a display pull request from the
     maintainer's account.
   - Openers by numeric id: 40625465 (the maintainer's account) 257 items;
     `vincent97198` (31513765) 52 pull requests, all titled `Prove S…`;
     `ApoorvaKatragadda` (84180901) 5 pull requests, four titled `Prove S…` and #185,
     two `research/checks/*.md` calibration files.
2. **Items since the day-one scan, #293–#314** (number, numeric id, opener id, created):

   | Item | Numeric id | Opener id | Created (UTC) | Classification |
   |---|---|---|---|---|
   | #293 | 6749235607 | 40625465 | 2026-12-02T16:07:52Z | maintainer pull request; not an attempt (§1) |
   | #294 | 6749916784 | 40625465 | 2026-12-02T16:41:29Z | maintainer pull request; not an attempt (§1) |
   | #295 | 6750318573 | 40625465 | 2026-12-02T17:02:06Z | maintainer pull request; not an attempt (§1) |
   | #296 | 6751835900 | 40625465 | 2026-12-02T18:30:29Z | maintainer pull request; not an attempt (§1) |
   | #297 | 6767284797 | 40625465 | 2026-12-03T11:22:30Z | maintainer pull request; not an attempt (§1) |
   | #298 | 6767291093 | 40625465 | 2026-12-03T11:22:51Z | maintainer pull request; not an attempt (§1) |
   | #299 | 6781897202 | 40625465 | 2026-12-04T00:49:30Z | maintainer pull request; not an attempt (§1) |
   | #300 | 6789133604 | 31513765 | 2026-12-04T09:33:07Z | proof of S108; one file, `QPCP/Proofs/S108.lean`; not a statement |
   | #301 | 6789137375 | 31513765 | 2026-12-04T09:33:21Z | proof of S109; one file, `QPCP/Proofs/S109.lean`; not a statement |
   | #302 | 6789141101 | 31513765 | 2026-12-04T09:33:35Z | proof of S110; one file, `QPCP/Proofs/S110.lean`; not a statement |
   | #303 | 6789144923 | 31513765 | 2026-12-04T09:33:48Z | proof of S111; one file, `QPCP/Proofs/S111.lean`; not a statement |
   | #304 | 6789148677 | 31513765 | 2026-12-04T09:34:01Z | proof of S112; one file, `QPCP/Proofs/S112.lean`; not a statement |
   | #305 | 6789751179 | 31513765 | 2026-12-04T10:09:54Z | proof of S037; one file, `QPCP/Proofs/S037.lean`; not a statement |
   | #306 | 6789754731 | 31513765 | 2026-12-04T10:10:07Z | proof of S043; one file, `QPCP/Proofs/S043.lean`; not a statement |
   | #307 | 6789758105 | 31513765 | 2026-12-04T10:10:20Z | proof of S055; one file, `QPCP/Proofs/S055.lean`; not a statement |
   | #308 | 6790075603 | 31513765 | 2026-12-04T10:28:58Z | proof of S047; one file, `QPCP/Proofs/S047.lean`; not a statement |
   | #309 | 6790079242 | 31513765 | 2026-12-04T10:29:11Z | proof of S048; one file, `QPCP/Proofs/S048.lean`; not a statement |
   | #310 | 6790082917 | 31513765 | 2026-12-04T10:29:24Z | proof of S101; one file, `QPCP/Proofs/S101.lean`; not a statement |
   | #311 | 6790251559 | 31513765 | 2026-12-04T10:39:50Z | proof of S057; one file, `QPCP/Proofs/S057.lean`; not a statement |
   | #312 | 6806478503 | 40625465 | 2026-12-05T04:10:12Z | maintainer pull request; not an attempt (§1) |
   | #313 | 6808147347 | 40625465 | 2026-12-05T07:07:51Z | maintainer pull request; not an attempt (§1) |
   | #314 | 6809306361 | 40625465 | 2026-12-05T08:56:43Z | maintainer pull request; not an attempt (§1) |

3. **The `proposal` label** is on no item, and no `labeled` or `unlabeled` event names it.
4. **Issue events.** 1,319 events, 2026-11-23T23:57:23Z to 2026-12-05T07:31:02Z; none
   from 07:31:02Z to the read, so none in 10:52:40Z–11:00:00Z. Five `renamed` events
   (#312, #218, #169, #121, #129), none to or from a proposal-like title. Issues #180
   and #226 and pull requests #313 and #314 have no event in the listing (an opening is
   not returned as an issue event).
5. **Pull request file listings.** All 167 pull requests, 908 file entries, each listing
   matching the pull request's `changed_files`; none failed. The only path under
   `QPCP/Lemmas/` is `QPCP/Lemmas/.gitkeep`, added in #92. No path names a rehearsal.
6. **The tree at `0e68542`.** `QPCP/Lemmas/` holds only `.gitkeep`. `research/` holds
   `checks/product-states-2-C1.md`, `checks/product-states-2-C3.md`,
   `map/product-states.md` and `notes/N1.md`: calibration checks and research notes,
   none a statement or a rehearsal draft, none with a `PLAIN:` or `PROGRAM:` line.
   `admissions/` holds the `S<N>.md` records of maintainer-admitted steps (section 10).
7. **Comments and reviews.** 325 issue comments (the maintainer's account 132,
   `github-actions[bot]` 109, `vincent97198` 82, `ApoorvaKatragadda` 1, `LikC1606`
   (176368005) 1), 0 review comments, and 1 review (#156, the maintainer's account).
   The only comment created since the earlier scan (2026-12-05T08:17:30Z) is the
   amendment itself, 7436767460, at 10:52:40Z; none was created at or after the
   instant before the read. No comment from another account has been edited
   (`updated_at` equals `created_at`). Every comment not from the maintainer's account,
   and the bodies of the 57 items other accounts opened, were tested against
   `PLAIN:`, `PROGRAM:`, `QPCP.Lemma`, `QPCP.Lemmas.`, `def L<digits>`,
   `QPCP/Lemmas/L<digits>` and a line starting `Proposal`: no match.
8. **Search API** (supporting only; it depends on GitHub's index). `PLAIN in:body,comments`
   33 hits, `PROGRAM in:body,comments` 24, `"QPCP/Lemmas"` 10, `rehearsal` 8,
   `Proposal in:title` 5, `label:proposal` 0; every hit is an item the maintainer's
   account opened.

**Limits.**
- Private work and drafts never on GitHub are not visible (H1).
- Deleted or transferred items, and complete event history, are not established (H3).
- Only each pull request's final file listing was read. Earlier heads of the eight
  force-pushed pull requests and branch contents outside a listing were not (H4).
- Comments are read as they stand; earlier versions and deleted comments are not
  visible (H4).
- The pattern test is lexical: a statement written without those markers would not match.
- Bodies and comments from the maintainer's account were not pattern-tested (its
  accounts do not propose, §1). Search hits were classified by opener only: the eight
  `rehearsal` hits are #160, #168, #171, #173, #174, #176, #191 and #297, all opened by
  the maintainer's account.
- A newest-item read at 2026-12-05T11:12:16Z still returned #314 as the latest item,
  and `main` was still `0e68542`. That read is outside E2's coverage and enters nothing.
- Forks are read only through pull requests opened from them.
- Coverage ends at the reads above. Events after them are for the next register entry.

**Earlier scans.** The amendment's own day-one scan (E1) stands as dated evidence. A
read-only scan of the same kind on 2026-12-05 at 08:17:30Z–08:23:36Z (items 1–313,
against the same `main`) found nothing proposal-like; it preceded the posting and is
superseded for coverage by E2, not by any change to its results.

## 9. Corrections

| Entry | Date (UTC) | Corrects entry | Correction | Reason |
|---|---|---|---|---|

None.

## 10. Outside this route

The founding steps with records `admissions/S<N>.md` were admitted by the maintainer's
own pull requests. By amendment §1 they are outside this route, are not attempts, and
use none of the ten slots. They are not listed here: the amendment says what the register
holds (attempts, the day-one evidence and the declared inventory, §4.2–§4.9) and does not
include non-attempts, and their records are already the `admissions/S<N>.md` files that
`tests/test_admissions.py` checks.
