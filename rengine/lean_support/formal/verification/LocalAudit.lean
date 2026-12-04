import Lake.Check.Compare
import Lake.Check.Axioms
import Lean.Data.Json.FromToJson

open Lean

/-- Diagnostics for reviewed local sources only. The Linux gate is Lake's sandboxed CLI. -/
def main (args : List String) : IO Unit := do
  let challengePath :: solutionPath :: target :: allowed := args
    | throw <| IO.userError "expected challenge export, solution export, theorem, and axiom names"
  let parse path := do
    LeanExport.parseStream <| .ofHandle (← IO.FS.Handle.mk path .read)
  let challenge ← parse challengePath
  let solution ← parse solutionPath
  let allowed := allowed.toArray.map String.toName
  let targets := #[target.toName]
  let comparison := Lake.Check.compareAt challenge solution (targets ++ allowed) #[] #[]
  let audit := Lake.Check.checkAxioms solution targets #[] allowed
  let message : Except String Unit → Option String
    | .error reason => some reason
    | .ok _ => none
  let axioms := (Lake.Check.usedAxioms solution).map (fun (name, _) => name.toString)
  IO.println <| Json.compress <| Json.mkObj [
    ("comparison_error", toJson (message comparison)),
    ("axiom_error", toJson (message audit)),
    ("export_axioms", toJson axioms)
  ]
