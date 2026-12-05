import QPCP.Statements
import QPCP.Proofs.S062
import QPCP.Proofs.S063

namespace QPCP.Proof

theorem S070 : QPCP.Statement.S070 := by
  intro ι _ _ ⟨i⟩
  unfold groundEnergyOn
  apply IsLeast.csInf_eq
  have hstate := S063 ι i
  refine ⟨⟨Pi.single i 1, hstate, S062 ι _ hstate⟩, ?_⟩
  rintro _ ⟨ψ, hψ, rfl⟩
  exact (S062 ι ψ hψ).ge

end QPCP.Proof
