import QPCP.Statements

namespace QPCP.Proof

theorem S063 : QPCP.Statement.S063 := by
  intro ι _ _ i
  simp [IsStateOn, dotProduct, Pi.single_apply]

end QPCP.Proof
