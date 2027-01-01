/- Export theorem dependency closures from trusted local models. No package
   source or user-written commands are elaborated by this adapter. -/
import Export
open Lean

private def parts : Name → Array Json
  | .anonymous => #[]
  | .str parent text => (parts parent).push (.arr #[toJson 0, toJson text])
  | .num parent n => (parts parent).push (.arr #[toJson 1, toJson (toString n)])

private def kind : ConstantInfo → Nat
  | .axiomInfo _ => 0 | .defnInfo _ => 1 | .thmInfo _ => 2 | .opaqueInfo _ => 3
  | .inductInfo _ => 4 | .ctorInfo _ => 5 | .recInfo _ => 6 | .quotInfo _ => 7

-- The pinned kernel validates the implementations of these primitives
-- and refuses an export if any of those validations is absent.
private def required : List Name :=
  [`Nat.add, `Nat.sub, `Nat.mul, `Nat.div, `Nat.mod, `Nat.gcd,
   `Nat.bitwise, `Nat.shiftLeft, `Nat.shiftRight, `Char.ofNat, `String.ofList]

private def writeClosure (env : Environment) (model : Name) (roots : List Name)
    (out inventory : System.FilePath) : IO Unit := do
  for root in roots do
    let some (.thmInfo _) := env.find? root | throw <| IO.userError "missing theorem"
    let some i := env.getModuleIdxFor? root | throw <| IO.userError "missing owner"
    unless env.header.moduleNames[i.toNat]? == some model do
      throw <| IO.userError "wrong owner"
  let stream ← IO.FS.Handle.mk out .write
  let seen ← IO.withStdout (IO.FS.Stream.ofHandle stream) <| M.run env do
    initState env
    dumpMetadata
    for name in required ++ roots do
      dumpConstant name
    pure (← get).visitedConstants
  stream.flush
  for name in required ++ roots do
    unless seen.contains name do throw <| IO.userError "missing required declaration"
  let mut entries := #[]
  for name in (show Std.HashSet Name from seen) do
    let some decl := env.find? name | throw <| IO.userError "missing declaration"
    if decl.isUnsafe || decl.isPartial then throw <| IO.userError "unsafe declaration"
    if kind decl == 0 && ![`propext, `Quot.sound, `Classical.choice].contains name then
      throw <| IO.userError s!"unexpected axiom {name}"
    entries := entries.push (Json.arr #[.arr (parts name), toJson (kind decl)])
  IO.FS.writeFile inventory (Json.arr entries).compress
  IO.println entries.size

unsafe def main (args : List String) : IO Unit := do
  let model :: out :: inventory :: first :: rest := args
    | throw <| IO.userError "missing model, output paths or theorems"
  if Lean.versionString != "4.37.1" then throw <| IO.userError "unexpected Lean release"
  initSearchPath (← findSysroot)
  withImportModules #[{module := model.toName, importAll := true}] {} (trustLevel := 0) fun env =>
    writeClosure env model.toName ((first :: rest).map String.toName) out inventory
