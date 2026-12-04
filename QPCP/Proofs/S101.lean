import QPCP.Statements
import QPCP.Proofs.S034
import QPCP.Proofs.S039
import QPCP.Proofs.S041
import QPCP.Proofs.S042
import QPCP.Proofs.S072

namespace QPCP.Proof

open scoped ComplexOrder MatrixOrder Matrix.Norms.L2Operator

theorem S101 : QPCP.Statement.S101 := by
  intro ι _ _ A B hA hB hzero
  classical
  let C := A + B
  have hC : C.PosSemidef := hA.add hB
  change groundEnergyOn C = 0 at hzero
  -- Strict positivity would place a positive multiple of the identity below C.
  have hnot : ¬ C.PosDef := by
    intro hdef
    obtain ⟨r, hr, hle⟩ := (CFC.exists_pos_algebraMap_le_iff C hC.isHermitian).2
      (fun _ hx => hdef.isStrictlyPositive.spectrum_pos hx)
    have hcast : algebraMap ℝ (Matrix ι ι ℂ) r = (r : ℂ) • (1 : Matrix ι ι ℂ) := by
      rw [IsScalarTower.algebraMap_apply ℝ ℂ (Matrix ι ι ℂ), Algebra.algebraMap_eq_smul_one,
        Complex.coe_algebraMap]
    rw [hcast] at hle
    have hfloor := S042 ι ((r : ℂ) • 1) C (Matrix.le_iff.mp hle)
    have hshift : groundEnergyOn ((r : ℂ) • (1 : Matrix ι ι ℂ)) =
        groundEnergyOn (0 : Matrix ι ι ℂ) + r := by
      simpa only [zero_add] using S072 ι r (0 : Matrix ι ι ℂ)
    rw [hshift, hzero] at hfloor
    linarith only [hfloor, hr, S041 ι (0 : Matrix ι ι ℂ) Matrix.PosSemidef.zero]
  obtain ⟨i, hi⟩ : ∃ i, hC.isHermitian.eigenvalues i = 0 := by
    by_contra h
    apply hnot
    apply hC.isHermitian.posDef_iff_eigenvalues_pos.mpr
    intro i
    exact lt_of_le_of_ne (hC.eigenvalues_nonneg i) (fun e => h ⟨i, e.symm⟩)
  let v := hC.isHermitian.eigenvectorBasis i
  have hstate : IsStateOn v.ofLp := by
    unfold IsStateOn
    rw [dotProduct_comm, ← EuclideanSpace.inner_eq_star_dotProduct v v]
    exact inner_self_eq_one_of_norm_eq_one (hC.isHermitian.eigenvectorBasis.norm_eq_one i)
  have he : energyOn C v.ofLp = 0 := (hC.isHermitian.eigenvalues_eq i).symm.trans hi
  have hadd := (S034 ι A B v.ofLp).symm.trans he
  have ha := S039 ι A v.ofLp hA
  have hb := S039 ι B v.ofLp hB
  exact ⟨v.ofLp, hstate, by linarith only [ha, hb, hadd], by linarith only [ha, hb, hadd]⟩

end QPCP.Proof
