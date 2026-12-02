import QPCP.Statements

namespace QPCP.Proof

open scoped ComplexOrder

theorem S040 : QPCP.Statement.S040 := by
  intro ι _ _ A ψ hA hψ
  have hnonneg : 0 ≤ energyOn (1 - A) ψ :=
    (Complex.nonneg_iff.mp (hA.dotProduct_mulVec_nonneg ψ)).1
  unfold IsStateOn at hψ
  have henergy : energyOn (1 - A) ψ = 1 - energyOn A ψ := by
    simp only [energyOn, Matrix.sub_mulVec, Matrix.one_mulVec, dotProduct_sub,
      Complex.sub_re, hψ, Complex.one_re]
  rw [henergy] at hnonneg
  exact sub_nonneg.mp hnonneg

end QPCP.Proof
