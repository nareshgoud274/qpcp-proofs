import QPCP.Statements

namespace QPCP.Proof

theorem S045 : QPCP.Statement.S045 := by
  intro q n S T A hsubset ⟨a, ha⟩
  classical
  let smaller (u : QSubConfig q T) : QSubConfig q S :=
    fun i => u ⟨i.val, hsubset i.property⟩
  let agrees (u v : QSubConfig q T) : Prop :=
    ∀ i : {i : Fin n // i ∈ T}, i.val ∉ S → u i = v i
  let lifted : Matrix (QSubConfig q T) (QSubConfig q T) ℂ :=
    fun u v => if agrees u v then a (smaller u) (smaller v) else 0
  refine ⟨lifted, fun x y => ⟨?_, ?_⟩⟩
  · intro hT
    by_cases h : agrees (qrestrict T x) (qrestrict T y)
    · have hS : QAgreeOff S x y := by
        intro i hiS
        by_cases hiT : i ∈ T
        · exact h ⟨i, hiT⟩ hiS
        · exact hT i hiT
      refine ((ha x y).1 hS).trans ?_
      symm
      exact ite_eq_left h
    · have hS : ¬ QAgreeOff S x y := by
        intro hoff
        exact h fun i hi => hoff i.val hi
      refine ((ha x y).2 hS).trans ?_
      symm
      exact ite_eq_right h
  · intro hT
    exact (ha x y).2 fun hS => hT fun i hi => hS i (fun hiS => hi (hsubset hiS))

end QPCP.Proof
