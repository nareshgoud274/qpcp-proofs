import QPCP.Statements

namespace QPCP.Proof

private theorem disjoint_product_entries {q n : ℕ} {S T : Finset (Fin n)}
    {A B : QOp q n}
    {a : Matrix (QSubConfig q S) (QSubConfig q S) ℂ}
    {b : Matrix (QSubConfig q T) (QSubConfig q T) ℂ}
    (hST : Disjoint S T)
    (ha : ∀ x y : QConfig q n,
      (QAgreeOff S x y → A x y = a (qrestrict S x) (qrestrict S y)) ∧
      (¬ QAgreeOff S x y → A x y = 0))
    (hb : ∀ x y : QConfig q n,
      (QAgreeOff T x y → B x y = b (qrestrict T x) (qrestrict T y)) ∧
      (¬ QAgreeOff T x y → B x y = 0))
    (x y : QConfig q n) :
    (QAgreeOff (S ∪ T) x y → (A * B) x y =
      a (qrestrict S x) (qrestrict S y) * b (qrestrict T x) (qrestrict T y)) ∧
    (¬ QAgreeOff (S ∪ T) x y → (A * B) x y = 0) := by
  classical
  -- A nonzero summand must use y on S and x off S.
  let m : QConfig q n := fun i => if i ∈ S then y i else x i
  have hxm : QAgreeOff S x m := fun i hi => by simp [m, hi]
  have hsingle : (A * B) x y = A x m * B m y := by
    rw [Matrix.mul_apply]
    refine Finset.sum_eq_single m ?_ (fun hm => (hm (Finset.mem_univ m)).elim)
    intro z _ hzm
    by_cases hxz : QAgreeOff S x z
    · by_cases hzy : QAgreeOff T z y
      · exfalso
        apply hzm
        funext i
        by_cases hi : i ∈ S
        · simpa [m, hi] using hzy i (Finset.disjoint_left.mp hST hi)
        · simpa [m, hi] using (hxz i hi).symm
      · rw [(hb z y).2 hzy, mul_zero]
    · rw [(ha x z).2 hxz, zero_mul]
  rw [hsingle]
  constructor
  · intro hxy
    have hmy : QAgreeOff T m y := by
      intro i hiT
      by_cases hiS : i ∈ S
      · simp [m, hiS]
      · simpa [m, hiS] using hxy i (by simp [hiS, hiT])
    have hS : qrestrict S m = qrestrict S y := by
      funext i
      simp [qrestrict, m, i.property]
    have hT : qrestrict T m = qrestrict T x := by
      funext i
      simp [qrestrict, m, Finset.disjoint_right.mp hST i.property]
    rw [(ha x m).1 hxm, (hb m y).1 hmy, hS, hT]
  · intro hxy
    have hbad : ¬ QAgreeOff T m y := by
      intro hmy
      apply hxy
      intro i hi
      exact (hxm i (fun hiS => hi (Finset.mem_union_left T hiS))).trans
        (hmy i (fun hiT => hi (Finset.mem_union_right S hiT)))
    rw [(hb m y).2 hbad, mul_zero]

theorem S048 : QPCP.Statement.S048 := by
  intro q n S T A B hST ⟨a, ha⟩ ⟨b, hb⟩
  change A * B = B * A
  apply Matrix.ext
  intro x y
  have hab := disjoint_product_entries (A := A) (B := B) hST ha hb x y
  have hba := disjoint_product_entries (A := B) (B := A) hST.symm hb ha x y
  rw [Finset.union_comm T S] at hba
  by_cases hxy : QAgreeOff (S ∪ T) x y
  · rw [hab.1 hxy, hba.1 hxy, mul_comm]
  · rw [hab.2 hxy, hba.2 hxy]

end QPCP.Proof
