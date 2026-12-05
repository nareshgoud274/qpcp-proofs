import QPCP.Statements
import QPCP.Proofs.S027

namespace QPCP.Proof

open QPCP.Promise

theorem S097 : QPCP.Statement.S097 := by
  intro n k cs hviol
  let f : Config n → ℝ := fun x => violationCount cs x
  have hop : (boolHamiltonian cs).toOp = costOp f := by
    rw [boolSumDiagonal]
    simp [costOp, f]
  have henergy : groundEnergyOn (boolHamiltonian cs).toOp = ⨅ x, f x := by
    rw [hop]
    exact S027 n f
  rw [henergy]
  apply le_ciInf
  intro x
  change (1 : ℝ) ≤ (violationCount cs x : ℝ)
  exact_mod_cast Nat.succ_le_of_lt (hviol x)

end QPCP.Proof
