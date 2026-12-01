import QPCP.Statements

namespace QPCP.Proof

theorem S067 : QPCP.Statement.S067 := by
  intro ι _ A ψ
  simp only [energyOn, Matrix.mulVec_conjTranspose, Matrix.dotProduct_star, star_star,
    ← Matrix.dotProduct_mulVec, Complex.star_def, Complex.conj_re]

end QPCP.Proof
