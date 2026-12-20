fn ratio(n: Int, d: Int) -> Int effects {} {
    return checked_div(n, d) {
        DivisionByZero -> 0,
        Overflow -> I64_MAX
    }
}

fn main() -> Int effects {args, stdout} {
    input amount = 100
    input count = 2
    return ratio(amount, count)
}
