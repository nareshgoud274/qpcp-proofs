import QPCP.Statements

namespace QPCP.Proof

theorem S062 : QPCP.Statement.S062 := by
  intro ι _ _ ψ hψ
  unfold IsStateOn at hψ
  simp only [energyOn, Matrix.one_mulVec, hψ, Complex.one_re]

end QPCP.Proof
