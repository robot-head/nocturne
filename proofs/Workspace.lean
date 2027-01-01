/-
  The identity of an accepted event includes its immutable contents.
  Admission rejects colliding identities and missing causal predecessors.
  This model covers union, projection of a common sorted event catalog,
  and the placement of complete branches in an ordered Fugue tree.
-/
namespace Workspace

abbrev History (E : Type) := E → Bool

variable {E : Type}

def union (a b : History E) : History E := fun e => a e || b e

def Closed (needs : E → E → Prop) (a : History E) : Prop :=
  ∀ e p, a e = true → needs e p → a p = true

theorem closedUnion {needs : E → E → Prop} {a b : History E}
    (ha : Closed needs a) (hb : Closed needs b) : Closed needs (union a b) := by
  intro e p member dependency
  change (a e || b e) = true at member
  change (a p || b p) = true
  rcases Bool.or_eq_true_iff.mp member with hx | hy
  · simp [ha e p hx dependency]
  · simp [hb e p hy dependency]

theorem associative (a b c : History E) :
    union a (union b c) = union (union a b) c := by
  funext e
  simp [union, Bool.or_assoc]

theorem commutative (a b : History E) : union a b = union b a := by
  funext e
  simp [union, Bool.or_comm]

theorem idempotent (a : History E) : union a a = a := by
  funext e
  simp [union]

def collect (delivery : List (History E)) : History E :=
  delivery.foldr union (fun _ => false)

theorem delivered (d : List (History E)) (e : E) :
    collect d e = true ↔ ∃ h ∈ d, h e = true := by
  induction d with
  | nil => simp [collect]
  | cons h t ih =>
    change (h e || collect t e) = true ↔ _
    rw [Bool.or_eq_true_iff, ih]
    simp

variable {T : Type}

def materialize (catalog : List E) (step : T → E → T) (base : T)
    (delivery : List (History E)) : T :=
  (catalog.filter (collect delivery)).foldl step base

-- Set agreement suffices, even with duplicate deliveries and differing
-- packet boundaries. The catalog is sorted by Lamport time and identity.
theorem convergence (catalog : List E) (step : T → E → T) (base : T)
    {a b : List (History E)}
    (same : ∀ e, (∃ h ∈ a, h e = true) ↔ (∃ h ∈ b, h e = true)) :
    materialize catalog step base a = materialize catalog step base b := by
  have eq : collect a = collect b := by
    funext e
    have iff := (delivered a e).trans ((same e).trans (delivered b e).symm)
    cases ha : collect a e <;> cases hb : collect b e <;> simp_all
  simp [materialize, eq]

-- Forest links at a given side are ordered by identity. Collapse the
-- ordered siblings to binary concatenation. 'bits' is a whole run between
-- edit boundaries. A tombstone clears bits without hiding descendants.
inductive Tree where
  | nil
  | node (left : Tree) (bits : List Nat) (live : Bool) (right : Tree)

def visible : Tree → List Nat
  | .nil => []
  | .node l bits live r => visible l ++ (if live then bits else []) ++ visible r

inductive Branch (s : Tree) : Tree → Prop where
  | here : Branch s s
  | left {l r bits live} : Branch s l → Branch s (.node l bits live r)
  | right {l r bits live} : Branch s r → Branch s (.node l bits live r)

theorem contiguous {s t : Tree} (h : Branch s t) :
    ∃ before after, visible t = before ++ visible s ++ after := by
  induction h with
  | here => exact ⟨[], [], by simp⟩
  | @left l r bits live _ ih =>
    obtain ⟨a, b, eq⟩ := ih
    exact ⟨a, b ++ (if live then bits else []) ++ visible r, by
      simp [visible, eq, List.append_assoc]⟩
  | @right l r bits live _ ih =>
    obtain ⟨a, b, eq⟩ := ih
    exact ⟨visible l ++ (if live then bits else []) ++ a, b, by
      simp [visible, eq, List.append_assoc]⟩

theorem siblingRuns {l r t : Tree} (h : Branch (.node l [] false r) t) :
    ∃ before after, visible t = before ++ visible l ++ visible r ++ after := by
  obtain ⟨a, b, eq⟩ := contiguous h
  exact ⟨a, b, by simp [eq, visible, List.append_assoc]⟩

theorem split (a b : List Nat) (l r : Tree) (live : Bool) :
    visible (.node l (a ++ b) live r) =
      visible (.node l a live (.node .nil b live r)) := by
  cases live <;> simp [visible, List.append_assoc]

theorem tombstone (a : List Nat) (l r : Tree) :
    visible (.node l a false r) = visible l ++ visible r := by
  simp [visible]

end Workspace
