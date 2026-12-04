module

@[expose] public def Claim (n : Nat) : Prop := 0 + n = n

public theorem integrity_demo (n : Nat) : n = n :=
  rfl
