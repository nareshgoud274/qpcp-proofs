import QPCP.Statements

namespace QPCP.Proof

theorem S047 : QPCP.Statement.S047 := by
  intro q n S A B ⟨a, ha⟩ ⟨b, hb⟩
  classical
  let fill (x : QConfig q n) (u : QSubConfig q S) : QConfig q n :=
    fun i => if hi : i ∈ S then u ⟨i, hi⟩ else x i
  have hrestrict (x : QConfig q n) (u : QSubConfig q S) : qrestrict S (fill x u) = u := by
    funext i
    simp [qrestrict, fill, i.property]
  have hoff (x : QConfig q n) (u : QSubConfig q S) : QAgreeOff S x (fill x u) := by
    intro i hi
    simp [fill, hi]
  refine ⟨a * b, fun x y => ⟨?_, ?_⟩⟩
  · intro hxy
    rw [Matrix.mul_apply, Matrix.mul_apply]
    symm
    have hinj : Function.Injective (fill x) := Function.LeftInverse.injective (hrestrict x)
    refine Fintype.sum_of_injective (fill x) hinj _ _ ?_ ?_
    · intro z hz
      have hbad : ¬ QAgreeOff S x z := by
        intro hagree
        apply hz
        refine ⟨qrestrict S z, ?_⟩
        funext i
        by_cases hi : i ∈ S
        · simp [fill, qrestrict, hi]
        · simpa [fill, hi] using hagree i hi
      rw [(ha x z).2 hbad, zero_mul]
    · intro u
      have hzy : QAgreeOff S (fill x u) y := fun i hi =>
        ((hoff x u) i hi).symm.trans (hxy i hi)
      rw [(ha x (fill x u)).1 (hoff x u), (hb (fill x u) y).1 hzy, hrestrict x u]
  · intro hxy
    rw [Matrix.mul_apply]
    refine Finset.sum_eq_zero fun z _ => ?_
    by_cases hxz : QAgreeOff S x z
    · have hzy : ¬ QAgreeOff S z y := fun hz => hxy fun i hi => (hxz i hi).trans (hz i hi)
      rw [(hb z y).2 hzy, mul_zero]
    · rw [(ha x z).2 hxz, zero_mul]

end QPCP.Proof
