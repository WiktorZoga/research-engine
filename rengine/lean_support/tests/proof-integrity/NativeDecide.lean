module

@[expose] public def Claim (n : Nat) : Prop := 0 + n = n

private theorem compiled : (0 : Nat) + 7 = 7 := by
  native_decide

public theorem integrity_demo (n : Nat) : Claim n := by
  exact (And.intro compiled (Nat.zero_add n)).2
