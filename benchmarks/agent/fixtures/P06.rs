fn normalize(raw: i64) -> i64 { raw }
fn quote(q: i64) -> i64 { assert!(q >= 0); q / 2 }
fn solve(raw: i64) -> i64 {
    quote(normalize(raw))
}
