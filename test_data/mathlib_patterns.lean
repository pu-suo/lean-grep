import Mathlib.Algebra.Group.Basic
import Mathlib.Analysis.SpecialFunctions.Log.Basic
import Mathlib.Data.Set.Basic
import Mathlib.Order.Filter.Basic
import Mathlib.Topology.Basic

/-!
# Missing Patterns Test File

This file tests patterns that appear frequently in real mathlib but were
missing from the original three test files. These are critical for a
parser that needs to handle actual mathlib source code.
-/

-- Pattern 1: protected theorem (very common in mathlib)
protected theorem Set.mem_union_eq {α : Type*} (s t : Set α) :
    s ∪ t = {a | a ∈ s ∨ a ∈ t} := rfl

protected def Nat.strongRec {p : Nat → Sort*} (h : ∀ n, (∀ m, m < n → p m) → p n) :
    ∀ n, p n := fun n => h n (fun m _ => Nat.strongRec h m)

-- Pattern 2: noncomputable declarations (common in analysis)
noncomputable def Real.logBase (b x : ℝ) : ℝ := Real.log x / Real.log b

noncomputable instance : Lattice ℝ := inferInstance

-- Pattern 3: abbrev (type abbreviations)
abbrev NatPair := ℕ × ℕ

abbrev IsPositive (n : ℕ) : Prop := 0 < n

-- Pattern 4: structure definition
structure Point (α : Type*) where
  x : α
  y : α
  deriving Repr

-- Pattern 5: class definition
class HasNorm (α : Type*) where
  norm : α → ℝ

-- Pattern 6: inductive definition
inductive Color where
  | red
  | green
  | blue
  deriving DecidableEq

-- Pattern 7: section blocks (parser must NOT treat as namespace)
section ArithmeticLemmas

variable {n m : ℕ}

theorem add_right_cancel (h : n + m = n + m) : True := trivial

theorem mul_comm_section (a b : ℕ) : a * b = b * a := Nat.mul_comm a b

end ArithmeticLemmas

-- Pattern 8: Stacked/multiple attributes
@[simp, norm_cast]
theorem Nat.cast_zero {R : Type*} [AddMonoidWithOne R] : ((0 : ℕ) : R) = 0 := rfl

@[to_additive]
theorem mul_one_class_id {M : Type*} [MulOneClass M] (a : M) : a * 1 = a :=
  mul_one a

-- Pattern 9: open ... in scoping (should not confuse parser)
open Nat in
theorem succ_pred_eq (n : ℕ) (h : n ≠ 0) : succ (pred n) = n :=
  Nat.succ_pred_eq_of_ne_zero h

-- Pattern 10: protected + @[simp] combined
@[simp]
protected theorem List.length_nil {α : Type*} : ([] : List α).length = 0 := rfl

-- Pattern 11: theorem with `where` in the proof body (should not confuse parser)
theorem exists_prime_factor (n : ℕ) (h : 2 ≤ n) : ∃ p, Nat.Prime p ∧ p ∣ n := by
  exact Nat.exists_prime_and_dvd (Nat.one_lt_iff_ne_one.mp (by omega))

-- Pattern 12: noncomputable + protected combined
noncomputable protected def Filter.limsup {α β : Type*} [ConditionallyCompleteLattice α]
    (f : Filter β) (u : β → α) : α :=
  sorry

-- Pattern 13: instance with explicit type class and long signature
instance instDecidableEqOption {α : Type*} [DecidableEq α] : DecidableEq (Option α) :=
  inferInstance

-- Pattern 14: Multiple declarations in tight succession with no blank lines
theorem tight_a : 0 = 0 := rfl
theorem tight_b : 1 = 1 := rfl
def tight_c : ℕ := 42

-- Pattern 15: Declaration where := by is on the NEXT line (common in mathlib)
theorem next_line_by (n : ℕ) : n + 0 = n :=
  by simp

-- Pattern 16: Nested namespaces
namespace Outer
namespace Inner

def nested_val : ℕ := 42

theorem nested_thm : nested_val = 42 := rfl

end Inner
end Outer

-- Pattern 17: Deeply qualified explicit name (without using namespace)
theorem Outer.Inner.explicit_qual : True := trivial
