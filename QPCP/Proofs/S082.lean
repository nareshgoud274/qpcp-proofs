import QPCP.Statements

namespace QPCP.Proof

theorem S082 : QPCP.Statement.S082 := by
  intro q n
  refine ⟨1, fun x y => ⟨fun h => ?_, fun h => ?_⟩⟩
  · have hxy : x = y := funext fun i => h i (Finset.notMem_empty i)
    subst y
    simp
  · have hxy : x ≠ y := fun e => h (fun i _ => e ▸ rfl)
    exact Matrix.one_apply_ne hxy

end QPCP.Proof
