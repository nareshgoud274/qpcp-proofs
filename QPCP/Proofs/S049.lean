import QPCP.Statements

namespace QPCP.Proof

open scoped ComplexOrder

theorem S049 : QPCP.Statement.S049 := by
  intro q n k H
  unfold NormalizedHamiltonian.toOp
  induction H.terms with
  | nil => exact Matrix.PosSemidef.zero
  | cons t ts ih => exact t.posSemidef.add ih

end QPCP.Proof
