import QPCP.Statements

namespace QPCP.Proof

theorem S034 : QPCP.Statement.S034 := by
  intro ι _ A B ψ
  simp only [energyOn, Matrix.add_mulVec, dotProduct_add, Complex.add_re]

end QPCP.Proof
