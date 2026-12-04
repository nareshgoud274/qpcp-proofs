import QPCP.Statements
import QPCP.Proofs.S071

namespace QPCP.Proof

theorem S094 : QPCP.Statement.S094 := by
  intro q n k r H a b hr
  let repeated : NormalizedHamiltonian q n k := ⟨(List.replicate r H.terms).flatten⟩
  have hop : repeated.toOp = (r : ℂ) • H.toOp := by
    simp only [repeated, NormalizedHamiltonian.toOp, List.map_flatten, List.map_replicate,
      List.sum_flatten, List.sum_replicate, Nat.cast_smul_eq_nsmul]
  have hcount : repeated.numTerms = r * H.numTerms := by
    simp [repeated, NormalizedHamiltonian.numTerms]
  have henergy : groundEnergyOn repeated.toOp = (r : ℝ) * groundEnergyOn H.toOp := by
    rw [hop]
    simpa using S071 (QConfig q n) (r : ℝ) H.toOp (by positivity)
  have hrReal : 0 < (r : ℝ) := by exact_mod_cast hr
  have hthreshold (t : ℝ) :
      t * ((r * H.numTerms : ℕ) : ℝ) = (r : ℝ) * (t * (H.numTerms : ℝ)) := by
    rw [Nat.cast_mul, mul_left_comm t (r : ℝ)]
  change ((RelYes repeated a ↔ RelYes H a) ∧ (RelNo repeated b ↔ RelNo H b)) ∧ _
  refine ⟨⟨?_, ?_⟩, hcount⟩
  · unfold RelYes
    rw [henergy, hcount, hthreshold a]
    exact mul_le_mul_iff_right₀ hrReal
  · unfold RelNo
    rw [henergy, hcount, hthreshold b]
    exact mul_le_mul_iff_right₀ hrReal

end QPCP.Proof
