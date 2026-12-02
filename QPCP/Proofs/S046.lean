import QPCP.Statements

namespace QPCP.Proof

theorem S046 : QPCP.Statement.S046 := by
  intro q n S A B ⟨a, ha⟩ ⟨b, hb⟩
  refine ⟨a + b, fun x y => ⟨fun h => ?_, fun h => ?_⟩⟩
  · simp only [Matrix.add_apply, (ha x y).1 h, (hb x y).1 h]
  · simp [(ha x y).2 h, (hb x y).2 h]

end QPCP.Proof
