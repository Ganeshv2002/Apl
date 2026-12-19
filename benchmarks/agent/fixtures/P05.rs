fn append(acc: i64, digit: i64) -> i64 { acc.checked_mul(10).unwrap().checked_add(digit).unwrap() }
fn solve(a: i64, b: i64, c: i64) -> i64 {
    [c, b, a].into_iter().fold(0, append)
}
