/-
  The queue window and a single live generation in nucleus/src/dma.ves.
  Addresses and lengths are naturals. The bounds below justify the
  unsigned operations. Flags project the five bitmaps onto one slot.
  Queue identity, command ID and IOTLB completion are checked by the
  caller. The environment supplies authentic device events.
-/
namespace Dma

structure Window where
  base : Nat
  positive : 0 < base
  aligned : base % 4096 = 0
  extent : base ≤ 18446744073709486080

structure Entry where
  slot : Nat
  pfn : Nat
  length : Nat
  slotValid : slot < 16
  frameValid : pfn < 17592186044416
  nonempty : 0 < length
  fits : length ≤ 4096

def iova (w : Window) (slot : Nat) := w.base + slot * 4096

def slotOf (w : Window) (addr : Nat) := (addr - w.base) / 4096

def byteOf (w : Window) (addr : Nat) := (addr - w.base) % 4096

def physical (w : Window) (d : Entry) (addr : Nat) :=
  d.pfn * 4096 + byteOf w addr

-- The software translation follows the domain, direction, liveness
-- and invalidation tests. This predicate captures its range checks.
def Admitted (w : Window) (d : Entry) (addr bytes : Nat) : Prop :=
  w.base ≤ addr ∧ slotOf w addr = d.slot ∧ 0 < bytes ∧
    byteOf w addr < d.length ∧ bytes ≤ d.length - byteOf w addr

variable (w : Window) (d : Entry) {a b slot off : Nat}

theorem alignment : iova w slot % 4096 = 0 := by
  have := w.aligned
  unfold iova
  omega

theorem inWindow (slotOk : slot < 16) (offsetOk : off < 4096) :
    w.base ≤ iova w slot + off ∧ iova w slot + off < 18446744073709551616 := by
  have := w.extent
  unfold iova
  omega

theorem disjoint (before : a < b) : iova w a + 4095 < iova w b := by
  unfold iova
  omega

theorem unique (same : iova w a = iova w b) : a = b := by
  unfold iova at same
  omega

theorem decode (offsetOk : off < 4096) :
    slotOf w (iova w slot + off) = slot ∧ byteOf w (iova w slot + off) = off := by
  unfold iova slotOf byteOf
  omega

theorem encode (afterBase : w.base ≤ a) :
    iova w (slotOf w a) + byteOf w a = a := by
  unfold iova slotOf byteOf
  omega

theorem exactRange : Admitted w d a b ↔
    iova w d.slot ≤ a ∧ 0 < b ∧ a + b ≤ iova w d.slot + d.length := by
  have := d.fits
  unfold Admitted iova slotOf byteOf
  omega

theorem lastByte (ok : Admitted w d a b) :
    a + b - 1 < 18446744073709551616 := by
  have endPage := inWindow w d.slotValid (off := 4095) (by decide)
  have bounds := (exactRange w d).mp ok
  have := d.fits
  omega

theorem frameBounds (ok : Admitted w d a b) :
    d.pfn * 4096 ≤ physical w d a ∧ physical w d a + b ≤ (d.pfn + 1) * 4096 ∧
    physical w d a + b ≤ 72057594037927936 := by
  have := d.fits
  have := d.frameValid
  unfold physical
  unfold Admitted at ok
  omega

theorem nonalias (other : Entry) (diff : d.pfn < other.pfn)
    (here : Admitted w d a b) (there : Admitted w other slot off) :
    physical w d a + b ≤ physical w other slot := by
  have := frameBounds w d here
  have := frameBounds w other there
  omega

theorem positiveRange (ok : Admitted w d a b) : 0 < a ∧ 0 < b := by
  have := w.positive
  exact ⟨Nat.lt_of_lt_of_le this ok.1, ok.2.2.1⟩

-- Project the successful calls concerning one published loan. Unrelated
-- commands, failed calls and queries do not advance this trace.
structure Queue where
  domain : Nat
  epoch : Nat
  sqid : Nat

structure Loan where
  queue : Queue
  cid : Nat
  index : Nat

structure Ticket where
  id : Loan
  address : Nat

inductive Event where
  | cancel (id : Loan)
  | complete (id : Loan)
  | stop (queue : Queue)
  | drain (queue : Queue)
  | revoke (id : Loan)
  | fence (ticket : Ticket)
  | finish (id : Loan) (reaped : Bool)

