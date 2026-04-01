import Mathlib.Algebra.Group.Basic
import Mathlib.Data.Nat.Basic

-- Simple theorem with a single-line signature
theorem add_zero_eq (n : ℕ) : n + 0 = n := Nat.add_zero n

/-- A theorem about natural number addition being associative. -/
theorem add_assoc_nat (a b c : ℕ) : (a + b) + c = a + (b + c) :=
  Nat.add_assoc a b c

-- A lemma (using "lemma" keyword)
lemma mul_one_eq (n : ℕ) : n * 1 = n := Nat.mul_one n

/-- The successor of a natural number is greater than zero. -/
lemma succ_pos (n : ℕ) : 0 < n.succ := Nat.succ_pos n

-- A definition
def double (n : ℕ) : ℕ := n + n

def square (n : ℕ) : ℕ := n * n

namespace Foo

-- First declaration inside namespace Foo
theorem foo_add_comm (a b : ℕ) : a + b = b + a :=
  Nat.add_comm a b

-- Second declaration in same namespace (tests namespace tracking)
lemma foo_zero_add (n : ℕ) : 0 + n = n := Nat.zero_add n

def foo_pred (n : ℕ) : ℕ :=
  match n with
  | 0     => 0
  | n + 1 => n

end Foo

-- Declaration outside namespace (ensures parser resets namespace correctly)
theorem outside_namespace (a b : ℕ) : a + b = b + a := Nat.add_comm a b
