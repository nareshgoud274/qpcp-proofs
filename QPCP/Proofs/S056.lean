import QPCP.Statements

namespace QPCP.Proof

theorem S056 : QPCP.Statement.S056 := by
  intro q n k H hcount
  have hterms : H.terms = [] := by
    simpa [NormalizedHamiltonian.numTerms] using hcount
  have hop : H.toOp = 0 := by
    simp [NormalizedHamiltonian.toOp, hterms]
  rw [hop]
  unfold groundEnergyOn
  have hzero : ∀ e ∈ energyOn (0 : QOp q n) '' {ψ | IsStateOn ψ}, e = 0 := by
    rintro _ ⟨ψ, _, rfl⟩
    simp [energyOn]
  exact le_antisymm (Real.sInf_nonpos fun e he => (hzero e he).le)
    (Real.sInf_nonneg fun e he => (hzero e he).ge)

end QPCP.Proof
