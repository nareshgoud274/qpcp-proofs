import QPCP.Statements

namespace QPCP.Proof

open Matrix QPCP

theorem S061 : QPCP.Statement.S061 := by
  intro ι _ c A ψ
  simp [energyOn, Matrix.smul_mulVec, dotProduct_smul]

end QPCP.Proof