structure State where
  cancelled : Bool := false
  stopping : Bool := false
  stopped : Bool := false
  terminal : Bool := false
  invalidating : Bool := false
  fenced : Bool := false
  retired : Bool := false

-- Finish forgets the ring slot. Its retired bit is proof history specific
-- to this ticket. No later user of the slot inherits this trace.
inductive Step (k : Ticket) (s : State) : Event → State → Prop where
  | cancel (live : s.retired = false) (first : s.cancelled = false) :
      Step k s (.cancel k.id) { s with cancelled := true }
  | complete (live : s.retired = false) (first : s.terminal = false)
      (running : s.stopped = false) :
      Step k s (.complete k.id) { s with terminal := true }
  | stop (live : s.retired = false) (first : s.stopping = false) :
      Step k s (.stop k.id.queue) { s with cancelled := true, stopping := true }
  | drain (live : s.retired = false) (requested : s.stopping = true)
      (first : s.stopped = false) :
      Step k s (.drain k.id.queue) { s with stopped := true, terminal := true }
  | revoke (live : s.retired = false) (done : s.terminal = true)
      (first : s.invalidating = false) :
      Step k s (.revoke k.id) { s with invalidating := true }
  | fence (live : s.retired = false) (issued : s.invalidating = true)
      (first : s.fenced = false) :
      Step k s (.fence k) { s with fenced := true }
  | finish (live : s.retired = false) (safe : s.fenced = true) :
      Step k s (.finish k.id s.cancelled) { retired := true }

-- Most recent event first.
inductive Trace (k : Ticket) : List Event → State → Prop where
  | submit : Trace k [] {}
  | next {es s e t} : Trace k es s → Step k s e t → Trace k (e :: es) t

variable {k : Ticket} {s t : State} {es xs : List Event} {e : Event}

def Ordered (k : Ticket) (xs es : List Event) :=
  (xs ++ [Event.complete k.id]).Sublist es ∨
  (xs ++ [Event.drain k.id.queue, Event.stop k.id.queue]).Sublist es

theorem skip (head : Event) (h : Ordered k xs es) : Ordered k xs (head :: es) :=
  h.elim (fun p => .inl (.cons head p)) (fun p => .inr (.cons head p))

theorem record (head : Event) (h : Ordered k xs es) : Ordered k (head :: xs) (head :: es) :=
  h.elim (fun p => .inl (.cons_cons head p)) (fun p => .inr (.cons_cons head p))

structure Evidence (k : Ticket) (es : List Event) (s : State) : Prop where
  stop : s.stopping = true → [Event.stop k.id.queue].Sublist es
  done : s.terminal = true → Ordered k [] es
  issue : s.invalidating = true → Ordered k [.revoke k.id] es
  ack : s.fenced = true → Ordered k [.fence k, .revoke k.id] es
  finish : s.retired = true →
    ∃ r, Ordered k [.finish k.id r, .fence k, .revoke k.id] es

theorem noneYet : ([] : List Event).Sublist es := by
  induction es with
  | nil => exact .slnil
  | cons a _ ih => exact .cons a ih

theorem evidence (run : Trace k es s) : Evidence k es s := by
  induction run with
  | submit => constructor <;> simp
  | @next es s e t _ step ih =>
    cases step with
    | cancel live _ =>
      exact ⟨fun h => .cons _ (ih.stop h), fun h => skip _ (ih.done h),
             fun h => skip _ (ih.issue h), fun h => skip _ (ih.ack h), by simp [live]⟩
    | complete live _ _ =>
      exact ⟨fun h => .cons _ (ih.stop h), fun _ => .inl (.cons_cons _ noneYet),
             fun h => skip _ (ih.issue h), fun h => skip _ (ih.ack h), by simp [live]⟩
    | stop live _ =>
      exact ⟨fun _ => .cons_cons _ noneYet, fun h => skip _ (ih.done h),
             fun h => skip _ (ih.issue h), fun h => skip _ (ih.ack h), by simp [live]⟩
    | drain live req _ =>
      exact ⟨fun h => .cons _ (ih.stop h), fun _ => .inr (.cons_cons _ (ih.stop req)),
             fun h => skip _ (ih.issue h), fun h => skip _ (ih.ack h), by simp [live]⟩
    | revoke live done _ =>
      exact ⟨fun h => .cons _ (ih.stop h), fun h => skip _ (ih.done h),
             fun _ => record _ (ih.done done), fun h => skip _ (ih.ack h), by simp [live]⟩
    | fence live issue _ =>
      exact ⟨fun h => .cons _ (ih.stop h), fun h => skip _ (ih.done h),
             fun h => skip _ (ih.issue h), fun _ => record _ (ih.issue issue), by simp [live]⟩
    | finish _ ack =>
      exact ⟨by simp, by simp, by simp, by simp, fun _ => ⟨_, record _ (ih.ack ack)⟩⟩

