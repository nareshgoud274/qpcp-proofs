import QPCP.Statements

namespace QPCP.Proof

open scoped ComplexOrder

theorem S090 : QPCP.Statement.S090 := by
  intro q n k H t hq ht
  let energies := energyOn H.toOp '' {ψ | IsStateOn ψ}
  have hpos : H.toOp.PosSemidef := by
    unfold NormalizedHamiltonian.toOp
    induction H.terms with
    | nil => exact Matrix.PosSemidef.zero
    | cons a tail ih => exact a.posSemidef.add ih
  have hbound : BddBelow energies := by
    refine ⟨0, ?_⟩
    rintro _ ⟨ψ, _, rfl⟩
    exact (Complex.nonneg_iff.mp (hpos.dotProduct_mulVec_nonneg ψ)).1
  have hnonempty : energies.Nonempty := by
    let x : QConfig q n := fun _ => ⟨0, hq⟩
    exact ⟨_, Pi.single x (1 : ℂ), by simp [IsStateOn, dotProduct, Pi.single_apply], rfl⟩
  have hshift (ψ : QConfig q n → ℂ) (hψ : IsStateOn ψ) :
      energyOn (1 + H.toOp) ψ = energyOn H.toOp ψ + 1 := by
    unfold IsStateOn at hψ
    simp only [energyOn, Matrix.add_mulVec, Matrix.one_mulVec, dotProduct_add, Complex.add_re,
      hψ, Complex.one_re, add_comm]
  have himage : energyOn (1 + H.toOp) '' {ψ | IsStateOn ψ} =
      (fun e : ℝ => e + 1) '' energies := by
    ext e
    constructor
    · rintro ⟨ψ, hψ, rfl⟩
      exact ⟨_, ⟨ψ, hψ, rfl⟩, (hshift ψ hψ).symm⟩
    · rintro ⟨_, ⟨ψ, hψ, rfl⟩, rfl⟩
      exact ⟨ψ, hψ, hshift ψ hψ⟩
  constructor
  · change groundEnergyOn (t.op + H.toOp) = groundEnergyOn H.toOp + 1
    rw [ht]
    unfold groundEnergyOn
    rw [himage]
    exact ((OrderIso.addRight (1 : ℝ)).map_csInf' hnonempty hbound).symm
  · simp [NormalizedHamiltonian.numTerms]

end QPCP.Proof
