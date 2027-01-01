/-
  Capability derivation and revocation in nucleus/src/cdt.ves.
  Masks denote sets of bit positions. Serial numbers are natural numbers
  with the same upper bound as the checked u64 counter. Only live rows
  have meaning. The allocator may choose any empty nonzero slot.
-/
namespace Lineage

abbrev Mask := Nat → Prop

structure Key where
  region : Nat
  slot : Nat
  epoch : Nat

structure Request where
  owner : Nat
  pages : Mask
  rights : Mask
  untyped : Bool

structure Node extends Request where
  epoch : Nat
  parent : Nat
  ancestors : Mask

structure Tree where
  region : Nat
  serial : Nat
  live : Mask
  node : Nat → Node
  delegated : Nat → Mask

def initial (region owner : Nat) (pages rights : Mask) : Tree :=
  let root : Node := ⟨⟨owner, pages, rights, true⟩, 1, 0, fun _ => False⟩
  ⟨region, 1, fun i => i = 0, fun _ => root, fun _ _ => False⟩

def Present (t : Tree) (k : Key) : Prop :=
  k.region = t.region ∧ k.slot < 64 ∧ t.live k.slot ∧ (t.node k.slot).epoch = k.epoch

def Authorized (t : Tree) (actor : Nat) (k : Key) : Prop :=
  Present t k ∧ actor ≠ 0 ∧ actor = (t.node k.slot).owner

def Edge (t : Tree) (i p : Nat) : Prop :=
  t.live i ∧ i ≠ 0 ∧ (t.node i).parent = p

inductive Path (t : Tree) : Nat → Nat → Prop where
  | direct {i p} : Edge t i p → Path t i p
  | next {i p a} : Edge t i p → Path t p a → Path t i a

structure Below (child ancestor : Node) : Prop where
  older : ancestor.epoch < child.epoch
  pages : ∀ x, child.pages x → ancestor.pages x
  rights : ∀ x, child.rights x → ancestor.rights x
  inheritBits : ∀ a, ancestor.ancestors a → child.ancestors a

structure Row (t : Tree) (i : Nat) : Prop where
  bound : i < 64
  owner : (t.node i).owner ≠ 0
  serial : (t.node i).epoch ≤ t.serial
  chain : ∀ a, (t.node i).ancestors a ↔
    i ≠ 0 ∧ ((t.node i).parent = a ∨ (t.node (t.node i).parent).ancestors a)
  incl : ∀ a, (t.node i).ancestors a → t.live a ∧ Below (t.node i) (t.node a)

structure Safe (t : Tree) : Prop where
  root : t.live 0
  max : t.serial < 2^64
  row : ∀ i, t.live i → Row t i
  disjoint : ∀ i j p, Edge t i p → Edge t j p → i ≠ j →
    ∀ x, (t.node i).pages x → ¬ (t.node j).pages x
  exactMask : ∀ p, t.live p → ∀ x, t.delegated p x ↔
    ∃ i, Edge t i p ∧ (t.node i).pages x

variable {t : Tree} {i j p a n actor : Nat} {k child : Key} {r : Request}

theorem parent (s : Safe t) (e : Edge t i p) :
    (t.node i).ancestors p ∧ t.live p ∧ Below (t.node i) (t.node p) := by
  have row := s.row i e.1
  have bit := (row.chain p).mpr ⟨e.2.1, Or.inl e.2.2⟩
  exact ⟨bit, row.incl p bit⟩

theorem pathSound (s : Safe t) (h : Path t i a) :
    t.live i ∧ (t.node i).ancestors a := by
  induction h with
  | direct e => exact ⟨e.1, (parent s e).1⟩
  | next e _ ih => exact ⟨e.1, (parent s e).2.2.inheritBits _ ih.2⟩

