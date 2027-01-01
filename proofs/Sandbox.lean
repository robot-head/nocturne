/-
  A plan is a boundary object, not a claim about a Wasm compiler.
  Addresses denote natural numbers before truncation to a machine word.
  The host supplies the allocation result and binds the plan to binary IDs.
-/
namespace Sandbox

structure Space where
  present : Bool
  initial : Nat
  maximum : Nat
  grant : Nat

structure Segment where
  table : Bool
  offset : Nat
  count : Nat
  source : Nat
  stop : Nat

structure Plan where
  bytes : Nat
  memory : Space
  table : Space
  imports : List Nat
  segments : List Segment
  fuel : Nat
  binding : Nat

def valid (s : Space) (limit : Nat) : Bool :=
  decide (s.initial ≤ s.maximum ∧ s.maximum ≤ s.grant ∧ s.grant ≤ limit ∧
          (s.present = false → s.maximum = 0))

def region (p : Plan) (t : Bool) : Space := if t then p.table else p.memory

def fits (p : Plan) (s : Segment) : Bool :=
  decide ((region p s.table).present = true ∧
          s.offset + s.count ≤ (region p s.table).initial ∧
          s.source + s.count ≤ s.stop ∧ s.stop ≤ p.bytes ∧
          (s.table = false → s.source + s.count = s.stop))

def admit (p : Plan) : Bool :=
  decide (8 ≤ p.bytes ∧ p.bytes ≤ 8388608 ∧ p.imports = [] ∧
          p.segments.length ≤ 1024 ∧ 0 < p.fuel ∧ p.fuel ≤ 16777216) &&
  valid p.memory 67108864 && valid p.table 4096 && p.segments.all (fits p)

-- A zero capacity reservation is Some 0, distinct from allocation failure.
def instantiate (p : Plan) (ram refs : Option Nat) : Option Nat := do
  let bytes ← ram
  let slots ← refs
  if admit p && decide (p.memory.initial ≤ bytes ∧ p.table.initial ≤ slots) then
    some p.binding
  else none

theorem memoryFailure (p : Plan) (refs : Option Nat) :
    instantiate p none refs = none := by rfl

theorem tableFailure (p : Plan) (ram : Option Nat) :
    instantiate p ram none = none := by cases ram <;> rfl

theorem allocated {p : Plan} {m t : Option Nat} {id : Nat}
    (h : instantiate p m t = some id) :
    admit p = true ∧ id = p.binding ∧
    ∃ ram refs, m = some ram ∧ t = some refs ∧
      p.memory.initial ≤ ram ∧ p.table.initial ≤ refs := by
  cases m with
  | none => contradiction
  | some ram =>
    cases t with
    | none => contradiction
    | some refs =>
      simp [instantiate] at h
      obtain ⟨⟨a, b⟩, c⟩ := h
      exact ⟨a, c.symm, ram, refs, rfl, rfl, b⟩

theorem noHostImports {p : Plan} (h : admit p = true) (i : Nat) :
    p.imports[i]? = none := by
  simp only [admit, Bool.and_eq_true, decide_eq_true_eq] at h
  simp [h.1.1.1.2.2.1]

theorem memoryLimit {p : Plan} (h : admit p = true) :
    p.memory.initial ≤ p.memory.maximum ∧ p.memory.maximum ≤ p.memory.grant ∧
    p.memory.grant ≤ 67108864 := by
  simp only [admit, valid, Bool.and_eq_true, decide_eq_true_eq] at h
  exact ⟨h.1.1.2.1, h.1.1.2.2.1, h.1.1.2.2.2.1⟩

theorem tableLimit {p : Plan} (h : admit p = true) :
    p.table.initial ≤ p.table.maximum ∧ p.table.maximum ≤ p.table.grant ∧
    p.table.grant ≤ 4096 := by
  simp only [admit, valid, Bool.and_eq_true, decide_eq_true_eq] at h
  exact ⟨h.1.2.1, h.1.2.2.1, h.1.2.2.2.1⟩

