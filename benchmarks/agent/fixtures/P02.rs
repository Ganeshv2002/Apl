fn solve(balance: i64, credit: i64, limit: i64) -> i64 {
    balance.checked_sub(balance.min(credit)).unwrap()
}
