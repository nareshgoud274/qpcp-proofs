import QPCP.Statements

namespace QPCP.Proof

theorem S072 : QPCP.Statement.S072 := by
  intro ι _ _ _ c A
  classical
  have hnorm (φ : ι → ℂ) (hφ : IsStateOn φ) (x : ι) : ‖φ x‖ ≤ 1 := by
    have hsumComplex : (∑ y, ((‖φ y‖ ^ 2 : ℝ) : ℂ)) = 1 := by
      unfold IsStateOn at hφ
      rw [← hφ]
      simp only [dotProduct, Pi.star_apply]
      refine Finset.sum_congr rfl fun y _ => ?_
      rw [Complex.ofReal_pow, ← Complex.conj_mul']
      rfl
    have hsum : (∑ y, ‖φ y‖ ^ 2) = 1 := by exact_mod_cast hsumComplex
    have hsingle := Finset.single_le_sum (f := fun y => ‖φ y‖ ^ 2)
      (fun y _ => sq_nonneg ‖φ y‖) (Finset.mem_univ x)
    rw [hsum] at hsingle
    nlinarith [norm_nonneg (φ x)]
  have hbounded (M : Matrix ι ι ℂ) : BddBelow (energyOn M '' {φ | IsStateOn φ}) := by
    refine ⟨-(∑ x, ∑ y, ‖M x y‖), ?_⟩
    rintro _ ⟨φ, hφ, rfl⟩
    have hdot : ‖dotProduct (star φ) (M.mulVec φ)‖ ≤ ∑ x, ∑ y, ‖M x y‖ := by
      simp only [dotProduct, Matrix.mulVec, Pi.star_apply]
      refine (norm_sum_le _ _).trans (Finset.sum_le_sum fun x _ => ?_)
      rw [norm_mul, norm_star]
      calc
        ‖φ x‖ * ‖∑ y, M x y * φ y‖ ≤ 1 * ‖∑ y, M x y * φ y‖ :=
          mul_le_mul_of_nonneg_right (hnorm φ hφ x) (norm_nonneg _)
        _ = ‖∑ y, M x y * φ y‖ := one_mul _
        _ ≤ ∑ y, ‖M x y * φ y‖ := norm_sum_le _ _
        _ ≤ ∑ y, ‖M x y‖ := Finset.sum_le_sum fun y _ => by
          rw [norm_mul]
          exact mul_le_of_le_one_right (norm_nonneg _) (hnorm φ hφ y)
    have hre : -energyOn M φ ≤ ‖dotProduct (star φ) (M.mulVec φ)‖ :=
      (neg_le_abs _).trans (Complex.abs_re_le_norm _)
    linarith only [hdot, hre]
  have hnonempty : (energyOn A '' {ψ | IsStateOn ψ}).Nonempty := by
    let i : ι := Classical.choice inferInstance
    exact ⟨_, Pi.single i (1 : ℂ), by simp [IsStateOn, dotProduct, Pi.single_apply], rfl⟩
  have hshift (ψ : ι → ℂ) (hψ : IsStateOn ψ) :
      energyOn (A + (c : ℂ) • 1) ψ = energyOn A ψ + c := by
    unfold IsStateOn at hψ
    simp only [energyOn, Matrix.add_mulVec, Matrix.smul_mulVec, Matrix.one_mulVec,
      dotProduct_add, dotProduct_smul, hψ, smul_eq_mul, mul_one, Complex.add_re,
      Complex.ofReal_re]
  have himage : energyOn (A + (c : ℂ) • 1) '' {ψ | IsStateOn ψ} =
      (fun e : ℝ => e + c) '' (energyOn A '' {ψ | IsStateOn ψ}) := by
    ext e
    constructor
    · rintro ⟨ψ, hψ, rfl⟩
      exact ⟨_, ⟨ψ, hψ, rfl⟩, (hshift ψ hψ).symm⟩
    · rintro ⟨_, ⟨ψ, hψ, rfl⟩, rfl⟩
      exact ⟨ψ, hψ, hshift ψ hψ⟩
  unfold groundEnergyOn
  rw [himage]
  exact ((OrderIso.addRight c).map_csInf' hnonempty (hbounded A)).symm

end QPCP.Proof
