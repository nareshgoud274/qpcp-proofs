import QPCP.Statements

namespace QPCP.Proof

open scoped ComplexOrder

theorem S109 : QPCP.Statement.S109 := by
  intro ι _ _ P B T η hP hB hB_le hT _ hPP hPQ hQQ hη
  let Q := 1 - P
  have hPstar : P.conjTranspose = P := hP.isSelfAdjoint.star_eq
  have hQstar : Q.conjTranspose = Q := hP.one_sub.isSelfAdjoint.star_eq
  have hQsq : Q * Q = Q := hP.one_sub.isIdempotentElem
  have hsum : P + Q = 1 := by dsimp [Q]; abel
  have hcompl : 1 - Q = P := by dsimp [Q]; abel
  change P * T B * Q = 0 at hPQ
  change (Q - Q * T B * Q).PosSemidef at hQQ
  have hQP : Q * T B * P = 0 := by
    have hadj := congrArg Matrix.conjTranspose hPQ
    simpa only [Matrix.conjTranspose_mul, hPstar, hQstar, (hT B hB).isHermitian.eq,
      Matrix.conjTranspose_zero, Matrix.mul_assoc] using hadj
  have hblocks : T B = P * B * P + Q * T B * Q := by
    calc
      T B = (P + Q) * T B * (P + Q) := by rw [hsum, one_mul, mul_one]
      _ = P * B * P + Q * T B * Q := by
        simp only [add_mul, mul_add, hPP, hPQ, hQP, add_zero, zero_add]
  have hcap : (Q - Q * B * Q).PosSemidef := by
    simpa only [hQstar, mul_sub, sub_mul, mul_one, hQsq] using
      hB_le.conjTranspose_mul_mul_same Q
  -- Completing the square controls the off-diagonal part of B.
  let X := (η : ℂ) • (1 : Matrix ι ι ℂ) + Q
  have hX : X.conjTranspose = X := by simp [X, hQstar]
  have hgram : (X * B * X).PosSemidef := by
    simpa only [hX] using hB.conjTranspose_mul_mul_same X
  have hweighted := hgram.smul (Complex.zero_le_real.mpr (inv_nonneg.mpr hη.le))
  have hcap' := hcap.smul (Complex.zero_le_real.mpr (show 0 ≤ 1 + η⁻¹ by positivity))
  change (((1 + η : ℝ) : ℂ) • B + ((2 + η⁻¹ : ℝ) : ℂ) • Q - T B).PosSemidef
  rw [hblocks, ← hcompl]
  convert (hweighted.add hcap').add hQQ using 1
  simp only [X, Matrix.add_mul, Matrix.mul_add, Matrix.sub_mul, Matrix.mul_sub,
    Matrix.smul_mul, Matrix.mul_smul, Matrix.one_mul, Matrix.mul_one]
  apply Matrix.ext
  intro i j
  simp only [Matrix.add_apply, Matrix.sub_apply, Matrix.smul_apply, smul_eq_mul]
  push_cast
  have hηc : (η : ℂ) ≠ 0 := Complex.ofReal_ne_zero.mpr hη.ne'
  field_simp [hηc]
  ring

end QPCP.Proof
