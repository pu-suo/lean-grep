import Mathlib.Data.Nat.Basic
import Mathlib.Data.Int.Basic
import Mathlib.Data.Finset.Basic
import Mathlib.Data.Set.Basic
import Mathlib.Algebra.Ring.Basic
import Mathlib.Algebra.Field.Basic

-- Nat namespace: add_comm
theorem Nat.add_comm' (a b : ℕ) : a + b = b + a := Nat.add_comm a b

-- Int namespace: add_comm with the same base name
theorem Int.add_comm' (a b : ℤ) : a + b = b + a := Int.add_comm a b

-- Declaration involving Finset
theorem Finset.card_union_add_card_inter (s t : Finset ℕ) :
    (s ∪ t).card + (s ∩ t).card = s.card + t.card :=
  Finset.card_union_add_card_inter s t

-- Declaration involving Set
theorem Set.subset_union_left' (s t : Set ℕ) : s ⊆ s ∪ t :=
  Set.subset_union_left

-- Declaration with ↔ (iff) in its signature
theorem mem_filter_iff {s : Finset ℕ} {p : ℕ → Prop} [DecidablePred p] {a : ℕ} :
    a ∈ s.filter p ↔ a ∈ s ∧ p a :=
  Finset.mem_filter

-- Another iff involving Set membership
theorem Set.mem_union_iff {α : Type*} (s t : Set α) (x : α) :
    x ∈ s ∪ t ↔ x ∈ s ∨ x ∈ t :=
  Set.mem_union x s t

-- Declaration referencing Ring type class
theorem ring_add_comm {R : Type*} [Ring R] (a b : R) : a + b = b + a :=
  add_comm a b

-- Declaration referencing Field type class
theorem field_mul_inv_cancel {F : Type*} [Field F] (a : F) (ha : a ≠ 0) :
    a * a⁻¹ = 1 :=
  Field.mul_inv_cancel a ha
