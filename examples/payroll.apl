// intent Calculate a contribution in cents, rounding down and respecting the cap.
fn main() -> Int {
    let pay = 10005
    let rate = 500
    let cap = 400

    requires pay >= 0
    requires rate >= 0
    requires rate <= 10000
    requires cap >= 0
    ensures result >= 0
    ensures result <= cap

    return min(pay * rate / 10000, cap)
}
