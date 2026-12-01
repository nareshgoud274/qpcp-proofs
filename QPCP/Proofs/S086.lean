import QPCP.Statements

namespace QPCP.Proof

theorem S086 : QPCP.Statement.S086 := by
  intro q n S f hf
  classical
  let localCost (u : QSubConfig q S) : ℝ :=
    if h : ∃ z : QConfig q n, qrestrict S z = u then f (Classical.choose h) else 0
  refine ⟨Matrix.diagonal fun u => (localCost u : ℂ), fun x y => ⟨?_, ?_⟩⟩
  · intro hoff
    by_cases hxy : x = y
    · subst y
      rw [Matrix.diagonal_apply_eq, Matrix.diagonal_apply_eq]
      have hlocal : localCost (qrestrict S x) = f x := by
        have hexists : ∃ z : QConfig q n, qrestrict S z = qrestrict S x := ⟨x, rfl⟩
        refine (dite_eq_left hexists).trans ?_
        exact hf _ _ (Classical.choose_spec hexists)
      exact congrArg Complex.ofReal hlocal.symm
    · have hrestrict : qrestrict S x ≠ qrestrict S y := by
        intro heq
        apply hxy
        funext i
        by_cases hi : i ∈ S
        · exact congrFun heq ⟨i, hi⟩
        · exact hoff i hi
      rw [Matrix.diagonal_apply_ne _ hxy, Matrix.diagonal_apply_ne _ hrestrict]
  · intro hoff
    exact Matrix.diagonal_apply_ne _ (fun e => hoff (fun i _ => congrFun e i))

end QPCP.Proof
