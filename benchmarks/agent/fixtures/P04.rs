fn fee(base: i64, rate: i64) -> i64 { base.checked_mul(rate).unwrap() / 100 }
fn rebate(base: i64, rate: i64) -> i64 { base.checked_mul(rate).unwrap() / 100 }
fn audit(x: i64) -> i64 { x }
fn solve(base: i64, rate: i64) -> i64 {
    fee(base, rate).checked_add(rebate(base, rate)).unwrap()
}
