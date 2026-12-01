import QPCP.Statements

namespace QPCP.Proof

open scoped ComplexOrder

theorem S051 : QPCP.Statement.S051 := by
  intro q n k H
  have hpos : H.toOp.PosSemidef := by
    unfold NormalizedHamiltonian.toOp
    induction H.terms with
    | nil => exact Matrix.PosSemidef.zero
    | cons t ts ih => exact t.posSemidef.add ih
  unfold groundEnergyOn
  apply Real.sInf_nonneg
  rintro _ ⟨ψ, _, rfl⟩
  exact (Complex.nonneg_iff.mp (hpos.dotProduct_mulVec_nonneg ψ)).1

end QPCP.Proof
