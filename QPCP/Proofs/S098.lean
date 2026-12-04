import QPCP.Statements
import QPCP.Proofs.S027

namespace QPCP.Proof

open QPCP.Promise

theorem S098 : QPCP.Statement.S098 := by
  intro n k cs b
  let f : Config n → ℝ := fun x => violationCount cs x
  have hop : (boolHamiltonian cs).toOp = costOp f := by
    rw [boolSumDiagonal]
    simp [costOp, f]
  have henergy : groundEnergyOn (boolHamiltonian cs).toOp = ⨅ x, f x := by
    rw [hop]
    exact S027 n f
  have hcount : (boolHamiltonian cs).numTerms = cs.length := by
    simp [NormalizedHamiltonian.numTerms, boolHamiltonian]
  unfold RelNo
  rw [henergy, hcount]
  constructor
  · intro h x
    exact h.trans (ciInf_le (Set.finite_range f).bddBelow x)
  · intro h
    exact le_ciInf h

end QPCP.Proof
