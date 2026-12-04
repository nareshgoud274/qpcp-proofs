import QPCP.Statements
import QPCP.Proofs.S036
import QPCP.Proofs.S041
import QPCP.Proofs.S063
import QPCP.Proofs.S064
import QPCP.Proofs.S072

namespace QPCP.Proof

open scoped ComplexOrder

theorem S043 : QPCP.Statement.S043 := by
  intro ι _ _ _ f
  obtain ⟨w, hw⟩ := Finite.exists_min f
  let D := Matrix.diagonal fun i => (f i : ℂ)
  let G := Matrix.diagonal fun i => ((f i - f w : ℝ) : ℂ)
  have hG : G.PosSemidef :=
    Matrix.posSemidef_diagonal_iff.mpr fun i => Complex.zero_le_real.mpr (sub_nonneg.mpr (hw i))
  have hsplit : D = G + (f w : ℂ) • (1 : Matrix ι ι ℂ) := by
    apply Matrix.ext
    intro i j
    by_cases hij : i = j
    · subst j
      simp [D, G]
    · simp [D, G, hij]
  have hlower : f w ≤ groundEnergyOn D := by
    rw [hsplit, S072 ι (f w) G]
    linarith only [S041 ι G hG]
  have hupper : groundEnergyOn D ≤ f w := by
    have h := S036 ι D _ (S063 ι w)
    simpa only [S064 ι D w, D, Matrix.diagonal_apply_eq, Complex.ofReal_re] using h
  calc
    groundEnergyOn D = f w := le_antisymm hupper hlower
    _ = ⨅ i, f i := le_antisymm (le_ciInf hw) (ciInf_le (Set.finite_range f).bddBelow w)

end QPCP.Proof
