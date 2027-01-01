/-
  Logical clocks and the durable queue. The service can always stop
  between writes. A successful repair occupies one durable generation.
  Liveness is conditional on the provider completing those writes and
  on there being no new transfers in the interval in question.
-/
namespace Reconcile

structure State where
  desired : Nat
  observed : Nat
  pending : Nat

def tick (s : State) : State :=
  ⟨s.desired, if s.observed < s.desired then s.observed + 1 else s.observed, s.pending - 1⟩

def run (s : State) : Nat → State
  | 0 => s
  | n + 1 => tick (run s n)

theorem splitHorizon (s : State) (a b : Nat) :
    run s (a + b) = run (run s a) b := by
  induction b with
  | zero => rfl
  | succ b ih =>
    rw [Nat.add_succ, run, ih]
    rfl

theorem exactHorizon (s : State) (h : s.observed ≤ s.desired) (n : Nat) :
    run s n = ⟨s.desired, min s.desired (s.observed + n), s.pending - n⟩ := by
  induction n with
  | zero =>
    rw [run, Nat.add_zero, Nat.min_eq_right h, Nat.sub_zero]
  | succ n ih =>
    rw [run, ih]
    unfold tick
    dsimp
    split <;> congr 1 <;> omega

theorem monotone (s : State) (h : s.observed ≤ s.desired) (a b : Nat) (le : a ≤ b) :
    (run s a).observed ≤ (run s b).observed ∧ (run s b).observed ≤ s.desired ∧
    (run s b).pending ≤ (run s a).pending := by
  rw [exactHorizon s h, exactHorizon s h]
  dsimp
  omega

theorem progress (s : State) (active : s.observed < s.desired ∨ 0 < s.pending) :
    (tick s).observed > s.observed ∨ (tick s).pending < s.pending := by
  simp only [tick]
  split <;> omega

theorem eventuallyStable (s : State) (h : s.observed ≤ s.desired)
    (n : Nat) (enough : max (s.desired - s.observed) s.pending ≤ n) :
    run s n = ⟨s.desired, s.desired, 0⟩ := by
  rw [exactHorizon s h]
  congr 1 <;> omega

def plan (generation work : Nat) : State :=
  ⟨generation + work, generation, work⟩

theorem durablePlan (g w n : Nat) :
    run (plan g w) n = plan (g + min w n) (w - n) := by
  rw [exactHorizon (plan g w) (Nat.le_add_right g w)]
  unfold plan
  dsimp
  congr 1 <;> omega

theorem noWrap (g w n : Nat) (epochs : g + w < 18446744073709551616) (bound : w ≤ 40) :
    let s := run (plan g w) n
    s.desired < 18446744073709551616 ∧ s.observed < 18446744073709551616 ∧
      s.pending < 4294967296 ∧ (s.pending > 0 → s.observed + 1 < 18446744073709551616) := by
  rw [durablePlan]
  dsimp [plan]
  omega

-- Fences still due, population of the waiting mask, and the final
-- transition. Invalidating, draining and acknowledging never clear the
-- durable decision. Commit is the only step which promotes an image.
inductive Group where
  | idle
  | active (fences acks : Nat)

def rank : Group → Nat
  | .idle => 0
  | .active f a => f + a + 1

inductive Repair : Group → Group → Prop where
  | fence (f a : Nat) : Repair (.active (f+1) a) (.active f a)
  | ack (f a : Nat) : Repair (.active f (a+1)) (.active f a)
  | finish : Repair (.active 0 0) .idle

theorem liveGroup (g : Group) (h : g ≠ .idle) : ∃ g', Repair g g' := by
  match g with
  | .idle => contradiction
  | .active (f+1) a => exact ⟨_, .fence f a⟩
  | .active 0 (a+1) => exact ⟨_, .ack 0 a⟩
  | .active 0 0 => exact ⟨_, .finish⟩

theorem rankDecreases {x y : Group} (step : Repair x y) :
    rank x = rank y + 1 := by
  cases step <;> simp only [rank] <;> omega

def work : List Group → Nat
  | [] => 0
  | x :: xs => rank x + work xs

