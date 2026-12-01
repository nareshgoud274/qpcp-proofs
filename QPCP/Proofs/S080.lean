import QPCP.Statements

namespace QPCP.Proof

theorem S080 : QPCP.Statement.S080 := by
  intro q n S c A ⟨a, ha⟩
  refine ⟨c • a, fun x y => ⟨fun h => ?_, fun h => ?_⟩⟩
  · simp [(ha x y).1 h]
  · simp [(ha x y).2 h]

end QPCP.Proof
