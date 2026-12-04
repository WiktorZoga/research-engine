module

@[expose] public def Claim (n : Nat) : Prop := 0 + n = n

private theorem zero_add_helper (n : Nat) : 0 + n = n := by
  induction n with
  | zero => rfl
  | succ n ih => exact congrArg Nat.succ ih

-- A different proof body and a private helper preserve the frozen proposition.
public theorem integrity_demo (n : Nat) : Claim n :=
  zero_add_helper n
