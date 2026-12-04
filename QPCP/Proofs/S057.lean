import QPCP.Statements

namespace QPCP.Proof

open QPCP.Promise
open scoped ComplexOrder

/-- Nonnegative principal minors prevent a real symmetric matrix from having a negative eigenvalue. -/
private theorem psd_of_minors {ι : Type} [Fintype ι] [DecidableEq ι] (M : Matrix ι ι ℝ)
    (hM : M.IsHermitian)
    (hmin : ∀ s : Finset ι, 0 ≤ (M.submatrix (fun i : s => (i : ι)) (fun i : s => (i : ι))).det) :
    M.PosSemidef := by
  classical
  let p : Polynomial ℝ := (1 + (Polynomial.X : Polynomial ℝ) • M.map Polynomial.C).det
  have hcoeff (k : ℕ) : 0 ≤ p.coeff k := by
    unfold p
    rw [Matrix.coeff_det_one_add_X_smul_eq_sum_minors]
    exact Finset.sum_nonneg fun s _ => hmin s
  have heval (t : ℝ) : p.eval t = (1 + t • M).det := by
    change (Polynomial.evalRingHom t) (1 + (Polynomial.X : Polynomial ℝ) • M.map Polynomial.C).det = _
    rw [RingHom.map_det]
    congr 1
    apply Matrix.ext
    intro i j
    by_cases hij : i = j
    · subst j
      simp [RingHom.mapMatrix_apply, smul_eq_mul]
      exact mul_comm _ _
    · simp [RingHom.mapMatrix_apply, hij, smul_eq_mul]
      exact mul_comm _ _
  have hconst : p.coeff 0 = 1 := by
    rw [Polynomial.coeff_zero_eq_eval_zero, heval]
    simp
  have hpositive (t : ℝ) (ht : 0 < t) : 0 < (1 + t • M).det := by
    rw [← heval, Polynomial.eval_eq_sum]
    change 0 < ∑ k ∈ p.support, p.coeff k * t ^ k
    exact Finset.sum_pos' (fun k _ => mul_nonneg (hcoeff k) (pow_nonneg ht.le _))
      ⟨0, Polynomial.mem_support_iff.mpr (by simp [hconst]), by simp [hconst]⟩
  apply hM.posSemidef_iff_eigenvalues_nonneg.mpr
  intro i
  by_contra! hneg
  let t := -(hM.eigenvalues i)⁻¹
  have ht : 0 < t := neg_pos.mpr (inv_lt_zero'.mpr hneg)
  have hcancel : t * hM.eigenvalues i = -1 := by
    dsimp only [t]
    rw [neg_mul, inv_mul_cancel₀ hneg.ne]
  let v := hM.eigenvectorBasis i
  have hv : v.ofLp ≠ 0 := by
    intro h
    have hv0 : v = 0 := (WithLp.ofLp_eq_zero 2).mp h
    have hn : ‖v‖ = 1 := hM.eigenvectorBasis.norm_eq_one i
    simp [hv0] at hn
  have heig : M.mulVec v.ofLp = hM.eigenvalues i • v.ofLp := hM.mulVec_eigenvectorBasis i
  have hker : (1 + t • M).mulVec v.ofLp = 0 := by
    rw [Matrix.add_mulVec, Matrix.one_mulVec, Matrix.smul_mulVec, heig, smul_smul, hcancel,
      neg_one_smul, add_neg_cancel]
  exact (hpositive t ht).ne' (Matrix.exists_mulVec_eq_zero_iff.mp ⟨v.ofLp, hv, hker⟩)

private theorem rational_minors_iff {ι : Type} [Fintype ι] [DecidableEq ι] (M : Matrix ι ι ℚ)
    (hs : (M.map ((↑) : ℚ → ℝ)).IsHermitian) :
    PrincipalMinorsNonneg M ↔ (M.map ((↑) : ℚ → ℝ)).PosSemidef := by
  have castDet (s : Finset ι) :
      ((M.submatrix (fun i : s => (i : ι)) (fun i : s => (i : ι))).det : ℝ) =
        ((M.map ((↑) : ℚ → ℝ)).submatrix (fun i : s => (i : ι)) (fun i : s => (i : ι))).det :=
    (Rat.castHom ℝ).map_det_submatrix M _ _
  constructor
  · intro h
    apply psd_of_minors _ hs
    intro s
    rw [← castDet]
    exact_mod_cast h s
  · intro h s
    have hd := (h.submatrix (fun i : s => (i : ι))).det_nonneg
    rw [← castDet] at hd
    exact_mod_cast hd

/-- The real matrix acting on the real and imaginary coordinates of a complex vector. -/
private noncomputable def realBlock {ι : Type} (H : Matrix ι ι ℂ) : Matrix (ι ⊕ ι) (ι ⊕ ι) ℝ :=
  Matrix.fromBlocks (H.map Complex.re) (-(H.map Complex.im)) (H.map Complex.im) (H.map Complex.re)

private def pairComplex {ι : Type} (u : ι ⊕ ι → ℝ) : ι → ℂ :=
  fun i => ⟨u (Sum.inl i), u (Sum.inr i)⟩

private theorem pair_mulVec {ι : Type} [Fintype ι] (H : Matrix ι ι ℂ) (u : ι ⊕ ι → ℝ) :
    pairComplex ((realBlock H).mulVec u) = H.mulVec (pairComplex u) := by
  unfold realBlock
  rw [Matrix.fromBlocks_mulVec]
  funext i
  apply Complex.ext
  · simp [pairComplex, Matrix.mulVec, dotProduct, Complex.mul_re, sub_eq_add_neg, Finset.sum_add_distrib]
  · simp [pairComplex, Matrix.mulVec, dotProduct, Complex.mul_im, Finset.sum_add_distrib, add_comm]

private theorem pair_dot {ι : Type} [Fintype ι] (u v : ι ⊕ ι → ℝ) :
    (dotProduct (star (pairComplex u)) (pairComplex v)).re = dotProduct u v := by
  simp [pairComplex, dotProduct, Complex.mul_re, Fintype.sum_sum_type,
    Finset.sum_add_distrib]

private theorem realBlock_hermitian {ι : Type} (H : Matrix ι ι ℂ) (hH : H.IsHermitian) :
    (realBlock H).IsHermitian := by
  apply Matrix.IsHermitian.ext
  rintro (i | i) (j | j)
  · simpa [realBlock, Complex.star_def] using congrArg Complex.re (hH.apply i j)
  · simpa [realBlock, Complex.star_def] using (congrArg Complex.im (hH.apply j i)).symm
  · simpa [realBlock, Complex.star_def] using congrArg Complex.im (hH.apply i j)
  · simpa [realBlock, Complex.star_def] using congrArg Complex.re (hH.apply i j)

private theorem realBlock_psd_iff {ι : Type} [Fintype ι] (H : Matrix ι ι ℂ) (hH : H.IsHermitian) :
    (realBlock H).PosSemidef ↔ H.PosSemidef := by
  have hquad (u : ι ⊕ ι → ℝ) :
      dotProduct u ((realBlock H).mulVec u) =
        (dotProduct (star (pairComplex u)) (H.mulVec (pairComplex u))).re := by
    rw [← pair_mulVec, pair_dot]
  constructor
  · intro hR
    apply Matrix.PosSemidef.of_dotProduct_mulVec_nonneg hH
    intro z
    let u : ι ⊕ ι → ℝ := Sum.elim (fun i => (z i).re) (fun i => (z i).im)
    have hp : pairComplex u = z := by funext i; exact Complex.eta _
    have he := hR.dotProduct_mulVec_nonneg u
    rw [star_trivial, hquad, hp] at he
    exact Complex.nonneg_iff.mpr ⟨he, (hH.im_star_dotProduct_mulVec_self z).symm⟩
  · intro hC
    apply Matrix.PosSemidef.of_dotProduct_mulVec_nonneg (realBlock_hermitian H hH)
    intro u
    rw [star_trivial, hquad]
    exact (Complex.nonneg_iff.mp (hC.dotProduct_mulVec_nonneg (pairComplex u))).1

private theorem block_minors_test {ι : Type} [Fintype ι] [DecidableEq ι] (H : Matrix ι ι ℂ)
    (A B : Matrix ι ι ℚ) (hH : H.IsHermitian)
    (hre : ∀ i j, (A i j : ℝ) = (H i j).re) (him : ∀ i j, (B i j : ℝ) = (H i j).im) :
    H.PosSemidef ↔ PrincipalMinorsNonneg (Matrix.fromBlocks A (-B) B A) := by
  let R := Matrix.fromBlocks A (-B) B A
  have hR : R.map ((↑) : ℚ → ℝ) = realBlock H := by
    apply Matrix.ext
    rintro (i | i) (j | j) <;> simp [R, realBlock, hre, him]
  have hs : (R.map ((↑) : ℚ → ℝ)).IsHermitian := by
    rw [hR]
    exact realBlock_hermitian H hH
  have ht := rational_minors_iff R hs
  rw [hR] at ht
  exact (realBlock_psd_iff H hH).symm.trans ht.symm

theorem S057 : QPCP.Statement.S057 := by
  intro q n k t
  have herm : t.localMatrix.IsHermitian ↔
      t.reRat.transpose = t.reRat ∧ t.imRat.transpose = -t.imRat := by
    constructor
    · intro h
      constructor
      · apply Matrix.ext
        intro i j
        have e := congrArg Complex.re (h.apply i j)
        change (t.reRat j i : ℝ) = (t.reRat i j : ℝ) at e
        change t.reRat j i = t.reRat i j
        exact_mod_cast e
      · apply Matrix.ext
        intro i j
        have e := congrArg Complex.im (h.apply j i)
        change -(t.imRat i j : ℝ) = (t.imRat j i : ℝ) at e
        change t.imRat j i = -t.imRat i j
        exact_mod_cast e.symm
    · rintro ⟨hre, him⟩
      apply Matrix.IsHermitian.ext
      intro i j
      apply Complex.ext
      · change (t.reRat j i : ℝ) = (t.reRat i j : ℝ)
        have e : t.reRat j i = t.reRat i j := congrFun (congrFun hre i) j
        exact_mod_cast e
      · change -(t.imRat j i : ℝ) = (t.imRat i j : ℝ)
        have e : t.imRat i j = -t.imRat j i := congrFun (congrFun him j) i
        exact_mod_cast e.symm
  have lower (h : t.localMatrix.IsHermitian) :=
    block_minors_test t.localMatrix t.reRat t.imRat h (fun _ _ => rfl) (fun _ _ => rfl)
  have upper (h : t.localMatrix.IsHermitian) : (1 - t.localMatrix).PosSemidef ↔
      PrincipalMinorsNonneg (Matrix.fromBlocks (1 - t.reRat) t.imRat (-t.imRat) (1 - t.reRat)) := by
    have hre (i j) : (((1 - t.reRat) i j : ℚ) : ℝ) = ((1 - t.localMatrix) i j).re := by
      by_cases hij : i = j <;>
        simp [hij, EncodedTerm.reRat, EncodedTerm.localMatrix, DyadicComplex.toComplex]
    have him (i j) : (((-t.imRat) i j : ℚ) : ℝ) = ((1 - t.localMatrix) i j).im := by
      by_cases hij : i = j <;>
        simp [hij, EncodedTerm.imRat, EncodedTerm.localMatrix, DyadicComplex.toComplex]
    simpa only [neg_neg] using
      block_minors_test (1 - t.localMatrix) (1 - t.reRat) (-t.imRat) (Matrix.isHermitian_one.sub h) hre him
  constructor
  · rintro ⟨h, hlo, hhi⟩
    exact ⟨(herm.mp h).1, (herm.mp h).2, (lower h).mp hlo, (upper h).mp hhi⟩
  · rintro ⟨hre, him, hlo, hhi⟩
    have h := herm.mpr ⟨hre, him⟩
    exact ⟨h, (lower h).mpr hlo, (upper h).mpr hhi⟩

end QPCP.Proof
