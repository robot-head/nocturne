/-
  Semantics of the numeric tail of a Vesh reduction. Inputs are decoded
  unsigned rows. The scanner, firmware, emitted instructions and platform
  calling convention are outside this model.
-/
namespace Reduction

abbrev Row := Nat → Nat
abbrev Guard := Row → Bool
abbrev Measure := Row → Nat

structure Stats where
  count : Nat
  total : Nat
  deriving DecidableEq

def top : Nat := 18446744073709551615

def bounded (s : Stats) : Stats :=
  ⟨min s.count top, min s.total top⟩

def plus (a b : Stats) : Stats :=
  ⟨a.count + b.count, a.total + b.total⟩

def zero : Stats := ⟨0, 0⟩

def one (v : Measure) (x : Row) : Stats := ⟨1, v x⟩

def step (p : Guard) (v : Measure) (s : Stats) (x : Row) : Stats :=
  if p x then bounded (plus s (one v x)) else s

-- Direct interpretation collects all selected rows. The streaming
-- implementation keeps a running pair of saturated registers.
def reference (p : Guard) (v : Measure) (xs : List Row) : Stats :=
  let ys := xs.filter p
  ⟨ys.length, (ys.map v).sum⟩

def stream (p : Guard) (v : Measure) (xs : List Row) : Stats :=
  xs.foldl (step p v) zero

theorem bounds (s : Stats) : (bounded s).count ≤ top ∧ (bounded s).total ≤ top :=
  ⟨Nat.min_le_right _ _, Nat.min_le_right _ _⟩

theorem idempotent (s : Stats) : bounded (bounded s) = bounded s := by
  unfold bounded
  simp

theorem regroup (a b c : Stats) : plus (plus a b) c = plus a (plus b c) := by
  simp [plus, Nat.add_assoc]

theorem earlyClamp (a b : Stats) :
    bounded (plus (bounded a) b) = bounded (plus a b) := by
  simp only [bounded, plus]
  congr 1 <;> omega

theorem lateClamp (a b : Stats) :
    bounded (plus a (bounded b)) = bounded (plus a b) := by
  simp only [bounded, plus]
  congr 1 <;> omega

theorem referenceCons (p : Guard) (v : Measure) (x : Row) (xs : List Row) :
    reference p v (x :: xs) =
      if p x then plus (one v x) (reference p v xs) else reference p v xs := by
  cases h : p x <;> simp [reference, h, plus, one, Nat.add_comm]

theorem foldExact (p : Guard) (v : Measure) (xs : List Row) (s : Stats) :
    xs.foldl (step p v) (bounded s) = bounded (plus s (reference p v xs)) := by
  induction xs generalizing s with
  | nil => simp [plus, reference]
  | cons x xs ih =>
    rw [List.foldl_cons, referenceCons]
    unfold step at *
    cases h : p x
    · simp only [Bool.false_eq_true, ite_false]
      exact ih s
    · simp only [ite_true, earlyClamp]
      rw [ih, regroup]

theorem sequential (p : Guard) (v : Measure) (xs : List Row) :
    stream p v xs = bounded (reference p v xs) := by
  have h := foldExact p v xs zero
  have hz : bounded zero = zero := rfl
  rw [hz] at h
  simpa [stream, plus, zero] using h

theorem split (p : Guard) (v : Measure) (xs ys : List Row) :
    stream p v (xs ++ ys) = bounded (plus (stream p v xs) (stream p v ys)) := by
  unfold stream
  rw [List.foldl_append]
  change List.foldl (step p v) (stream p v xs) ys =
    bounded (plus (stream p v xs) (stream p v ys))
  rw [sequential, sequential, foldExact, earlyClamp, lateClamp]

def mergeTiles (p : Guard) (v : Measure) : List (List Row) → Stats
  | [] => zero
  | tile :: tail => bounded (plus (stream p v tile) (mergeTiles p v tail))

theorem tileInvariant (p : Guard) (v : Measure) (tiles : List (List Row)) :
    mergeTiles p v tiles = bounded (reference p v tiles.flatten) := by
  rw [← sequential]
  induction tiles with
  | nil => rfl
  | cons head tail ih => rw [mergeTiles, List.flatten_cons, split, ih]

theorem fusion (p q : Guard) (xs : List Row) :
    (xs.filter p).filter q = xs.filter (fun x => p x && q x) := by
  induction xs with
  | nil => rfl
  | cons x xs ih =>
    cases hp : p x <;> cases hq : q x <;> simp [hp, hq, ih]

theorem project (xs : List Row) (order : Nat → Nat) (j : Nat) :
    (xs.map (fun x i => x (order i))).map (fun x => x j) = xs.map (fun x => x (order j)) := by
  rw [List.map_map]
  rfl

theorem countBound (p : Guard) (v : Measure) (xs : List Row) :
    (stream p v xs).count ≤ xs.length := by
  rw [sequential]
  exact Nat.le_trans (Nat.min_le_left _ _) (List.length_filter_le _ _)

theorem frameBound (p : Guard) (v : Measure) (xs : List Row) (n : Nat)
    (records : xs.length ≤ n) (frame : n ≤ 4096) :
    (stream p v xs).count ≤ n ∧ (stream p v xs).count < 65536 := by
  have := countBound p v xs
  omega

def base : Nat := 4294967296

theorem halfBounds (n : Nat) (ok : n ≤ top) : n % base < base ∧ n / base < base := by
  unfold top at ok
  unfold base
  omega

theorem roundTrip (n : Nat) : n % base + base * (n / base) = n :=
  Nat.mod_add_div n base

theorem splitInjective (a b : Nat) (lo : a % base = b % base) (hi : a / base = b / base) :
    a = b := by
  calc
    a = a % base + base * (a / base) := (roundTrip a).symm
    _ = b % base + base * (b / base) := by rw [lo, hi]
    _ = b := roundTrip b

end Reduction
