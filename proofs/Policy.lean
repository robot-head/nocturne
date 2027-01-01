-- Concatenate with Vesper's trusted extraction of contracts/policy.ves.
namespace Nocturne.Policy
open Vesper

theorem project_input : «project$admissible» := ⟨0, 0, trivial⟩
theorem propose_input : «propose$admissible» := ⟨0, 0, trivial⟩
theorem select_input : «select_mode$admissible» := ⟨1, 1, trivial⟩
theorem entry_input : «main$admissible» := trivial

theorem project_correct : «project$contract» := by
  intro grant ceiling
  simp [ensures_project, project, UInt64.and_assoc]

theorem propose_correct : «propose$contract» := by
  intro preference fuel result run
  unfold propose at run
  dsimp only at run
  split at run
  · change Except.error 0 = Except.ok result at run
    contradiction
  · rename_i h
    change Except.ok preference = Except.ok result at run
    cases run
    simp at h
    simp [ensures_propose, h.1, h.2]

-- This total equality also covers the abortive path of HandlerCPS.
theorem terminates (p fuel : UInt64) :
    select_mode p fuel = if fuel == 0 || decide (p > 1) then 0 else p := by
  unfold select_mode propose
  dsimp only
  split <;> rfl

theorem select_correct : «select_mode$contract» := by
  intro preference fuel
  rw [terminates]
  simp [ensures_select_mode]
  split <;> simp_all

theorem entry_correct : «main$contract» := by rfl

end Nocturne.Policy
