/-
  Extensional observers of a translation block. The physical table scan
  supplies the live rows. A retired row is absent even while a shootdown
  prevents recycling its slot. We assume a correct VPN lookup and one
  live row per VPN. Index layout is outside the quotient.
-/
namespace Mapping

structure Leaf where
  vpn : Nat
  pte : Nat
  deriving DecidableEq

structure Block where
  asid : Nat
  root : Nat
  harts : Nat
  family : Nat
  serial : Nat
  rows : List Leaf
  bound : rows.length ≤ 16
  unique : (rows.map Leaf.vpn).Nodup

def before (x y : Leaf) : Prop := x.vpn < y.vpn

-- Insert one leaf into the already written prefix. The Vesper loop
-- shifts exactly the suffix at or above this VPN by two words.
def place (x : Leaf) : List Leaf → List Leaf
  | [] => [x]
  | y :: ys => if y.vpn < x.vpn then y :: place x ys else x :: y :: ys

def collect (acc : List Leaf) (raw : List Leaf) : List Leaf :=
  raw.foldl (fun tail x => place x tail) acc

def canonical (raw : List Leaf) : List Leaf := collect [] raw

variable {x y : Leaf} {xs ys : List Leaf}

theorem placePerm (x : Leaf) (ys : List Leaf) : (place x ys).Perm (x :: ys) := by
  induction ys with
  | nil => exact .refl _
  | cons y ys ih =>
    rw [place]
    split
    · exact (ih.cons y).trans (.swap x y ys)
    · exact .refl _

theorem placeSorted (sorted : ys.Pairwise before) (absent : x.vpn ∉ ys.map Leaf.vpn) :
    (place x ys).Pairwise before := by
  induction ys with
  | nil => simp [place]
  | cons y ys ih =>
    obtain ⟨all, prior⟩ := List.pairwise_cons.mp sorted
    have diff : x.vpn ≠ y.vpn := fun eq => absent (by simp [eq])
    have fresh : x.vpn ∉ ys.map Leaf.vpn := fun h => absent (by simp [h])
    rw [place]
    split
    next lt =>
      apply List.pairwise_cons.mpr
      refine ⟨?_, ih prior fresh⟩
      intro z hz
      rcases List.mem_cons.mp ((placePerm x ys).mem_iff.mp hz) with rfl | old
      · exact lt
      · exact all z old
    next ge =>
      have lt := Nat.lt_of_le_of_ne (Nat.le_of_not_gt ge) diff
      refine List.pairwise_cons.mpr ⟨?_, sorted⟩
      intro z hz
      rcases List.mem_cons.mp hz with rfl | old
      · exact lt
      · exact Nat.lt_trans lt (all z old)

theorem collectPerm (raw acc : List Leaf) :
    (collect acc raw).Perm (raw ++ acc) := by
  induction raw generalizing acc with
  | nil => exact .refl _
  | cons x xs ih =>
    change (collect (place x acc) xs).Perm (x :: (xs ++ acc))
    exact (ih _).trans (((placePerm x acc).append_left xs).trans List.perm_middle)

theorem collectSorted (raw acc : List Leaf) (prior : acc.Pairwise before)
    (nd : ((raw ++ acc).map Leaf.vpn).Nodup) :
    (collect acc raw).Pairwise before := by
  induction raw generalizing acc with
  | nil => exact prior
  | cons x xs ih =>
    have clean := List.nodup_cons.mp nd
    have absent : x.vpn ∉ acc.map Leaf.vpn := by
      intro h
      apply clean.1
      exact List.mem_map.mpr (by
        obtain ⟨row, inside, eq⟩ := List.mem_map.mp h
        exact ⟨row, List.mem_append_right _ inside, eq⟩)
    apply ih (place x acc) (placeSorted prior absent)
    have perm : (xs ++ place x acc).Perm (x :: xs ++ acc) :=
      ((placePerm x acc).append_left xs).trans List.perm_middle
    exact nd.perm (perm.symm.map Leaf.vpn)

theorem canonicalPerm (xs : List Leaf) : (canonical xs).Perm xs := by
  simpa [canonical] using collectPerm xs []

theorem canonicalSorted (b : Block) : (canonical b.rows).Pairwise before := by
  apply collectSorted _ _ (by simp)
  simpa using b.unique

theorem exactOrder (a b : Block) (perm : a.rows.Perm b.rows) :
    canonical a.rows = canonical b.rows := by
  have same := (canonicalPerm a.rows).trans (perm.trans (canonicalPerm b.rows).symm)
  exact same.eq_of_pairwise (fun _ _ _ _ lt gt => False.elim (Nat.lt_asymm lt gt))
    (canonicalSorted a) (canonicalSorted b)

-- Same page count and a successful exact comparison in one direction
-- suffice. The implementation need not repeat the walk in reverse.
theorem subsetPerm (nd : xs.Nodup) (size : xs.length = ys.length)
    (subset : xs ⊆ ys) : xs.Perm ys := by
  induction xs generalizing ys with
  | nil =>
    have h := List.eq_nil_of_length_eq_zero size.symm
    rw [h]
  | cons x xs ih =>
    obtain ⟨fresh, tail⟩ := List.nodup_cons.mp nd
    have hit : x ∈ ys := subset (by simp)
    have perm := List.perm_cons_erase hit
    have smaller : xs.length = (ys.erase x).length :=
      Nat.succ.inj (size.trans perm.length_eq)
    refine (List.Perm.cons x (ih tail smaller ?_)).trans perm.symm
    intro y hy
    have diff : y ≠ x := fun eq => fresh (eq ▸ hy)
    exact (List.mem_erase_of_ne diff).mpr (subset (List.mem_cons.mpr (Or.inr hy)))

