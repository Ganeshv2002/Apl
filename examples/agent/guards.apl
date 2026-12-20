// New agent conveniences: max, div_or, && / || conditions and i64 constants.
fn clamp(raw: Int) -> Int {
    ensures result >= 0
    return max(raw, 0)
}

fn safe_ratio(amount: Int, divisor: Int) -> Int {
    return div_or(amount, divisor, 0)
}

fn main() -> Int {
    input amount = 7
    input divisor = 2
    requires divisor >= 0 - 100 && divisor <= 100
    ensures result >= 0
    return if amount > 0 && divisor != 0 || amount == I64_MAX { clamp(safe_ratio(amount, divisor)) } else { 0 }
}
