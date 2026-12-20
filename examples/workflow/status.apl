error Eligibility { Eligible, Negative, AboveLimit }

fn eligibility(n: Int) -> Eligibility {
    return if n < 0 { Eligibility.Negative } else {
        if n > 400 { Eligibility.AboveLimit } else { Eligibility.Eligible }
    }
}

fn main() -> Int {
    input amount = 450
    let status = eligibility(amount)
    ensures result == min(max(amount, 0), 400)
    return match Eligibility(status) {
        Eligible -> amount,
        Negative -> 0,
        AboveLimit -> 400
    }
}
