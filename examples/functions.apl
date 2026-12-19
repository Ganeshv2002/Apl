// Two independent deductions. Only one flows through the cap.
fn savings(pay: Int) -> Int {
    requires pay >= 0
    ensures result >= 0
    return pay / 20
}

fn capped(pay: Int, limit: Int) -> Int {
    requires pay >= 0
    requires limit >= 0
    ensures result <= limit
    return min(savings(pay), limit)
}

fn premium(pay: Int) -> Int {
    requires pay >= 0
    ensures result >= 0
    return pay / 100
}

fn main() -> Int {
    input pay = 10000
    requires pay >= 0
    requires pay <= 1000000
    ensures result >= 0
    return capped(pay, 400) + premium(pay)
}
