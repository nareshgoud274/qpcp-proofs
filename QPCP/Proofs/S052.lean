import QPCP.Statements

namespace QPCP.Proof

open scoped ComplexOrder

theorem S052 : QPCP.Statement.S052 := by
  intro q n k H
  have hpos : (((H.numTerms : ℂ)) • (1 : QOp q n) - H.toOp).PosSemidef := by
    unfold NormalizedHamiltonian.numTerms NormalizedHamiltonian.toOp
    induction H.terms with
    | nil =>
      simpa using (Matrix.PosSemidef.zero : (0 : QOp q n).PosSemidef)
    | cons t tail ih =>
      simp only [List.length_cons, Nat.cast_add, Nat.cast_one, add_smul, one_smul,
        List.map_cons, List.sum_cons]
      rw [add_comm ((tail.length : ℂ) • (1 : QOp q n)) 1, add_sub_add_comm]
      exact t.le_one.add ih
  let energies := energyOn H.toOp '' {ψ | IsStateOn ψ}
  have hupper : ∀ e ∈ energies, e ≤ (H.numTerms : ℝ) := by
    rintro _ ⟨ψ, hψ, rfl⟩
    have hnonneg : 0 ≤ energyOn ((H.numTerms : ℂ) • 1 - H.toOp) ψ :=
      (Complex.nonneg_iff.mp (hpos.dotProduct_mulVec_nonneg ψ)).1
    change dotProduct (star ψ) ψ = 1 at hψ
    have hsub : energyOn ((H.numTerms : ℂ) • 1 - H.toOp) ψ =
        (H.numTerms : ℝ) - energyOn H.toOp ψ := by
      simp only [energyOn, Matrix.sub_mulVec, Matrix.smul_mulVec, Matrix.one_mulVec,
        dotProduct_sub, dotProduct_smul, hψ, smul_eq_mul, mul_one, Complex.sub_re,
        Complex.natCast_re]
    rw [hsub] at hnonneg
    exact sub_nonneg.mp hnonneg
  have hm : 0 ≤ (H.numTerms : ℝ) := by positivity
  change sInf energies ≤ (H.numTerms : ℝ)
  by_cases hbelow : BddBelow energies
  · obtain hempty | ⟨e, he⟩ := energies.eq_empty_or_nonempty
    · rwa [hempty, Real.sInf_empty]
    · exact (csInf_le hbelow he).trans (hupper e he)
  · rwa [Real.sInf_of_not_bddBelow hbelow]

end QPCP.Proof
