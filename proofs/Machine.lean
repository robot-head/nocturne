/-
  Boot profiles. The predicates below take the results of byte comparison
  and authenticated store lookup as inputs. They model the admission
  decision, task expansion and selection of live evidence. They do not
  establish that an arbitrary ELF implements its intended semantics.
-/
namespace Machine

structure Plan where
  isa : Nat
  harts : Nat
  access : Nat
  display : Bool
  keyboard : Bool
  -- Zero denotes an offline machine. Positive values label distinct
  -- canonical origin byte strings in the signed package.
  origin : Nat
  -- Nonzero labels name distinct canonical worker descriptions.
  service : Nat
  -- An EFI entry is separate from a direct Multiboot launch.
  firmware : Bool
  deriving DecidableEq

def legal (p : Plan) : Prop :=
  1 ≤ p.isa ∧ p.isa ≤ 3 ∧ 1 ≤ p.harts ∧ p.harts ≤ 4 ∧ p.access ≤ 2 ∧
  (p.isa = 1 ∨ p.harts = 1) ∧ (p.keyboard = true → p.display = true) ∧
  (p.firmware = true → p.isa = 3 ∧ p.display = false ∧ p.origin = 0)

instance (p : Plan) : Decidable (legal p) := by unfold legal; infer_instance

-- VPKG v1 uses the bit positions in astral/machine.
def required (p : Plan) : Nat :=
  (7 <<< 44) ||| (7 <<< 35) ||| (1 <<< 23) ||| (1 <<< 8) |||
  (if p.isa = 1 then 1 <<< 11 else 1 <<< 10) |||
  (if p.origin = 0 then 0 else (1 <<< 16) ||| (1 <<< 9)) |||
  (if p.keyboard then 1 <<< 27 else 0) |||
  (if p.display then
    (1 <<< 26) ||| (1 <<< 9) ||| (if p.isa = 1 then 0 else 1 <<< 2)
   else 0) |||
  (if p.access = 0 then 0 else
   (1 <<< 9) ||| (1 <<< 13) ||| (if p.access = 2 then 1 <<< 14 else 0))

def covers (need owner publisher : Nat) : Bool :=
  (need &&& (owner &&& publisher)) == need

def accept (p : Plan) (declared owner publisher : Nat) : Bool :=
  decide (legal p) && (declared == required p) && covers declared owner publisher

theorem parameters {p : Plan} {d o k : Nat} (ok : accept p d o k = true) :
    legal p ∧ d = required p ∧ (d &&& (o &&& k)) = d := by
  simp only [accept, covers, Bool.and_eq_true, decide_eq_true_eq, beq_iff_eq] at ok
  exact ⟨ok.1.1,ok.1.2,ok.2⟩

theorem bothPrincipals {p : Plan} {d o k i : Nat} (ok : accept p d o k = true)
    (needed : (required p).testBit i = true) :
    o.testBit i = true ∧ k.testBit i = true := by
  obtain ⟨_, rfl, eq⟩ := parameters ok
  have bit := congrArg (fun n : Nat => n.testBit i) eq
  simpa only [Nat.testBit_and, needed, Bool.true_and, Bool.and_eq_true] using bit

theorem explicitBoot {p : Plan} {d o k : Nat} (ok : accept p d o k = true) :
    o.testBit 46 = true ∧ k.testBit 46 = true := by
  apply bothPrincipals ok
  simp [required, Nat.testBit_or]
  exact Or.inl (Or.inl (Or.inl (Or.inl (Or.inl (by decide)))))

theorem diskDma {p : Plan} {d o k : Nat} (ok : accept p d o k = true)
    (volume : p.access ≠ 0) : o.testBit 9 = true ∧ k.testBit 9 = true := by
  apply bothPrincipals ok
  simp [required, volume, Nat.testBit_or]
  exact Or.inr (Or.inl (by decide))

theorem diskless {p : Plan} {d o k : Nat} (ok : accept p d o k = true)
    (none : p.access = 0) :
    d.testBit 9 = (p.display || decide (p.origin ≠ 0)) ∧ d.testBit 13 = false ∧ d.testBit 14 = false := by
  rw [(parameters ok).2.1]
  by_cases rv : p.isa = 1 <;> by_cases offline : p.origin = 0 <;> cases keys : p.keyboard <;> cases screen : p.display <;>
    simp [required, none, rv, screen, keys, offline] <;> decide

theorem screenAccess {p : Plan} {d o k : Nat} (ok : accept p d o k = true) :
    d.testBit 26 = p.display ∧ d.testBit 2 = (p.display && decide (p.isa ≠ 1)) := by
  rw [(parameters ok).2.1]
  by_cases rv : p.isa = 1 <;> by_cases none : p.access = 0 <;>
    by_cases write : p.access = 2 <;> by_cases offline : p.origin = 0 <;> cases keys : p.keyboard <;> cases screen : p.display <;>
    simp [required, none, write, rv, screen, keys, offline] <;> decide

