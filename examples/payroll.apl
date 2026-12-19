context {
    functionality "Compute a worker contribution, rounded down to cents and capped."
    architecture "Pure integer calculation in main. Validate inputs before multiplication."
    intent "Respect the contribution ceiling without rounding up."
    business "Pay and cap are nonnegative cents. Rate is 0 to 10000 basis points inclusive."
}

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
