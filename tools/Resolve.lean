/- Read the same unsigned word stream as @nocturne/calculus.
   Only the checked graph in Astral.lean makes the admission decision. -/
import Astral

namespace Resolve
open Astral

def parse (line : String) : Option (Graph × Nat × Nat) := do
  let words ← (line.splitOn " ").mapM String.toNat?
  let policy :: count :: tail := words | none
  guard (count > 0 && count ≤ 4096 && tail.length ≤ 4*(65536 + count))
  let data := tail.toArray
  let absent : Package := ⟨0, 0, 0, #[], 0, 0⟩
  let mut graph := Array.replicate count absent
  let mut pos := 0
  let mut root := 0
  for rank in [0:count] do
    let key ← data[pos]?
    let version ← data[pos+1]?
    let mask ← data[pos+2]?
    let refs ← data[pos+3]?
    guard (key < count && (get graph key).rank == 0 && refs ≤ 65536)
    pos := pos + 4
    let mut deps := #[]
    for i in [0:refs] do
      let child ← data[pos]?
      let low ← data[pos+1]?
      let high ← data[pos+2]?
      let grant ← data[pos+3]?
      let dep ← graph[child]?
      guard (dep.rank != 0)
      graph := graph.setIfInBounds child {dep with parent := key, edge := i}
      deps := deps.push (Requirement.mk child low high grant)
      pos := pos + 4
    graph := graph.setIfInBounds key ⟨rank+1, version, mask, deps, 0, 0⟩
    root := key
  guard (pos == data.size)
  pure (graph, root, policy)

def solve (line : String) : Nat :=
  match parse line with
  | none => 0
  | some (g, root, policy) => if accept g root policy then root + 1 else 0

end Resolve

def main : IO Unit := do
  let input ← IO.getStdin
  repeat
    let line ← input.getLine
    if line.isEmpty then break
    IO.println (Resolve.solve line.trimAscii.toString)