theorem keyboardAccess {p : Plan} {d o k : Nat} (ok : accept p d o k = true) :
    d.testBit 27 = p.keyboard := by
  rw [(parameters ok).2.1]
  by_cases rv : p.isa = 1 <;> by_cases none : p.access = 0 <;>
    by_cases write : p.access = 2 <;> by_cases offline : p.origin = 0 <;> cases keys : p.keyboard <;> cases screen : p.display <;>
    simp [required, none, write, rv, screen, keys, offline] <;> decide

theorem keyboardGrant {p : Plan} {d o k : Nat} (ok : accept p d o k = true)
    (keys : p.keyboard = true) : o.testBit 27 = true ∧ k.testBit 27 = true := by
  apply bothPrincipals ok
  rw [← (parameters ok).2.1, keyboardAccess ok, keys]

theorem keyboardDisplay {p : Plan} {d o k : Nat} (ok : accept p d o k = true)
    (keys : p.keyboard = true) : p.display = true :=
  (parameters ok).1.2.2.2.2.2.2.1 keys

theorem firmwareTarget {p : Plan} {d o k : Nat} (ok : accept p d o k = true)
    (efi : p.firmware = true) :
    p.isa = 3 ∧ p.harts = 1 ∧ p.display = false ∧ p.keyboard = false ∧ p.origin = 0 := by
  obtain ⟨isa, screen, offline⟩ := (parameters ok).1.2.2.2.2.2.2.2 efi
  have one := (parameters ok).1.2.2.2.2.2.1.resolve_left (by omega)
  refine ⟨isa, one, screen, ?_, offline⟩
  cases h : p.keyboard
  · rfl
  · have := keyboardDisplay ok h
    simp [screen] at this

theorem displayGrant {p : Plan} {d o k : Nat} (ok : accept p d o k = true)
    (screen : p.display = true) : o.testBit 26 = true ∧ k.testBit 26 = true := by
  apply bothPrincipals ok
  rw [← (parameters ok).2.1, (screenAccess ok).1, screen]

theorem displayDma {p : Plan} {d o k : Nat} (ok : accept p d o k = true)
    (screen : p.display = true) : o.testBit 9 = true ∧ k.testBit 9 = true := by
  by_cases volume : p.access = 0
  · apply bothPrincipals ok
    simp [← (parameters ok).2.1, (diskless ok volume).1, screen]
  · exact diskDma ok volume

theorem brokerAccess {p : Plan} {d o k : Nat} (ok : accept p d o k = true) :
    d.testBit 16 = decide (p.origin ≠ 0) := by
  rw [(parameters ok).2.1]
  by_cases rv : p.isa = 1 <;> by_cases none : p.access = 0 <;>
    by_cases write : p.access = 2 <;> by_cases offline : p.origin = 0 <;>
    cases keys : p.keyboard <;> cases screen : p.display <;> simp [required, rv, none, write, screen, keys, offline] <;> decide

theorem brokerGrant {p : Plan} {d o k : Nat} (ok : accept p d o k = true)
    (online : p.origin ≠ 0) : o.testBit 16 = true ∧ k.testBit 16 = true := by
  apply bothPrincipals ok
  rw [← (parameters ok).2.1, brokerAccess ok]
  simp [online]

theorem brokerDma {p : Plan} {d o k : Nat} (ok : accept p d o k = true)
    (online : p.origin ≠ 0) : o.testBit 9 = true ∧ k.testBit 9 = true := by
  by_cases volume : p.access = 0
  · apply bothPrincipals ok
    rw [← (parameters ok).2.1, (diskless ok volume).1]
    simp [online]
  · exact diskDma ok volume

theorem vectorState {p : Plan} {d o k : Nat} (ok : accept p d o k = true)
    (screen : p.display = true) (simd : p.isa ≠ 1) :
    o.testBit 2 = true ∧ k.testBit 2 = true := by
  apply bothPrincipals ok
  rw [← (parameters ok).2.1, (screenAccess ok).2]
  simp [screen, simd]

theorem boardInterface {p : Plan} {d o k : Nat} (ok : accept p d o k = true) :
    d.testBit 11 = decide (p.isa = 1) ∧ d.testBit 10 = decide (p.isa ≠ 1) := by
  rw [(parameters ok).2.1]
  by_cases rv : p.isa = 1 <;> by_cases none : p.access = 0 <;>
    by_cases write : p.access = 2 <;> by_cases offline : p.origin = 0 <;> cases keys : p.keyboard <;> cases screen : p.display <;>
    simp [required, rv, none, write, screen, keys, offline] <;> decide

theorem noExtraHarts {p : Plan} {d o k : Nat} (ok : accept p d o k = true)
    (other : p.isa ≠ 1) : p.harts = 1 := by
  exact (parameters ok).1.2.2.2.2.2.1.resolve_left other

