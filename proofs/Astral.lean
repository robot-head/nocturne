/- Executable checker for a pinned dependency closure.
   All versions are packed triples and intervals are half-open. -/
namespace Astral

structure Requirement where
  child : Nat
  low : Nat
  high : Nat
  grant : Nat

structure Package where
  rank : Nat
  version : Nat
  mask : Nat
  requires : Array Requirement
  parent : Nat
  edge : Nat

abbrev Graph := Array Package

def get (g : Graph) (i : Nat) : Package :=
  g[i]?.getD ⟨0, 0, 0, #[], 0, 0⟩

def allowed (ceiling mask : Nat) : Bool := (mask &&& ceiling) == mask

def edgeOK (g : Graph) (p : Package) (e : Requirement) : Bool :=
  let c := get g e.child
  decide (e.child < g.size ∧ c.rank < p.rank ∧
    e.low ≤ c.version ∧ c.version < e.high ∧ e.high ≤ 2^63) &&
  allowed p.mask e.grant && allowed e.grant c.mask

def parentOK (g : Graph) (i : Nat) : Bool :=
  let row := get g i
  let p := get g row.parent
  match p.requires[row.edge]? with
  | none => false
  | some e => decide (row.parent < g.size ∧ row.rank < p.rank ∧ e.child = i)

def rowOK (g : Graph) (root policy i : Nat) : Bool :=
  let p := get g i
  decide (0 < p.rank ∧ p.rank ≤ g.size ∧ p.version < 2^63) &&
    allowed policy p.mask &&
    p.requires.toList.all (edgeOK g p) &&
    (if i = root then p.rank == g.size else parentOK g i)

def accept (g : Graph) (root policy : Nat) : Bool :=
  decide (root < g.size ∧ g.size ≤ 4096 ∧ policy < 2^64) &&
    (List.range g.size).all (rowOK g root policy)

theorem certifiedRow {g : Graph} {root policy i : Nat}
    (h : accept g root policy = true) (member : i < g.size) :
    let p := get g i
    (0 < p.rank ∧ p.rank ≤ g.size ∧ p.version < 2^63) ∧
      allowed policy p.mask = true ∧
      (∀ e ∈ p.requires.toList, edgeOK g p e = true) ∧
      (i ≠ root → parentOK g i = true) := by
  have all := (Bool.and_eq_true_iff.mp h).2
  have ok := List.all_eq_true.mp all i (List.mem_range.mpr member)
  simp only [rowOK, Bool.and_eq_true, decide_eq_true_eq, List.all_eq_true] at ok
  exact ⟨ok.1.1.1, ok.1.1.2, ok.1.2, fun ne => by simpa [ne] using ok.2⟩

theorem checkedDependency {g : Graph} {root policy i : Nat} {e : Requirement}
    (h : accept g root policy = true) (member : i < g.size)
    (dep : e ∈ (get g i).requires.toList) :
    let c := get g e.child
    e.child < g.size ∧ c.rank < (get g i).rank ∧
    e.low ≤ c.version ∧ c.version < e.high ∧ e.high ≤ 2^63 ∧
    (e.grant &&& (get g i).mask) = e.grant ∧ (c.mask &&& e.grant) = c.mask := by
  have ok := (certifiedRow h member).2.2.1 e dep
  simp only [edgeOK, allowed, Bool.and_eq_true, decide_eq_true_eq, beq_iff_eq] at ok
  obtain ⟨⟨⟨a,b,c,d,f⟩,left⟩,right⟩ := ok
  exact ⟨a,b,c,d,f,left,right⟩

theorem capabilityCeiling {g : Graph} {root policy i : Nat}
    (h : accept g root policy = true) (member : i < g.size) :
    ((get g i).mask &&& policy) = (get g i).mask := by
  simpa [allowed] using (certifiedRow h member).2.1

def Direct (g : Graph) (i j : Nat) : Prop :=
  i < g.size ∧ ∃ e ∈ (get g i).requires.toList, e.child = j

inductive Path (g : Graph) : Nat → Nat → Prop where
  | one {i j} : Direct g i j → Path g i j
  | next {i j k} : Path g i j → Direct g j k → Path g i k

theorem descends {g : Graph} {root policy i j : Nat}
    (h : accept g root policy = true) (edge : Direct g i j) :
    (get g j).rank < (get g i).rank := by
  obtain ⟨mi, e, m, rfl⟩ := edge
  exact (checkedDependency h mi m).2.1

theorem pathDescends {g : Graph} {root policy i j : Nat}
    (h : accept g root policy = true) (path : Path g i j) :
    (get g j).rank < (get g i).rank := by
  induction path with
  | one edge => exact descends h edge
  | next _ edge ih => exact Nat.lt_trans (descends h edge) ih

theorem acyclic {g : Graph} {root policy i : Nat}
    (h : accept g root policy = true) : ¬ Path g i i :=
  fun loop => Nat.lt_irrefl _ (pathDescends h loop)

theorem demanded {g : Graph} {root policy i : Nat}
    (h : accept g root policy = true) (mi : i < g.size) (ne : i ≠ root) :
    ∃ parent < g.size, Direct g parent i := by
  have ok := (certifiedRow h mi).2.2.2 ne
  unfold parentOK at ok
  dsimp only at ok
  split at ok
  · contradiction
  next e eq =>
    have witness := of_decide_eq_true ok
    exact ⟨_, witness.1, witness.1, e, (by simpa using Array.mem_of_getElem? eq), witness.2.2⟩

theorem reachable {g : Graph} {root policy i : Nat}
    (h : accept g root policy = true) (mi : i < g.size) : i = root ∨ Path g root i := by
  suffices ∀ n j, g.size - (get g j).rank < n → j < g.size → j = root ∨ Path g root j from
    this (g.size+1) i (by omega) mi
  intro n
  induction n with
  | zero => intro j lower; omega
  | succ n ih =>
    intro j lower mj
    by_cases equal : j = root
    · exact Or.inl equal
    right
    obtain ⟨p, mp, edge⟩ := demanded h mj equal
    have lt := descends h edge
    have bound := (certifiedRow h mp).1.2.1
    cases ih p (by omega) mp with
    | inl eq => exact Path.one (eq ▸ edge)
    | inr path => exact Path.next path edge

end Astral
