import QPCP.Statements
import QPCP.Proofs.S071

namespace QPCP.Proof

theorem S091 : QPCP.Statement.S091 := by
  intro q n k r H
  let repeated : NormalizedHamiltonian q n k := ⟨(List.replicate r H.terms).flatten⟩
  have hop : repeated.toOp = (r : ℂ) • H.toOp := by
    simp only [repeated, NormalizedHamiltonian.toOp, List.map_flatten, List.map_replicate,
      List.sum_flatten, List.sum_replicate, Nat.cast_smul_eq_nsmul]
  have hcount : repeated.numTerms = r * H.numTerms := by
    simp [repeated, NormalizedHamiltonian.numTerms]
  have henergy : groundEnergyOn repeated.toOp = (r : ℝ) * groundEnergyOn H.toOp := by
    rw [hop]
    simpa using S071 (QConfig q n) (r : ℝ) H.toOp (by positivity)
  exact ⟨henergy, hcount⟩

end QPCP.Proof
