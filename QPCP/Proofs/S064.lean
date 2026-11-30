import QPCP.Statements

namespace QPCP.Proof

open Matrix QPCP

theorem S064 : QPCP.Statement.S064 := by
  intro ι _ _ A i
  simp only [energyOn, Pi.star_single, star_one, Matrix.mulVec_single_one,
    single_one_dotProduct, Matrix.col, Matrix.transpose_apply]

end QPCP.Proof
