fn add(acc: Int, item: Int) -> Int {
    requires acc >= 0
    requires item >= 0
    requires acc <= 9223372036854775807 - item
    return acc + item
}

fn main() -> Int {
    input last = 30
    let amounts = [10, 20, last]
    requires last >= 0
    requires last <= 10000
    ensures result >= amounts[0]
    ensures len(amounts) == 3
    return fold(amounts, 0, add)
}
