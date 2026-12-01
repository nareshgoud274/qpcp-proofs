import QPCP.Statements

namespace QPCP.Proof

theorem S104 : QPCP.Statement.S104 := by
  intro n k c d
  show c.term.op * d.term.op = d.term.op * c.term.op
  rw [QPCP.Promise.boolTermDiagonal n k c, QPCP.Promise.boolTermDiagonal n k d]
  simp only [Matrix.diagonal_mul_diagonal, mul_comm]

end QPCP.Proof
