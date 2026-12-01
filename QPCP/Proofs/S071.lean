import QPCP.Statements

namespace QPCP.Proof

open scoped Pointwise

theorem S071 : QPCP.Statement.S071 := by
  intro ι _ c A hc
  have hscale : energyOn ((c : ℂ) • A) = (fun ψ => c • energyOn A ψ) := by
    funext ψ
    change energyOn ((c : ℂ) • A) ψ = c * energyOn A ψ
    simp [energyOn, Matrix.smul_mulVec, dotProduct_smul]
  have himage : energyOn ((c : ℂ) • A) '' {ψ | IsStateOn ψ} =
      c • (energyOn A '' {ψ | IsStateOn ψ}) := by
    change _ = (fun e : ℝ => c • e) '' (energyOn A '' _)
    rw [Set.image_image, hscale]
  unfold groundEnergyOn
  rw [himage]
  exact Real.sInf_smul_of_nonneg hc _

end QPCP.Proof
