context {
    functionality "Compute an overflow-safe contribution, rounded down to cents and capped."
    architecture "Pure integer calculation in main. Validate inputs before multiplication."
    intent "Avoid intermediate overflow and respect the ceiling without rounding up."
    business "Pay and cap are nonnegative cents. Rate is 0 to 10000 basis points inclusive."
}

// intent Calculate a contribution in cents, rounding down and respecting the cap.
fn main() -> Int {
    input pay = 10005
    input rate = 500
    input cap = 400

    requires pay >= 0
    requires rate >= 0
    requires rate <= 10000
    requires cap >= 0
    ensures result >= 0
    ensures result <= cap

    return min((pay / 10000) * rate + (pay - (pay / 10000) * 10000) * rate / 10000, cap)
}
