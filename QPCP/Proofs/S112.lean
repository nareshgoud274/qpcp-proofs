import QPCP.Statements

namespace QPCP.Proof

open scoped ComplexOrder

theorem S112 : QPCP.Statement.S112 := by
  intro ι κ _ _ _ W Kraw B Bbar Q b α β χ _ _ _ _ _ hβ hlower hupper hpenalty
  have hphysical : ((α : ℂ) • B + (β : ℂ) • Q - (b : ℂ) • (1 : Matrix κ κ ℂ)).PosSemidef := by
    convert hupper.add hlower using 1
    abel
  have hcompressed :
      ((α : ℂ) • (W.conjTranspose * B * W) + (β : ℂ) • (W.conjTranspose * Q * W) -
        (b : ℂ) • (W.conjTranspose * W)).PosSemidef := by
    simpa only [Matrix.mul_sub, Matrix.sub_mul, Matrix.mul_add, Matrix.add_mul,
      Matrix.mul_smul, Matrix.smul_mul, Matrix.mul_one] using
      hphysical.conjTranspose_mul_mul_same W
  have hscaled :
      (((β * χ : ℝ) : ℂ) • (W.conjTranspose * Kraw * W) -
        (β : ℂ) • (W.conjTranspose * Q * W)).PosSemidef := by
    simpa only [smul_sub, smul_smul, Complex.ofReal_mul] using
      hpenalty.smul (Complex.zero_le_real.mpr hβ.le)
  convert hcompressed.add hscaled using 1
  abel

end QPCP.Proof
