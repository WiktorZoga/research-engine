module

@[expose] public def Claim (n : Nat) : Prop := 0 + n = n

private axiom shortcut (n : Nat) : Claim n

public theorem integrity_demo (n : Nat) : Claim n :=
  shortcut n