theorem pathComplete (s : Safe t) (live : t.live i) (h : (t.node i).ancestors a) :
    Path t i a := by
  suffices ∀ m j, (t.node j).epoch ≤ m → t.live j → (t.node j).ancestors a → Path t j a from
    this _ i (Nat.le_refl _) live h
  intro m
  induction m with
  | zero =>
    intro j limit alive bit
    exact False.elim (Nat.not_lt_zero _ (Nat.lt_of_lt_of_le
      ((s.row j alive).incl a bit).2.older limit))
  | succ m ih =>
    intro j limit alive bit
    obtain ⟨nz, next⟩ := ((s.row j alive).chain a).mp bit
    cases next with
    | inl eq => exact .direct ⟨alive, nz, eq⟩
    | inr prior =>
      have edge : Edge t j (t.node j).parent := ⟨alive, nz, rfl⟩
      obtain ⟨_, active, earlier⟩ := parent s edge
      have smaller := Nat.lt_of_lt_of_le earlier.older limit
      exact .next edge (ih _ (Nat.le_of_lt_succ smaller) active prior)

theorem attenuation (s : Safe t) (h : Path t i a) :
    t.live a ∧ Below (t.node i) (t.node a) := by
  obtain ⟨alive, bit⟩ := pathSound s h
  exact (s.row i alive).incl a bit

theorem acyclic (s : Safe t) (i : Nat) : ¬ Path t i i :=
  fun h => Nat.lt_irrefl _ (attenuation s h).2.older

theorem rootSafe (region owner : Nat) (pages rights : Mask) (valid : owner ≠ 0) :
    Safe (initial region owner pages rights) := by
  refine ⟨rfl, (show 1 < 2^64 by decide), ?_, ?_, ?_⟩
  · intro i hi
    change i = 0 at hi
    subst i
    exact ⟨by decide, valid, Nat.le_refl _, fun a => ⟨False.elim, fun h => h.1 rfl⟩,
      fun _ h => False.elim h⟩
  · intro i j p hi
    exact False.elim (hi.2.1 hi.1)
  · intro p _ x
    constructor
    · exact False.elim
    · rintro ⟨i, edge, _⟩
      exact edge.2.1 edge.1

-- The kind and one-page checks for concrete objects can only restrict this
-- relation. All parent requests require a live untyped donor.
structure Grant (t : Tree) (actor : Nat) (k : Key) (n : Nat) (r : Request) : Prop where
  donor : Authorized t actor k
  untyped : (t.node k.slot).untyped = true
  free : ¬ t.live n
  bound : n < 64
  room : t.serial + 1 < 2^64
  owner : r.owner ≠ 0
  pages : ∀ x, r.pages x → (t.node k.slot).pages x ∧ ¬ t.delegated k.slot x
  rights : ∀ x, r.rights x → (t.node k.slot).rights x

def mint (t : Tree) (p : Nat) (r : Request) : Node :=
  ⟨r, t.serial + 1, p, fun a => p = a ∨ (t.node p).ancestors a⟩

def grow (t : Tree) (p n : Nat) (r : Request) : Tree :=
  ⟨t.region, t.serial + 1, fun i => i = n ∨ t.live i,
    fun i => if i = n then mint t p r else t.node i,
    fun i x => i ≠ n ∧ (t.delegated i x ∨ (i = p ∧ r.pages x))⟩

theorem freshKey (g : Grant t actor k n r) :
    Authorized (grow t k.slot n r) r.owner ⟨t.region, n, t.serial + 1⟩ := by
  refine ⟨⟨rfl, g.bound, Or.inl rfl, ?_⟩, g.owner, ?_⟩ <;> simp [grow, mint]

theorem oldRow (s : Safe t) (g : Grant t actor k n r) (hi : t.live i) :
    Row (grow t k.slot n r) i := by
  have row := s.row i hi
  have diff : i ≠ n := fun e => g.free (e ▸ hi)
  have same : (grow t k.slot n r).node i = t.node i := by simp [grow, diff]
  refine ⟨row.bound, same.symm ▸ row.owner, ?_, ?_, ?_⟩
  · rw [same]
    exact Nat.le_succ_of_le row.serial
  · intro a
    rw [same, row.chain]
    by_cases root : i = 0
    · simp [root]
    · have live := (parent s (show Edge t i (t.node i).parent from ⟨hi, root, rfl⟩)).2.1
      have other : (t.node i).parent ≠ n := fun e => g.free (e ▸ live)
      simp [grow, other]
  · intro a bit
    rw [same] at bit
    obtain ⟨active, incl⟩ := row.incl a bit
    have other : a ≠ n := fun e => g.free (e ▸ active)
    refine ⟨Or.inr active, ?_⟩
    rw [same]
    simpa [grow, other] using incl

