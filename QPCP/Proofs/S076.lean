import QPCP.Statements

namespace QPCP.Proof

theorem S076 : QPCP.Statement.S076 := by
  intro ι κ _ _ e A ψ
  have hvec : (ψ ∘ e) ∘ e.symm = ψ := by
    funext i
    simp
  unfold energyOn
  rw [Matrix.submatrix_mulVec_equiv, hvec]
  exact congrArg Complex.re (comp_equiv_dotProduct_comp_equiv (star ψ) (A.mulVec ψ) e)

end QPCP.Proof
