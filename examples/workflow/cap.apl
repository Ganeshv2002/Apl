context {
    req "PAY-1042"
    intent "Cap the contribution at 400 cents"
}
fn cap(amount: Int) -> Int {
    requires amount >= 0
    ensures result == min(amount, 400)
    return min(amount, 400)
}

fn main() -> Int {
    input amount = 500
    requires amount >= 0
    return cap(amount)
}