theorem newRow (s : Safe t) (g : Grant t actor k n r) :
    Row (grow t k.slot n r) n := by
  have live := g.donor.1.2.2.1
  have row := s.row _ live
  have nz : n ≠ 0 := fun e => g.free (e.symm ▸ s.root)
  have old : k.slot ≠ n := fun e => g.free (e ▸ live)
  have same : (grow t k.slot n r).node n = mint t k.slot r := by simp [grow]
  refine ⟨g.bound, ?_, ?_, ?_, ?_⟩
  · rw [same]
    exact g.owner
  · rw [same]
    exact Nat.le_refl _
  · intro a
    simp [grow, mint, old, nz]
  · intro a bit
    rw [same] at bit
    have now : t.live a := by
      cases bit with
      | inl e => exact e ▸ live
      | inr b => exact (row.incl _ b).1
    have other : a ≠ n := fun e => g.free (e ▸ now)
    refine ⟨Or.inr now, ?_⟩
    rw [same, show (grow t k.slot n r).node a = t.node a by simp [grow, other]]
    refine ⟨Nat.lt_succ_of_le (s.row a now).serial, ?_, ?_, ?_⟩
    · intro x hx
      have hp := (g.pages x hx).1
      cases bit with
      | inl e => exact e ▸ hp
      | inr b => exact (row.incl _ b).2.pages x hp
    · intro x hx
      have hp := g.rights x hx
      cases bit with
      | inl e => exact e ▸ hp
      | inr b => exact (row.incl _ b).2.rights x hp
    · intro b hb
      apply Or.inr
      cases bit with
      | inl e => exact e.symm ▸ hb
      | inr prev => exact (row.incl _ prev).2.inheritBits b hb

theorem growEdge (e : Edge (grow t k.slot n r) i p) :
    (i = n ∧ k.slot = p) ∨ Edge t i p := by
  by_cases isnew : i = n
  · exact Or.inl ⟨isnew, by simpa [grow, isnew, mint] using e.2.2⟩
  · exact Or.inr ⟨e.1.resolve_left isnew, e.2.1, by simpa [grow, isnew] using e.2.2⟩

theorem unchanged (g : Grant t actor k n r) (h : t.live i) :
    (grow t k.slot n r).node i = t.node i := by
  have diff : i ≠ n := fun e => g.free (e ▸ h)
  simp [grow, diff]

theorem noOverlap (s : Safe t) (g : Grant t actor k n r) (e : Edge t i k.slot) :
    ∀ x, (t.node i).pages x → ¬ r.pages x := by
  intro x old new
  exact (g.pages x new).2 ((s.exactMask k.slot g.donor.1.2.2.1 x).mpr ⟨i, e, old⟩)

theorem growSafe (s : Safe t) (g : Grant t actor k n r) :
    Safe (grow t k.slot n r) := by
  have fresh : (grow t k.slot n r).node n = mint t k.slot r := by simp [grow]
  have nz : n ≠ 0 := fun e => g.free (e.symm ▸ s.root)
  refine ⟨Or.inr s.root, g.room, ?_, ?_, ?_⟩
  · intro i hi
    cases hi with
    | inl e => exact e.symm ▸ newRow s g
    | inr h => exact oldRow s g h
  · intro i j p ei ej diff x xi xj
    rcases growEdge ei with ⟨rfl, rfl⟩ | oldi
    · rw [fresh] at xi
      have oldj := (growEdge ej).resolve_left (fun h => diff h.1.symm)
      rw [unchanged g oldj.1] at xj
      exact noOverlap s g oldj x xj xi
    · rw [unchanged g oldi.1] at xi
      rcases growEdge ej with ⟨rfl, rfl⟩ | oldj
      · rw [fresh] at xj
        exact noOverlap s g oldi x xi xj
      · rw [unchanged g oldj.1] at xj
        exact s.disjoint _ _ _ oldi oldj diff x xi xj
  · intro p hp x
    constructor
    · rintro ⟨diff, spent | ⟨rfl, h⟩⟩
      · have live := hp.resolve_left diff
        obtain ⟨i, e, xi⟩ := (s.exactMask p live x).mp spent
        have same := unchanged g e.1
        exact ⟨i, ⟨Or.inr e.1, e.2.1, by rw [same, e.2.2]⟩, by rw [same]; exact xi⟩
      · exact ⟨n, ⟨Or.inl rfl, nz, by rw [fresh]; rfl⟩, by rw [fresh]; exact h⟩
    · rintro ⟨i, e, xi⟩
      rcases growEdge e with ⟨rfl, rfl⟩ | old
      · rw [fresh] at xi
        exact ⟨fun e => g.free (e ▸ g.donor.1.2.2.1), Or.inr ⟨rfl, xi⟩⟩
      · have live := (parent s old).2.1
        rw [unchanged g old.1] at xi
        exact ⟨fun e => g.free (e ▸ live), Or.inl ((s.exactMask p live x).mpr ⟨i, old, xi⟩)⟩

