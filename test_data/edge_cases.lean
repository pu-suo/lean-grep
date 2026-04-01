import Mathlib.Data.List.Basic
import Mathlib.Data.Finset.Basic
import Mathlib.Algebra.Order.Ring.Lemmas
import Mathlib.Topology.Basic

-- Multi-line signature (spans 3+ lines)
theorem list_append_assoc
    {α : Type*}
    (l₁ l₂ l₃ : List α) :
    (l₁ ++ l₂) ++ l₃ = l₁ ++ (l₂ ++ l₃) :=
  List.append_assoc l₁ l₂ l₃

-- Declaration with Unicode characters in the name (l₁, l₂)
theorem length_append_eq (l₁ l₂ : List ℕ) :
    (l₁ ++ l₂).length = l₁.length + l₂.length :=
  List.length_append l₁ l₂

-- Another Unicode name (α subscript)
lemma map_comp_eq {α β γ : Type*} (f : β → γ) (g : α → β) (l : List α) :
    l.map (f ∘ g) = (l.map g).map f :=
  List.map_map g f l

-- Instance declaration
instance : Inhabited (List ℕ) where
  default := []

-- Instance with a meaningful type class
instance decEqPairNat : DecidableEq (ℕ × ℕ) :=
  inferInstance

-- Private declaration
private theorem private_helper (n : ℕ) : n + 0 = n := Nat.add_zero n

private def privateDouble (n : ℕ) : ℕ := n + n

-- @[simp] attributed declaration
@[simp]
theorem nil_append_eq {α : Type*} (l : List α) : [] ++ l = l := rfl

-- @[simp] lemma with a more complex statement
@[simp]
lemma finset_filter_true {s : Finset ℕ} :
    s.filter (fun _ => True) = s := by
  ext x; simp

-- Multi-line signature with @[simp]
@[simp]
theorem list_reverse_reverse
    {α : Type*}
    (l : List α) :
    l.reverse.reverse = l :=
  List.reverse_reverse l