theorem barrier (run : Trace k es s) (closed : s.retired = true) :
    ∃ r, Ordered k [.finish k.id r, .fence k, .revoke k.id] es :=
  (evidence run).finish closed

theorem exactFence {other : Ticket} (step : Step k s (.fence other) t) :
    other = k ∧ s.invalidating = true ∧ s.fenced = false := by
  cases step with
  | fence _ issued first => exact ⟨rfl, issued, first⟩

theorem exactDrain {q : Queue} (step : Step k s (.drain q) t) :
    q = k.id.queue ∧ s.stopping = true ∧ s.stopped = false := by
  cases step with
  | drain _ req first => exact ⟨rfl, req, first⟩

theorem exactFinish {loan : Loan} {r : Bool} (step : Step k s (.finish loan r) t) :
    loan = k.id ∧ r = s.cancelled ∧ s.fenced = true ∧ t.retired = true := by
  cases step with
  | finish _ done => exact ⟨rfl, rfl, done, rfl⟩

theorem once (closed : s.retired = true) : ¬ Step k s e t := by
  intro step
  cases step <;> simp_all

theorem timeout (step : Step k s (.cancel k.id) t) :
    t.terminal = s.terminal ∧ t.invalidating = s.invalidating ∧
    t.fenced = s.fenced ∧ t.retired = false ∧ t.cancelled = true := by
  cases step with
  | cancel live _ => exact ⟨rfl, rfl, rfl, live, rfl⟩

theorem cancelAlone (step : Step k {} (.cancel k.id) t) :
    ∀ u r, ¬ Step k t (.finish k.id r) u := by
  intro u r f
  have denied := (timeout step).2.2.1
  have safe := (exactFinish f).2.2.1
  simp [safe] at denied

inductive Later (k : Ticket) (s : State) : State → Prop where
  | now : Later k s s
  | next {t u e} : Later k s t → Step k t e u → Later k s u

theorem noReplay (closed : s.retired = true) (later : Later k s t) : t = s := by
  induction later with
  | now => rfl
  | next _ step ih => exact (once (ih.symm ▸ closed) step).elim

theorem sticky (requested : s.cancelled = true) (later : Later k s t)
    (live : t.retired = false) : t.cancelled = true := by
  induction later with
  | now => exact requested
  | next _ step ih => cases step <;> simp_all

theorem mustReap {loan : Loan} {r : Bool} {u : State}
    (requested : s.cancelled = true) (later : Later k s t)
    (finish : Step k t (.finish loan r) u) : r = true := by
  cases finish with
  | finish live _ => exact sticky requested later live

-- Exhibit normal completion, cancellation racing a CQE, and a device
-- shutdown without a CQE, all the way to the appropriate outcome.
theorem normal (ticket : Ticket) :
    Trace ticket [.finish ticket.id false, .fence ticket, .revoke ticket.id,
      .complete ticket.id] { retired := true } :=
  .next (.next (.next (.next .submit (.complete rfl rfl rfl))
    (.revoke rfl rfl rfl)) (.fence rfl rfl rfl)) (.finish rfl rfl)

theorem lateCancel (ticket : Ticket) :
    Trace ticket [.finish ticket.id true, .cancel ticket.id, .fence ticket,
      .revoke ticket.id, .complete ticket.id] { retired := true } :=
  .next (.next (.next (.next (.next .submit (.complete rfl rfl rfl))
    (.revoke rfl rfl rfl)) (.fence rfl rfl rfl)) (.cancel rfl rfl)) (.finish rfl rfl)

theorem shutdown (ticket : Ticket) :
    Trace ticket [.finish ticket.id true, .fence ticket, .revoke ticket.id,
      .drain ticket.id.queue, .stop ticket.id.queue] { retired := true } :=
  .next (.next (.next (.next (.next .submit (.stop rfl rfl)) (.drain rfl rfl rfl))
    (.revoke rfl rfl rfl)) (.fence rfl rfl rfl)) (.finish rfl rfl)

end Dma
