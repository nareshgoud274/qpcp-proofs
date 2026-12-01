import QPCP.Statements

namespace QPCP.Proof

open scoped ComplexOrder

theorem S041 : QPCP.Statement.S041 := by
  intro ι _ A hA
  unfold groundEnergyOn
  apply Real.sInf_nonneg
  rintro _ ⟨ψ, _, rfl⟩
  exact (Complex.nonneg_iff.mp (hA.dotProduct_mulVec_nonneg ψ)).1

end QPCP.Proof