structure Revoke (t : Tree) (actor : Nat) (k child : Key) (available : Mask) : Prop where
  donor : Authorized t actor k
  valid : Present t child
  edge : Edge t child.slot k.slot
  returned : ∀ x, (t.node child.slot).pages x → available x

def prune (t : Tree) (p n : Nat) : Tree :=
  ⟨t.region, t.serial, fun i => t.live i ∧ i ≠ n ∧ ¬ (t.node i).ancestors n, t.node,
    fun i x => t.delegated i x ∧ ¬ (i = p ∧ (t.node n).pages x)⟩

variable {available : Mask}

theorem exactCut (s : Safe t) (h : t.live i) :
    (prune t p n).live i ↔ i ≠ n ∧ ¬ Path t i n := by
  constructor
  · exact fun h => ⟨h.2.1, fun path => h.2.2 (pathSound s path).2⟩
  · exact fun pair => ⟨h, pair.1, fun bit => pair.2 (pathComplete s h bit)⟩

theorem noLoan (s : Safe t) (cut : Revoke t actor k child available)
    (h : t.live i) (removed : ¬ (prune t k.slot child.slot).live i) :
    ∀ x, (t.node i).pages x → available x := by
  intro x hx
  by_cases same : i = child.slot
  · exact cut.returned x (same ▸ hx)
  · have below : Path t i child.slot := by
      apply Classical.byContradiction
      intro miss
      exact removed ((exactCut s h).mpr ⟨same, miss⟩)
    exact cut.returned x ((attenuation s below).2.pages x hx)

theorem keptAbove (s : Safe t) (h : (prune t p n).live i) (bit : (t.node i).ancestors a) :
    (prune t p n).live a := by
  obtain ⟨live, incl⟩ := (s.row i h.1).incl a bit
  exact ⟨live, fun e => h.2.2 (e ▸ bit), fun b => h.2.2 (incl.inheritBits _ b)⟩

theorem donorSurvives (s : Safe t) (cut : Revoke t actor k child available) :
    Authorized (prune t k.slot child.slot) actor k := by
  obtain ⟨⟨region, bound, live, epoch⟩, nonzero, same⟩ := cut.donor
  have older := (parent s cut.edge).2.2.older
  refine ⟨⟨region, bound, ⟨live, ?_, ?_⟩, epoch⟩, nonzero, same⟩
  · intro eq
    rw [eq] at older
    exact Nat.lt_irrefl _ older
  · intro bit
    have newer := ((s.row _ live).incl _ bit).2.older
    exact Nat.lt_asymm older newer

theorem pruneEdge (e : Edge (prune t p n) i j) : Edge t i j :=
  ⟨e.1.1, e.2⟩

theorem preservedEdge (s : Safe t) (h : (prune t p n).live j)
    (e : Edge t i j) (ne : i ≠ n) : Edge (prune t p n) i j := by
  refine ⟨⟨e.1, ne, ?_⟩, e.2⟩
  intro bit
  have alternatives := (((s.row i e.1).chain n).mp bit).2
  rw [e.2.2] at alternatives
  exact alternatives.elim h.2.1 h.2.2

