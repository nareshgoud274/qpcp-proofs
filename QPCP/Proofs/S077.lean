import QPCP.Statements

namespace QPCP.Proof

theorem S077 : QPCP.Statement.S077 := by
  intro ι κ _ _ e A
  have hdot (u v : ι → ℂ) :
      dotProduct (star (u ∘ e)) (v ∘ e) = dotProduct (star u) v :=
    comp_equiv_dotProduct_comp_equiv (star u) v e
  have hstate (ψ : ι → ℂ) : IsStateOn (ψ ∘ e) ↔ IsStateOn ψ := by
    unfold IsStateOn
    rw [hdot]
  have henergy (ψ : ι → ℂ) : energyOn (A.submatrix e e) (ψ ∘ e) = energyOn A ψ := by
    have hvec : (ψ ∘ e) ∘ e.symm = ψ := by
      funext i
      simp
    unfold energyOn
    rw [Matrix.submatrix_mulVec_equiv, hvec, hdot]
  unfold groundEnergyOn
  apply congrArg sInf
  ext t
  constructor
  · rintro ⟨φ, hφ, rfl⟩
    have hback : (φ ∘ e.symm) ∘ e = φ := by
      funext j
      simp
    refine ⟨φ ∘ e.symm, (hstate _).mp ?_, ?_⟩
    · rw [hback]
      exact hφ
    · simpa only [hback] using (henergy (φ ∘ e.symm)).symm
  · rintro ⟨ψ, hψ, rfl⟩
    exact ⟨ψ ∘ e, (hstate ψ).mpr hψ, henergy ψ⟩

end QPCP.Proof
