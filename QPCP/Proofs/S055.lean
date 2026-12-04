import QPCP.Statements
import QPCP.Proofs.S086

namespace QPCP.Proof

open scoped ComplexOrder

theorem S055 : QPCP.Statement.S055 := by
  intro q n k S f hcard hf hlocal
  let D : QOp q n := Matrix.diagonal fun x => (f x : ℂ)
  have hpos : D.PosSemidef :=
    Matrix.posSemidef_diagonal_iff.mpr fun x => Complex.zero_le_real.mpr (hf x).1
  have hcomplement : 1 - D = Matrix.diagonal (fun x => ((1 - f x : ℝ) : ℂ)) := by
    apply Matrix.ext
    intro x y
    by_cases hxy : x = y
    · subst y
      simp [D]
    · simp [D, hxy]
  refine ⟨⟨S, hcard, D, hpos, ?_, S086 q n S f hlocal⟩, rfl⟩
  rw [hcomplement]
  exact Matrix.posSemidef_diagonal_iff.mpr fun x =>
    Complex.zero_le_real.mpr (sub_nonneg.mpr (hf x).2)

end QPCP.Proof
