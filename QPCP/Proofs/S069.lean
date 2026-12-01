import QPCP.Statements

namespace QPCP.Proof

theorem S069 : QPCP.Statement.S069 := by
  intro ι _ A c ψ
  simp only [energyOn, star_smul, Matrix.mulVec_smul, smul_dotProduct, dotProduct_smul,
    smul_smul]
  rw [mul_comm c (star c), Complex.star_def, ← Complex.normSq_eq_conj_mul_self, smul_eq_mul]
  simp [Complex.mul_re]

end QPCP.Proof
