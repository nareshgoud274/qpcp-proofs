import QPCP.Statements

namespace QPCP.Proof

open scoped ComplexOrder

theorem S108 : QPCP.Statement.S108 := by
  intro ι _ _ A B P K C Δ hA hA_le hB hB_le hP hcompare hpenalty hC hΔ
  let Q := 1 - P
  let t := Real.sqrt C
  let s := t + 1
  let d := 2 * t + 1
  have ht : 0 ≤ t := Real.sqrt_nonneg _
  have ht_sq : t ^ 2 = C := Real.sq_sqrt hC
  have hs : 0 ≤ s := by dsimp [s]; linarith only [ht]
  have hd : 0 < d := by dsimp [d]; linarith only [ht]
  have hQstar : Q.conjTranspose = Q := hP.one_sub.isSelfAdjoint.star_eq
  have hQsq : Q * Q = Q := hP.one_sub.isIdempotentElem
  have hcompl : 1 - Q = P := by dsimp [Q]; abel
  have scale {M : Matrix ι ι ℂ} (hM : M.PosSemidef) (r : ℝ) (hr : 0 ≤ r) :
      ((r : ℂ) • M).PosSemidef :=
    hM.smul (Complex.zero_le_real.mpr hr)
  have compress {M : Matrix ι ι ℂ} (hM : (1 - M).PosSemidef) :
      (Q - Q * M * Q).PosSemidef := by
    simpa only [hQstar, mul_sub, sub_mul, mul_one, hQsq] using
      hM.conjTranspose_mul_mul_same Q
  have hsubspace :
      ((C : ℂ) • ((1 - Q) * B * (1 - Q)) - (1 - Q) * A * (1 - Q)).PosSemidef := by
    simpa only [hcompl] using hcompare
  -- These two quadratic forms supply the cross terms in the comparison.
  let U := (1 : Matrix ι ι ℂ) - ((2 * s : ℝ) : ℂ) • Q
  let V := (t : ℂ) • (1 : Matrix ι ι ℂ) + (s : ℂ) • Q
  have hU : U.conjTranspose = U := by simp [U, hQstar]
  have hV : V.conjTranspose = V := by simp [V, hQstar]
  have hgramA : (U * A * U).PosSemidef := by
    simpa only [hU] using hA.conjTranspose_mul_mul_same U
  have hgramB : (V * B * V).PosSemidef := by
    simpa only [hV] using hB.conjTranspose_mul_mul_same V
  have certificate := (((hgramA.add (scale hgramB (2 * t) (by positivity))).add
      (scale hsubspace (2 * s) (by positivity))).add
      (scale (compress hA_le) (2 * s * d) (by positivity))).add
      (scale (compress hB_le) (2 * t * s * d) (by positivity))
  let bound := ((2 * C : ℝ) : ℂ) • B + ((2 * s ^ 2 : ℝ) : ℂ) • Q - A
  have hweighted : ((d : ℂ) • bound).PosSemidef := by
    have hCcast : (C : ℂ) = (t : ℂ) ^ 2 := by rw [← Complex.ofReal_pow, ht_sq]
    convert certificate using 1
    simp only [bound, U, V, Matrix.add_mul, Matrix.mul_add, Matrix.sub_mul, Matrix.mul_sub,
      Matrix.smul_mul, Matrix.mul_smul, Matrix.one_mul, Matrix.mul_one]
    apply Matrix.ext
    intro i j
    simp only [Matrix.add_apply, Matrix.sub_apply, Matrix.smul_apply, smul_eq_mul]
    dsimp only [s, d]
    push_cast
    rw [hCcast]
    ring
  -- Removing the positive factor d works also at C = 0.
  have hbound : bound.PosSemidef := by
    simpa only [smul_smul, ← Complex.ofReal_mul, inv_mul_cancel₀ hd.ne', Complex.ofReal_one,
      one_smul] using scale hweighted d⁻¹ (inv_nonneg.mpr hd.le)
  let weight := 2 * s ^ 2 / Δ
  have hw : 0 ≤ weight := by dsimp [weight]; positivity
  have hcancel : (weight : ℂ) * (Δ : ℂ) = ((2 * s ^ 2 : ℝ) : ℂ) := by
    rw [← Complex.ofReal_mul]
    exact congrArg Complex.ofReal (div_mul_cancel₀ _ hΔ.ne')
  change (K - (Δ : ℂ) • Q).PosSemidef at hpenalty
  change (((2 * C : ℝ) : ℂ) • B + (weight : ℂ) • K - A).PosSemidef
  convert hbound.add (scale hpenalty weight hw) using 1
  simp only [bound, smul_sub, smul_smul, hcancel]
  abel

end QPCP.Proof
