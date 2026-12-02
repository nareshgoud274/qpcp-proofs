import QPCP.Statements

namespace QPCP.Proof

open scoped ComplexOrder

theorem S039 : QPCP.Statement.S039 := by
  intro ι _ A ψ hA
  exact (Complex.nonneg_iff.mp (hA.dotProduct_mulVec_nonneg ψ)).1

end QPCP.Proof
