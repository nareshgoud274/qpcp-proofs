#!/usr/bin/env python3
"""Negatives for the symmetric export (#99), each of which must be REJECTED.

    forge_99.py <kind> <ident> <honest.ndjson> <reference.ndjson>[,<more>...] <out-dir>

Since #99 the candidate is exported for its target AND the fixed names (the permitted axioms, the
Quot declarations and Not), as the reference always was. These cases show that the extra names give
no way around the checks that remain (REVIEW-SKIP-RULE-99, part B):
  - an export of the fixed names alone (a real leanexport: main's reference itself) has no target;
  - the target as an axiom, renamed, or with universe parameters;
  - a fixed declaration altered (Not's value, Quot.lift's type, Classical.choice's type);
  - a reference made by another Lean version, and a reference missing a fixed declaration;
  - the candidate missing a fixed declaration (`Not`);
  - the target redefined as the other kind (a proof's theorem as a definition, a lemma's
    definition as a theorem), with the same name, type and value;
  - a line longer than the reader's limit.
Prints one line per file: its name, a tab, then either the reason verify_export.py must give, or
"REF:" and the reason, for a case that replaces the reference instead of the candidate.
"""

import importlib.util
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("forge_exports", HERE / "forge_exports.py")
fx = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(fx)


def forge(kind, ident, honest, reference, out):
    rows = fx.load(honest)
    nm = fx.names(rows)
    have = fx.decls(rows, nm)
    out.mkdir(parents=True, exist_ok=True)
    target = {"proof": f"QPCP.Proof.{ident}", "refutation": f"QPCP.Refutation.{ident}",
              "lemma": f"QPCP.Lemma.{ident}"}[kind]
    written = []

    def emit(name, f, expect, ref=False):
        fx.dump(f, out / f"{name}.ndjson")
        written.append((name, ("REF:" if ref else "") + expect))

    refs = [r for r in reference.split(",") if r]
    ref_rows = [fx.load(r) for r in refs]
    # A real export of the fixed names: a reference file that declares `Not` and, for a proof or a
    # refutation, the statement too (main's statement export, or a lemma's own export, which since
    # #99 carries the fixed names), so that only the target is absent from it.
    stmt = None if kind == "lemma" else (f"QPCP.Statement.{ident}" if ident.startswith("S") else f"QPCP.Lemma.{ident}")
    with_not = [rr for rr in ref_rows if "Not" in fx.decls(rr, fx.names(rr))]
    fixed_ref = next((rr for rr in with_not if stmt is None or stmt in fx.decls(rr, fx.names(rr))), with_not[0])

    # 1. Only the fixed names (and main's statement for a proof): a real export with exit 0, no target.
    emit("fixed_only_real_export", fx.copy(fixed_ref), f"`{target}` is missing")

    # 2. The target declared as an axiom of its own type.
    f = fx.copy(rows)
    i, k = have[target]
    f[i] = {"axiom": {"isUnsafe": False, "levelParams": [], "name": f[i][k]["name"], "type": f[i][k]["type"]}}
    emit("target_as_axiom", f, f"declares the axiom `{target}`")

    # 3. The target renamed: its last name component changes.
    f = fx.copy(rows)
    tid = f[have[target][0]][have[target][1]]["name"]
    j = next(n for n, r in enumerate(f) if r.get("in") == tid)
    f[j]["str"]["str"] = f[j]["str"]["str"] + "x"
    emit("target_renamed", f, f"`{target}` is missing")

    # 4. The target with a universe parameter.
    f = fx.copy(rows)
    i, k = have[target]
    some_name = next(r["in"] for r in f if "in" in r)
    f[i][k]["levelParams"] = [some_name]
    emit("target_universe_parameter", f, "without universe parameters")

    # 5-7. A fixed declaration altered.
    for dname, field, label in (("Not", "value", "Not_value_changed"), ("Quot.lift", "type", "Quot_lift_retyped"),
                                ("Classical.choice", "type", "Classical_choice_retyped")):
        f = fx.copy(rows)
        i, k = fx.decls(f, nm)[dname]
        f[i][k][field] = fx.earlier_expr(f, i, f[i][k][field])
        emit(label, f, f"`{dname}` differs from main's")

    # 8. A reference made by another Lean version (the candidate is honest).
    rr = fx.copy(fixed_ref)
    meta = rr[0]["meta"]
    lean = meta["lean"]
    lean["version"] = str(lean["version"]) + "-other"
    emit("reference_other_lean_version", rr, "export was made by Lean", ref=True)

    # 9. A reference missing a fixed declaration (`propext`): the completeness check refuses it.
    rr = fx.copy(fixed_ref)
    rnm = fx.names(rr)
    i, _ = fx.decls(rr, rnm)["propext"]
    del rr[i]
    emit("reference_without_propext", rr, "main has no `propext`", ref=True)

    # 10. The candidate without a fixed declaration (`Not` removed): main's reference has it.
    f = fx.copy(rows)
    i, _ = fx.decls(f, nm)["Not"]
    del f[i]
    emit("candidate_without_Not", f, "`Not` from main is missing")

    # 11. The target redefined as the other kind, same name, type and value: a proof's theorem as
    # a definition, a lemma's definition as a theorem.
    f = fx.copy(rows)
    i, k = have[target]
    d = f[i][k]
    common = {"levelParams": d["levelParams"], "name": d["name"], "type": d["type"], "all": d["all"],
              "value": d["value"]}
    if k == "thm":
        f[i] = {"def": {**common, "hints": {"regular": 1}, "safety": "safe"}}
        emit("target_redefined_as_definition", f, "is not a theorem without universe parameters")
    else:
        f[i] = {"thm": common}
        emit("target_redefined_as_theorem", f, "is not a definition without universe parameters")

    # 12. A line longer than the reader's limit (50,000,000 characters).
    (out / "line_too_long.ndjson").write_text(
        "".join(json.dumps(r, separators=(",", ":")) + "\n" for r in rows)
        + '{"in":' + str(10 ** 9) + ',"str":{"pre":0,"str":"' + "x" * 50_000_001 + '"}}\n')
    written.append(("line_too_long", "is too long"))
    return written


if __name__ == "__main__":
    if len(sys.argv) != 6 or sys.argv[1] not in ("proof", "refutation", "lemma"):
        print(__doc__)
        sys.exit(2)
    for name, expect in forge(sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], Path(sys.argv[5])):
        print(f"{name}\t{expect}")
