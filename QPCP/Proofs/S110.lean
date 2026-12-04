import QPCP.Statements

namespace QPCP.Proof

theorem S110 : QPCP.Statement.S110 := by
  let t := Real.sqrt 2 / 2
  have hs : 0 < Real.sqrt 2 := by positivity
  have hs_sq : Real.sqrt 2 ^ 2 = (2 : ℝ) := Real.sq_sqrt (by norm_num)
  have ht : 0 < t := by dsimp [t]; positivity
  have ht_sq : t ^ 2 = 1 / 2 := by dsimp [t]; nlinarith only [hs_sq]
  have hroot : Real.sqrt (1 - t ^ 2) = t := by
    rw [show 1 - t ^ 2 = t ^ 2 by linarith only [ht_sq], Real.sqrt_sq ht.le]
  have hpoint : 1 / Real.sqrt 2 = t := by
    apply (div_eq_iff hs.ne').2
    dsimp [t]
    nlinarith only [hs_sq]
  have hvalue : t / (1 + t) = Real.sqrt 2 - 1 := by
    apply (div_eq_iff (by linarith : 1 + t ≠ 0)).2
    dsimp [t]
    nlinarith only [hs_sq]
  constructor
  · intro q hq _
    rw [← hvalue]
    apply (div_le_div_iff₀ (by linarith : 0 < 1 + q) (by linarith : 0 < 1 + t)).2
    by_cases h : q ≤ t
    · calc
        min q _ * (1 + t) ≤ q * (1 + t) :=
          mul_le_mul_of_nonneg_right (min_le_left _ _) (by linarith)
        _ ≤ t * (1 + q) := by nlinarith only [h]
    · have hle : t ≤ q := le_of_lt (lt_of_not_ge h)
      have hsq_le := pow_le_pow_left₀ ht.le hle 2
      have hrad : Real.sqrt (1 - q ^ 2) ≤ t :=
        (Real.sqrt_le_left ht.le).2 (by linarith only [ht_sq, hsq_le])
      calc
        min q _ * (1 + t) ≤ t * (1 + t) :=
          mul_le_mul_of_nonneg_right ((min_le_right _ _).trans hrad) (by linarith)
        _ ≤ t * (1 + q) := mul_le_mul_of_nonneg_left (by linarith) ht.le
  · rw [hpoint, hroot, min_self, hvalue]

end QPCP.Proof