theorem initialized {p : Plan} {s : Segment}
    (h : admit p = true) (member : s ∈ p.segments) (i : Nat) (within : i < s.count) :
    (region p s.table).present = true ∧
    s.offset + i < (region p s.table).initial ∧
    s.source + i < s.stop ∧ s.stop ≤ p.bytes := by
  have ok := List.all_eq_true.mp (Bool.and_eq_true_iff.mp h).2 s member
  simp only [fits, decide_eq_true_eq] at ok
  exact ⟨ok.1, Nat.lt_of_lt_of_le (Nat.add_lt_add_left within _) ok.2.1,
         Nat.lt_of_lt_of_le (Nat.add_lt_add_left within _) ok.2.2.1, ok.2.2.2.1⟩

-- This is the run-time access predicate, including zero-width intervals.
def access (capacity addr width : Nat) : Bool :=
  decide (addr ≤ capacity ∧ width ≤ capacity - addr)

theorem checkedAccess {cap addr width : Nat} (h : access cap addr width = true) :
    addr + width ≤ cap := by
  simp only [access, decide_eq_true_eq] at h
  omega

theorem cannotWrap {p : Plan} {addr width cap : Nat}
    (h : admit p = true) (limit : cap ≤ p.memory.maximum)
    (checked : access cap addr width = true) : addr + width < 2^32 := by
  have bound := memoryLimit h
  have safe := checkedAccess checked
  omega

-- The observation at a slot names the most recent covering segment and
-- the index within that segment. The payload itself stays in the module.
abbrev Observation := Option (Nat × Nat)

def update (t : Bool) (addr : Nat) (old : Observation) (s : Segment) : Observation :=
  if t = s.table ∧ s.offset ≤ addr ∧ addr < s.offset + s.count then
    some (s.source, addr - s.offset)
  else old

def observe (ss : List Segment) (t : Bool) (addr : Nat) : Observation :=
  ss.foldl (update t addr) none

theorem lastWriter (ss : List Segment) (s : Segment) (i : Nat) (h : i < s.count) :
    observe (ss ++ [s]) s.table (s.offset + i) = some (s.source, i) := by
  simp [observe, List.foldl_append, update, h]

theorem disjoint (ss : List Segment) (s : Segment) (t : Bool) (addr : Nat)
    (h : t ≠ s.table ∨ addr < s.offset ∨ s.offset + s.count ≤ addr) :
    observe (ss ++ [s]) t addr = observe ss t addr := by
  have outside : ¬(t = s.table ∧ s.offset ≤ addr ∧ addr < s.offset + s.count) := by
    intro triple
    rcases h with bad | bad | bad
    · exact bad triple.1
    · exact Nat.not_le.mpr bad triple.2.1
    · exact Nat.not_le.mpr triple.2.2 bad
  simp [observe, List.foldl_append, update, outside]

def charge (remaining : Nat) : Option Nat :=
  match remaining with
  | 0 => none
  | n+1 => some n

theorem fuelDecreases {before after : Nat} (h : charge before = some after) :
    after + 1 = before := by
  cases before <;> simp [charge] at *
  exact h.symm

theorem exhausted : charge 0 = none := by rfl

def witness : Plan :=
  ⟨96, ⟨true, 65536, 65536, 65536⟩, ⟨true, 2, 4, 4⟩, [],
   [⟨true, 1, 1, 40, 41⟩, ⟨false, 8, 3, 60, 63⟩, ⟨false, 10, 1, 70, 71⟩], 42, 7⟩

theorem inhabited : instantiate witness (some 65536) (some 2) = some 7 ∧
    observe witness.segments false 10 = some (70, 0) ∧
    observe witness.segments true 1 = some (40, 0) := by decide

theorem insufficient : instantiate witness (some 65536) (some 1) = none ∧
    instantiate witness (some 65536) none = none := by decide

theorem emptyTable :
    instantiate { witness with table := ⟨true, 0, 0, 0⟩, segments := [] }
      (some 65536) (some 0) = some 7 := by decide

end Sandbox
