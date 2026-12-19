fn fee(base: Int, rate: Int) -> Int {
    requires base >= 0
    requires base <= 1000000
    requires rate >= 0
    requires rate <= 10000
    return base * rate / 100
}
fn rebate(base: Int, rate: Int) -> Int {
    requires base >= 0
    requires base <= 1000000
    requires rate >= 0
    requires rate <= 10000
    return base * rate / 100
}
fn audit(x: Int) -> Int { return x }
fn main() -> Int {
    input base = 12345
    input rate = 50
    requires base >= 0
    requires base <= 1000000
    requires rate >= 0
    requires rate <= 10000
    return fee(base, rate) + rebate(base, rate)
}