theorem diskRead {p : Plan} {d o k : Nat} (ok : accept p d o k = true)
    (volume : p.access ≠ 0) : o.testBit 13 = true ∧ k.testBit 13 = true := by
  apply bothPrincipals ok
  simp [required, volume, Nat.testBit_or]
  exact Or.inr (Or.inl (by decide))

theorem diskWrite {p : Plan} {d o k : Nat} (ok : accept p d o k = true)
    (write : p.access = 2) :
    o.testBit 14 = true ∧ k.testBit 14 = true := by
  apply bothPrincipals ok
  simp [required, write, Nat.testBit_or]
  exact Or.inr (by decide)

theorem noImplicitWrite {p : Plan} {d o k : Nat} (ok : accept p d o k = true)
    (readonly : p.access < 2) : d.testBit 14 = false := by
  rw [(parameters ok).2.1]
  have small : p.access = 0 ∨ p.access = 1 := by omega
  rcases small with h | h <;> by_cases rv : p.isa = 1 <;>
    by_cases offline : p.origin = 0 <;> cases keys : p.keyboard <;> cases screen : p.display <;> simp [required, h, rv, screen, keys, offline] <;> decide

-- The image builder places the two checked 1.25 MiB expansions two
-- mebibytes apart. Every other byte of the loadable extent is zero.
abbrev Bytes := Nat → Nat

def expand (client worker : Bytes) (i : Nat) : Nat :=
  if i < 0x140000 then client i else
  if i < 0x200000 then 0 else
  if i < 0x340000 then worker (i - 0x200000) else 0

theorem privateClient (c w : Bytes) {i : Nat} (inside : i < 0x140000) :
    expand c w i = c i := by simp [expand, inside]

theorem clearedGap (c w : Bytes) {i : Nat} (lo : 0x140000 ≤ i) (hi : i < 0x200000) :
    expand c w i = 0 := by simp [expand, Nat.not_lt.mpr lo, hi]

theorem privateWorker (c w : Bytes) {i : Nat} (inside : i < 0x140000) :
    expand c w (0x200000 + i) = w i := by
  have a : ¬ 0x200000 + i < 0x140000 := by omega
  have b : ¬ 0x200000 + i < 0x200000 := by omega
  have d : 0x200000 + i < 0x340000 := by omega
  simp [expand, a, b, d]

theorem taskEquality {a b c d : Bytes} (same : expand a b = expand c d)
    {i : Nat} (inside : i < 0x140000) : a i = c i ∧ b i = d i := by
  constructor
  · simpa [privateClient a b inside, privateClient c d inside] using congrFun same i
  · simpa [privateWorker a b inside, privateWorker c d inside] using congrFun same (0x200000 + i)

structure Selection where
  root : Nat
  epoch : Nat
  deriving DecidableEq

def live (audited selected : Selection) (signed request : Plan) : Bool :=
  (audited == selected) && (signed == request)

theorem currentOnly {a b : Selection} {p q : Plan} (h : live a b p q = true) :
    a.root = b.root ∧ a.epoch = b.epoch ∧ p = q := by
  simp only [live, Bool.and_eq_true, beq_iff_eq] at h
  exact ⟨congrArg Selection.root h.1, congrArg Selection.epoch h.1, h.2⟩

theorem screenChange {a b : Selection} {p q : Plan} (different : p.display ≠ q.display) :
    live a b p q = false := by
  cases h : live a b p q
  · rfl
  · exact False.elim (different (congrArg Plan.display (currentOnly h).2.2))

theorem keyboardChange {a b : Selection} {p q : Plan} (different : p.keyboard ≠ q.keyboard) :
    live a b p q = false := by
  cases h : live a b p q
  · rfl
  · exact False.elim (different (congrArg Plan.keyboard (currentOnly h).2.2))

theorem originChange {a b : Selection} {p q : Plan} (different : p.origin ≠ q.origin) :
    live a b p q = false := by
  cases h : live a b p q
  · rfl
  · exact False.elim (different (congrArg Plan.origin (currentOnly h).2.2))

theorem firmwareChange {a b : Selection} {p q : Plan} (different : p.firmware ≠ q.firmware) :
    live a b p q = false := by
  cases h : live a b p q
  · rfl
  · exact False.elim (different (congrArg Plan.firmware (currentOnly h).2.2))

theorem serviceChange {a b : Selection} {p q : Plan} (different : p.service ≠ q.service) :
    live a b p q = false := by
  cases h : live a b p q
  · rfl
  · exact False.elim (different (congrArg Plan.service (currentOnly h).2.2))

theorem serviceAuthority (p : Plan) (label : Nat) :
    required {p with service := label} = required p := by
  rfl

theorem rollbackRechecks {a b : Selection} {p q : Plan} (later : a.epoch < b.epoch) :
    live a b p q = false := by
  cases h : live a b p q
  · rfl
  · exact False.elim (Nat.ne_of_lt later (currentOnly h).2.1)

end Machine
