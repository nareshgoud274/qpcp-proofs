import QPCP.Statements
import QPCP.Proofs.S071

namespace QPCP.Proof

theorem S111 : QPCP.Statement.S111 := by
  intro ι κ _ _ _ _ _ _ m M h k J s c η a b _ hM hJ hs _ _ herr
  have hMpos : 0 < (M : ℝ) := by
    exact_mod_cast (show 0 < M by omega)
  have hden : 0 < (M : ℝ) * J := mul_pos hMpos hJ
  have hscale : groundEnergyOn (((((M : ℝ) * J)⁻¹ : ℝ) : ℂ) • ∑ j, k j) =
      groundEnergyOn (∑ j, k j) / ((M : ℝ) * J) := by
    rw [S071 κ _ _ (inv_nonneg.mpr hden.le), div_eq_mul_inv, mul_comm]
  obtain ⟨hlower, hupper⟩ := abs_le.mp herr
  simp only [hscale]
  constructor
  · intro hyes
    refine div_le_div_of_nonneg_right ?_ hden.le
    nlinarith only [hupper, mul_le_mul_of_nonneg_left hyes hs.le]
  · intro hno
    refine div_le_div_of_nonneg_right ?_ hden.le
    nlinarith only [hlower, mul_le_mul_of_nonneg_left hno hs.le]

end QPCP.Proof
