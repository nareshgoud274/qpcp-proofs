import QPCP.Statements

namespace QPCP.Proof

open scoped ComplexOrder

theorem S050 : QPCP.Statement.S050 := by
  intro q n k H
  unfold NormalizedHamiltonian.numTerms NormalizedHamiltonian.toOp
  induction H.terms with
  | nil =>
    simpa using (Matrix.PosSemidef.zero : (0 : QOp q n).PosSemidef)
  | cons t tail ih =>
    simp only [List.length_cons, Nat.cast_add, Nat.cast_one, add_smul, one_smul,
      List.map_cons, List.sum_cons]
    rw [add_comm ((tail.length : ℂ) • (1 : QOp q n)) 1, add_sub_add_comm]
    exact t.le_one.add ih

end QPCP.Proof
