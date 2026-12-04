module

@[expose] public def Claim (n : Nat) : Prop := n = n

public theorem integrity_demo (n : Nat) : Claim n := by
  rfl
