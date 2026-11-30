import QPCP.Statements

/-!
PROGRAM: foundations
PLAIN: Adding zero to a natural number gives the same number (#99: a statement whose own closure lacks the fixed names).
-/

namespace QPCP.Lemma

def L900099 : Prop :=
  ∀ m : Nat, m + 0 = m

end QPCP.Lemma