theorem pruneSafe (s : Safe t) (cut : Revoke t actor k child available) :
    Safe (prune t k.slot child.slot) := by
  refine ⟨⟨s.root, Ne.symm cut.edge.2.1, ?_⟩, s.max, ?_, ?_, ?_⟩
  · exact fun bit => (((s.row 0 s.root).chain _).mp bit).1 rfl
  · intro i hi
    have row := s.row i hi.1
    exact ⟨row.bound, row.owner, row.serial, row.chain,
      fun a bit => ⟨keptAbove s hi bit, (row.incl a bit).2⟩⟩
  · intro i j p ei ej
    exact s.disjoint i j p (pruneEdge ei) (pruneEdge ej)
  · intro p hp x
    constructor
    · rintro ⟨spent, outside⟩
      obtain ⟨i, edge, page⟩ := (s.exactMask _ hp.1 x).mp spent
      have diff : i ≠ child.slot := by
        intro same
        have link := edge.2.2
        rw [same, cut.edge.2.2] at link
        exact outside ⟨link.symm, same ▸ page⟩
      exact ⟨i, preservedEdge s hp edge diff, page⟩
    · rintro ⟨i, edge, page⟩
      have old := pruneEdge edge
      refine ⟨(s.exactMask p hp.1 x).mpr ⟨i, old, page⟩, ?_⟩
      rintro ⟨rfl, overlap⟩
      exact s.disjoint _ _ _ old cut.edge edge.1.2.1 x page overlap

theorem reclaimed (t : Tree) (p n : Nat) :
    ∀ x, (t.node n).pages x → ¬ (prune t p n).delegated p x := by
  intro x page after
  exact after.2 ⟨rfl, page⟩

theorem revoked (t : Tree) (p : Nat) (child : Key) :
    ¬ Present (prune t p child.slot) child :=
  fun after => after.2.2.1.2.1 rfl

-- A run records only successful operations. Failed operations leave the
-- old tree intact. A history can start at any well-formed checkpoint.
inductive Run (start : Tree) : Tree → Prop where
  | empty : Run start start
  | grant {before actor key slot request} :
      Run start before → Grant before actor key slot request →
      Run start (grow before key.slot slot request)
  | revoke {before actor key child available} :
      Run start before → Revoke before actor key child available →
      Run start (prune before key.slot child.slot)

variable {start finish : Tree}

theorem invariant (s : Safe start) (history : Run start finish) : Safe finish := by
  induction history with
  | empty => exact s
  | grant _ g ih => exact growSafe ih g
  | revoke _ cut ih => exact pruneSafe ih cut

theorem monotone (history : Run start finish) : start.serial ≤ finish.serial := by
  induction history with
  | empty => exact Nat.le_refl _
  | grant _ _ ih => exact Nat.le_succ_of_le ih
  | revoke _ _ ih => exact ih

theorem grantOrigin (g : Grant t actor k n r) (key : Key)
    (present : Present (grow t k.slot n r) key) :
    Present t key ∨ key = ⟨t.region, n, t.serial + 1⟩ := by
  obtain ⟨region, bound, live, epoch⟩ := present
  by_cases eq : key.slot = n
  · have ep : t.serial + 1 = key.epoch := by simpa [grow, mint, eq] using epoch
    change key.region = t.region at region
    rw [← region, ← eq, ep]
    exact Or.inr rfl
  · have old := live.resolve_left eq
    rw [unchanged g old] at epoch
    exact Or.inl ⟨region, bound, old, epoch⟩

theorem pruneOrigin (key : Key) (h : Present (prune t p n) key) : Present t key :=
  ⟨h.1, h.2.1, h.2.2.1.1, h.2.2.2⟩

-- A present selector is either inherited from the start of the history,
-- or was issued by an authorized grant in a reachable predecessor.
theorem provenance (history : Run start finish) (key : Key) (h : Present finish key) :
    Present start key ∨ ∃ before actor donor request,
      Run start before ∧ Grant before actor donor key.slot request ∧
      key.region = before.region ∧ key.epoch = before.serial + 1 := by
  induction history with
  | empty => exact Or.inl h
  | grant history g ih =>
    rcases grantOrigin g key h with old | rfl
    · exact ih old
    · exact Or.inr ⟨_, _, _, _, history, g, rfl, rfl⟩
  | revoke _ _ ih => exact ih (pruneOrigin key h)

