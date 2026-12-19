// Amounts are integer cents. The rate is in basis points.
fn main() -> Int {
    let pay = 10005
    let rate = 500
    let cap = 400
    let contribution = pay * rate / 10000
    return min(contribution, cap)
}
