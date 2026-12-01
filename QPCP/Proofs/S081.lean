import QPCP.Statements

namespace QPCP.Proof

theorem S081 : QPCP.Statement.S081 := by
  intro q n S A ⟨a, ha⟩
  refine ⟨a.conjTranspose, fun x y => ⟨fun h => ?_, fun h => ?_⟩⟩
  · have hyx : QAgreeOff S y x := fun i hi => (h i hi).symm
    simp [Matrix.conjTranspose_apply, (ha y x).1 hyx]
  · have hyx : ¬ QAgreeOff S y x := fun h' => h (fun i hi => (h' i hi).symm)
    simp [Matrix.conjTranspose_apply, (ha y x).2 hyx]

end QPCP.Proof
