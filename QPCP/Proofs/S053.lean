import QPCP.Statements

namespace QPCP.Proof

theorem S053 : QPCP.Statement.S053 := by
  intro q n k H a b hab hm hy hn
  have hcount : 0 < (H.numTerms : ℝ) := by exact_mod_cast hm
  unfold RelYes at hy
  unfold RelNo at hn
  exact (not_lt_of_ge (le_trans hn hy)) (mul_lt_mul_of_pos_right hab hcount)

end QPCP.Proof
