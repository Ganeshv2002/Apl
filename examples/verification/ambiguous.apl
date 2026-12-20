// A deliberately incomplete fee policy. Both 41 and 43 satisfy it.
fn fee() -> Int {
    ensures result >= 41
    ensures result <= 43
    ensures result != 42
    return 41
}

fn main() -> Int {
    return fee()
}