def Same (a b : Block) : Prop := a.asid = b.asid ∧ a.rows.Perm b.rows

def Matches (a b : Block) : Prop :=
  a.asid = b.asid ∧ a.rows.length = b.rows.length ∧ a.rows ⊆ b.rows

theorem noDuplicates (unique : (xs.map Leaf.vpn).Nodup) : xs.Nodup := by
  induction xs with
  | nil => exact List.nodup_nil
  | cons x xs ih =>
    obtain ⟨absent, tail⟩ := List.nodup_cons.mp unique
    exact List.nodup_cons.mpr ⟨fun h => absent (List.mem_map.mpr ⟨x, h, rfl⟩), ih tail⟩

theorem oneWalk (a b : Block) : Matches a b ↔ Same a b := by
  constructor
  · rintro ⟨eq, size, sub⟩
    exact ⟨eq, subsetPerm (noDuplicates a.unique) size sub⟩
  · rintro ⟨eq, perm⟩
    exact ⟨eq, perm.length_eq, perm.subset⟩

instance relation : Setoid Block where
  r := Same
  iseqv := {
    refl := fun a => ⟨rfl, List.Perm.refl a.rows⟩
    symm := fun h => ⟨h.1.symm, h.2.symm⟩
    trans := fun h g => ⟨h.1.trans g.1, h.2.trans g.2⟩
  }

abbrev VSpace := Quotient relation

def capture (a : Block) : VSpace := Quotient.mk relation a

-- The block has sixteen two-word rows. Clear every word beyond the
-- last emitted pair, including the suffix of a previously full block.
def payload : List Leaf → List Nat
  | [] => []
  | x :: xs => x.vpn :: x.pte :: payload xs

def padded (rows : List Leaf) :=
  payload rows ++ List.replicate (32 - 2 * rows.length) 0

def encode (b : Block) : List Nat :=
  b.asid :: b.rows.length :: padded (canonical b.rows)

theorem payloadSize (xs : List Leaf) : (payload xs).length = 2 * xs.length := by
  induction xs with
  | nil => rfl
  | cons x xs ih => simp [payload, ih, Nat.mul_succ]

theorem fixedSize (a : Block) : (encode a).length = 34 := by
  have bound := a.bound
  simp only [encode, padded, List.length_cons, List.length_append, payloadSize,
    List.length_replicate, (canonicalPerm a.rows).length_eq]
  omega

theorem padInjective (size : xs.length = ys.length) (data : padded xs = padded ys) :
    xs = ys := by
  unfold padded at data
  rw [size] at data
  have eq := List.append_cancel_right data
  clear data
  induction xs generalizing ys with
  | nil => rw [List.eq_nil_of_length_eq_zero size.symm]
  | cons x xs ih =>
    cases ys with
    | nil => contradiction
    | cons y ys =>
      simp only [payload, List.cons.injEq] at eq
      have head : x = y := by
        cases x
        cases y
        simp only [Leaf.mk.injEq]
        exact ⟨eq.1, eq.2.1⟩
      rw [head, ih (Nat.succ.inj size) eq.2.2]

theorem respects {a b : Block} (eq : Same a b) : encode a = encode b := by
  unfold encode
  rw [eq.1, eq.2.length_eq, exactOrder a b eq.2]

theorem faithful {a b : Block} (eq : encode a = encode b) : Same a b := by
  simp only [encode, List.cons.injEq] at eq
  have size : (canonical a.rows).length = (canonical b.rows).length := by
    rw [(canonicalPerm a.rows).length_eq, (canonicalPerm b.rows).length_eq, eq.2.1]
  have rows := padInjective size eq.2.2
  have perm := (canonicalPerm a.rows).symm
  rw [rows] at perm
  exact ⟨eq.1, perm.trans (canonicalPerm b.rows)⟩

def exportWords : VSpace → List Nat :=
  Quotient.lift encode (fun _ _ h => respects h)

theorem exportExact (a b : VSpace) : exportWords a = exportWords b ↔ a = b := by
  refine Quotient.inductionOn₂ a b ?_
  intro x y
  exact ⟨fun h => Quotient.sound (faithful (a := x) (b := y) h), congrArg _⟩

theorem matchesSnapshot (a b : Block) :
    Matches a b ↔ exportWords (capture a) = exportWords (capture b) := by
  rw [oneWalk]
  exact ⟨fun h => respects h, fun h => faithful h⟩

def residents : VSpace → Nat :=
  Quotient.lift (fun b => b.rows.length * 4096) (fun _ _ h => congrArg (· * 4096) h.2.length_eq)

-- The same lemma covers every per-row mixer. Addition in the word ring
-- is independent of the order in which rows were inserted.
def cacheKey (mix : Leaf → Nat) : VSpace → Nat :=
  Quotient.lift (fun b => (b.asid + (b.rows.map mix).sum) % 2^64) (by
    intro a b h
    rw [h.1, (h.2.map mix).sum_nat])

theorem residentCongruence {a b : Block} (eq : Matches a b) :
    residents (capture a) = residents (capture b) :=
  congrArg residents (Quotient.sound ((oneWalk a b).mp eq))

theorem digestCongruence (mix : Leaf → Nat) {a b : Block} (eq : Matches a b) :
    cacheKey mix (capture a) = cacheKey mix (capture b) :=
  congrArg (cacheKey mix) (Quotient.sound ((oneWalk a b).mp eq))

end Mapping
