fn solve(amount: i64, divisor: i64) -> i64 {
    amount.checked_div(divisor).unwrap()
}
