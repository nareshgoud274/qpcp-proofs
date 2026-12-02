import QPCP.Statements

namespace QPCP.Proof

theorem S036 : QPCP.Statement.S036 := by
  intro ι _ A ψ hψ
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
  have hbounded : BddBelow (energyOn A '' {φ | IsStateOn φ}) := by
    refine ⟨-(∑ x, ∑ y, ‖A x y‖), ?_⟩
    rintro _ ⟨φ, hφ, rfl⟩
    have hdot : ‖dotProduct (star φ) (A.mulVec φ)‖ ≤ ∑ x, ∑ y, ‖A x y‖ := by
      simp only [dotProduct, Matrix.mulVec, Pi.star_apply]
      refine (norm_sum_le _ _).trans (Finset.sum_le_sum fun x _ => ?_)
      rw [norm_mul, norm_star]
      calc
        ‖φ x‖ * ‖∑ y, A x y * φ y‖ ≤ 1 * ‖∑ y, A x y * φ y‖ :=
          mul_le_mul_of_nonneg_right (hnorm φ hφ x) (norm_nonneg _)
        _ = ‖∑ y, A x y * φ y‖ := one_mul _
        _ ≤ ∑ y, ‖A x y * φ y‖ := norm_sum_le _ _
        _ ≤ ∑ y, ‖A x y‖ := Finset.sum_le_sum fun y _ => by
          rw [norm_mul]
          exact mul_le_of_le_one_right (norm_nonneg _) (hnorm φ hφ y)
    have hre : -energyOn A φ ≤ ‖dotProduct (star φ) (A.mulVec φ)‖ :=
      (neg_le_abs _).trans (Complex.abs_re_le_norm _)
    linarith only [hdot, hre]
  exact csInf_le hbounded ⟨ψ, hψ, rfl⟩

end QPCP.Proof
