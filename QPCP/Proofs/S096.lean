import QPCP.Statements
import QPCP.Proofs.S027

namespace QPCP.Proof

open QPCP.Promise

theorem S096 : QPCP.Statement.S096 := by
  intro n k cs
  let f : Config n → ℝ := fun x => violationCount cs x
  have hop : (boolHamiltonian cs).toOp = costOp f := by
    rw [boolSumDiagonal]
    simp [costOp, f]
  have henergy : groundEnergyOn (boolHamiltonian cs).toOp = ⨅ x, f x := by
    rw [hop]
    exact S027 n f
  obtain ⟨w, hw⟩ := Finite.exists_min f
  have hmin : (⨅ x, f x) = f w :=
    le_antisymm (ciInf_le (Set.finite_range f).bddBelow w) (le_ciInf hw)
  rw [henergy, hmin]
  constructor
  · intro hzero
    change (violationCount cs w : ℝ) = 0 at hzero
    exact ⟨w, by exact_mod_cast hzero⟩
  · rintro ⟨x, hx⟩
    apply le_antisymm
    · simpa [f, hx] using hw x
    · exact Nat.cast_nonneg _

end QPCP.Proof
