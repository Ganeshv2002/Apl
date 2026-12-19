fn normalize(raw: Int) -> Int { return raw }
fn quote(q: Int) -> Int {
    requires q >= 0
    return q / 2
}
fn main() -> Int {
    input raw = 18
    ensures result >= 0
    return quote(normalize(raw))
}