theorem noResurrection (history : Run start finish) (key : Key)
    (old : key.epoch ≤ start.serial) (gone : ¬ Present start key) : ¬ Present finish key := by
  intro present
  rcases provenance history key present with original | ⟨before, _, _, _, prior, _, _, eq⟩
  · exact gone original
  · rw [eq] at old
    exact Nat.not_succ_le_self _ (Nat.le_trans old (monotone prior))

theorem revokedForever (s : Safe t) (cut : Revoke t actor k child available)
    (key : Key) (present : Present t key) (below : key.slot = child.slot ∨ Path t key.slot child.slot)
    (history : Run (prune t k.slot child.slot) finish) :
    Safe finish ∧ ¬ Present finish key := by
  refine ⟨invariant (pruneSafe s cut) history, ?_⟩
  have live := present.2.2.1
  have old : key.epoch ≤ t.serial := present.2.2.2 ▸ (s.row key.slot live).serial
  apply noResurrection history key old
  intro after
  have survivor := (exactCut s live).mp after.2.2.1
  exact below.elim survivor.1 survivor.2

theorem uniqueOwner (left : Authorized t i k) (right : Authorized t j k) : i = j :=
  left.2.2.trans right.2.2.symm

theorem bootAuthority (region owner : Nat) (pages rights : Mask) (valid : owner ≠ 0)
    (history : Run (initial region owner pages rights) finish)
    (auth : Authorized finish actor k) :
    k.slot < 64 ∧ k.epoch < 2^64 ∧ ¬ Path finish k.slot k.slot := by
  have s := invariant (rootSafe region owner pages rights valid) history
  have epoch := (s.row k.slot auth.1.2.2.1).serial
  rw [auth.1.2.2.2] at epoch
  exact ⟨auth.1.2.1, Nat.lt_of_le_of_lt epoch s.max, acyclic s _⟩

theorem rooted (s : Safe t) (live : t.live i) (nz : i ≠ 0) : Path t i 0 := by
  suffices ∀ m j, (t.node j).epoch ≤ m → t.live j → j ≠ 0 → Path t j 0 from
    this _ i (Nat.le_refl _) live nz
  intro m
  induction m with
  | zero =>
    intro j bound hj ne
    have edge : Edge t j (t.node j).parent := ⟨hj, ne, rfl⟩
    exact False.elim (Nat.not_lt_zero _ (Nat.lt_of_lt_of_le (parent s edge).2.2.older bound))
  | succ m ih =>
    intro j bound hj ne
    have edge : Edge t j (t.node j).parent := ⟨hj, ne, rfl⟩
    by_cases atRoot : (t.node j).parent = 0
    · exact .direct ⟨hj, ne, atRoot⟩
    · obtain ⟨_, active, earlier⟩ := parent s edge
      exact .next edge (ih _ (Nat.le_of_lt_succ (Nat.lt_of_lt_of_le earlier.older bound))
        active atRoot)

theorem rootUnchanged (s : Safe start) (history : Run start finish) :
    finish.node 0 = start.node 0 := by
  induction history with
  | empty => rfl
  | grant prior g ih => exact (unchanged g (invariant s prior).root).trans ih
  | revoke _ _ ih => exact ih

theorem noAmplification (region owner : Nat) (pages rights : Mask) (valid : owner ≠ 0)
    (history : Run (initial region owner pages rights) finish) (auth : Authorized finish actor k) :
    (∀ x, (finish.node k.slot).pages x → pages x) ∧
    (∀ x, (finish.node k.slot).rights x → rights x) := by
  have initialSafe := rootSafe region owner pages rights valid
  have eq := rootUnchanged initialSafe history
  by_cases root : k.slot = 0
  · rw [root, eq]
    exact ⟨fun _ h => h, fun _ h => h⟩
  · have safe := invariant initialSafe history
    have below := (attenuation safe (rooted safe auth.1.2.2.1 root)).2
    rw [eq] at below
    exact ⟨below.pages, below.rights⟩

end Lineage
