import QPCP.Statements
import QPCP.Proofs.S063

namespace QPCP.Proof

theorem S037 : QPCP.Statement.S037 := by
  intro ι _ _ A
  classical
  have hnorm (v : EuclideanSpace ℂ ι) : IsStateOn v.ofLp ↔ ‖v‖ = 1 := by
    unfold IsStateOn
    rw [dotProduct_comm, ← EuclideanSpace.inner_eq_star_dotProduct v v]
    constructor
    · intro h
      have hs : ‖v‖ ^ 2 = (1 : ℝ) :=
        (norm_sq_eq_re_inner (𝕜 := ℂ) v).trans (congrArg Complex.re h)
      nlinarith [norm_nonneg v]
    · exact inner_self_eq_one_of_norm_eq_one
  have hstates : {ψ : ι → ℂ | IsStateOn ψ} =
      WithLp.ofLp '' Metric.sphere (0 : EuclideanSpace ℂ ι) 1 := by
    ext ψ
    constructor
    · intro hψ
      refine ⟨WithLp.toLp 2 ψ, ?_, rfl⟩
      rw [Metric.mem_sphere, dist_zero_right]
      exact (hnorm _).mp hψ
    · rintro ⟨v, hv, rfl⟩
      apply (hnorm v).mpr
      simpa only [Metric.mem_sphere, dist_zero_right] using hv
  have hcompact : IsCompact {ψ : ι → ℂ | IsStateOn ψ} := by
    rw [hstates]
    exact (isCompact_sphere _ _).image (PiLp.continuous_ofLp 2 (fun _ : ι => ℂ))
  have hcontinuous : Continuous (energyOn A) := by
    unfold energyOn dotProduct Matrix.mulVec dotProduct
    fun_prop
  let i : ι := Classical.choice inferInstance
  have hnonempty : (energyOn A '' {ψ | IsStateOn ψ}).Nonempty :=
    ⟨_, Pi.single i 1, S063 ι i, rfl⟩
  exact (hcompact.image hcontinuous).sInf_mem hnonempty

end QPCP.Proof
