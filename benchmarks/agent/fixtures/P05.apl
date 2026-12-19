fn append(acc: Int, digit: Int) -> Int {
    requires acc >= 0
    requires acc <= 99
    requires digit >= 0
    requires digit <= 9
    return acc * 10 + digit
}
fn main() -> Int {
    input a = 1
    input b = 2
    input c = 3
    let digits = [c, b, a]
    requires a >= 0
    requires a <= 9
    requires b >= 0
    requires b <= 9
    requires c >= 0
    requires c <= 9
    return fold(digits, 0, append)
}
