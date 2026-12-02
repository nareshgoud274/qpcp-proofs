import QPCP.Statements

namespace QPCP.Proof

theorem S054 : QPCP.Statement.S054 := by
  intro q n k k' H hkk'
  let widen (t : NormalizedTerm q n k) : NormalizedTerm q n k' :=
    { support := t.support
      card_le := t.card_le.trans hkk'
      op := t.op
      posSemidef := t.posSemidef
      le_one := t.le_one
      actsOn := t.actsOn }
  refine ⟨⟨H.terms.map widen⟩, ?_, ?_⟩
  · simp [NormalizedHamiltonian.toOp, Function.comp_def, widen]
  · simp [NormalizedHamiltonian.numTerms]

end QPCP.Proof
