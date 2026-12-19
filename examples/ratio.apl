fn ratio(count: Int) -> Int {
    requires count != 0
    return 100 / count
}

fn main() -> Int {
    input units = 0
    ensures result <= 100
    return if units == 0 { 0 } else { ratio(units) }
}