-- The choice of a busy group may change after every write or remount.
inductive Commit : List Group → List Group → Prop where
  | here {x y xs} (step : Repair x y) : Commit (x :: xs) (y :: xs)
  | later {x xs ys} (step : Commit xs ys) : Commit (x :: xs) (x :: ys)

theorem decreases {xs ys : List Group} (h : Commit xs ys) :
    work xs = work ys + 1 := by
  induction h with
  | here step => rw [work, work, rankDecreases step]; omega
  | later _ ih => rw [work, work, ih]; omega

theorem liveQueue (xs : List Group) (h : 0 < work xs) : ∃ ys, Commit xs ys := by
  induction xs with
  | nil => contradiction
  | cons x xs ih =>
    by_cases e : x = .idle
    · subst x
      simp only [work, rank, Nat.zero_add] at h
      obtain ⟨ys, next⟩ := ih h
      exact ⟨_, .later next⟩
    · obtain ⟨y, step⟩ := liveGroup x e
      exact ⟨_, .here step⟩

theorem quiescent (xs : List Group) : work xs = 0 ↔ ∀ g ∈ xs, g = .idle := by
  induction xs with
  | nil => simp [work]
  | cons x xs ih => cases x <;> simp [work, rank, ih]

theorem bounded (xs : List Group) (size : xs.length ≤ 8)
    (width : ∀ g ∈ xs, rank g ≤ 5) : work xs ≤ 40 := by
  suffices work xs ≤ xs.length * 5 by omega
  clear size
  induction xs with
  | nil => exact Nat.le_refl 0
  | cons x xs ih =>
    have head := width x (List.mem_cons_self ..)
    have tail := ih (fun g hg => width g (List.mem_cons_of_mem _ hg))
    simp only [work, List.length_cons]
    omega

-- Recovering a fresh plan from storage is equivalent to spending one
-- tick, including when the group chosen is the last pending transfer.
theorem durableTick {xs ys : List Group} (g : Nat) (h : Commit xs ys) :
    tick (plan g (work xs)) = plan (g + 1) (work ys) := by
  rw [decreases h]
  dsimp [tick, plan]
  split <;> congr 1 <;> omega

inductive Trace : Nat → List Group → List Group → Prop where
  | start {xs} : Trace 0 xs xs
  | more {n xs ys zs} (steps : Trace n xs ys) (step : Commit ys zs) : Trace (n+1) xs zs

theorem faithful {n xs ys} (g : Nat) (history : Trace n xs ys) :
    run (plan g (work xs)) n = plan (g + n) (work ys) := by
  induction history with
  | start => rfl
  | more _ step ih => rw [run, ih, durableTick _ step, Nat.add_assoc]

theorem stableTrace {n xs ys} (history : Trace n xs ys) (enough : work xs ≤ n) :
    n = work xs ∧ (∀ g ∈ ys, g = .idle) ∧ ¬ ∃ zs, Commit ys zs := by
  have eq := faithful 0 history
  rw [durablePlan] at eq
  simp only [plan, State.mk.injEq] at eq
  have done : work ys = 0 := by omega
  refine ⟨by omega, (quiescent ys).mp done, ?_⟩
  rintro ⟨zs, step⟩
  have := decreases step
  omega

theorem attainable (xs : List Group) (n : Nat) (le : n ≤ work xs) :
    ∃ ys, Trace n xs ys := by
  induction n with
  | zero => exact ⟨_, .start⟩
  | succ n ih =>
    obtain ⟨ys, history⟩ := ih (by omega)
    have eq := faithful 0 history
    rw [durablePlan] at eq
    simp only [plan, State.mk.injEq] at eq
    obtain ⟨zs, step⟩ := liveQueue ys (by omega)
    exact ⟨_, .more history step⟩

theorem eventual (xs : List Group) :
    ∃ ys, Trace (work xs) xs ys ∧ ∀ g ∈ ys, g = .idle := by
  obtain ⟨ys, history⟩ := attainable xs _ (Nat.le_refl _)
  exact ⟨_, history, (stableTrace history (Nat.le_refl _)).2.1⟩

end Reconcile
