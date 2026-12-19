// All amounts in cents. Only the settlement step applies account credits.
fn preview(balance: Int) -> Int { return balance }
fn settle(balance: Int, credit: Int) -> Int {
    requires balance >= 0
    requires credit >= 0
    return balance - min(balance, credit)
}
fn main() -> Int {
    input balance = 40
    input credit = 15
    requires balance >= 0
    requires credit >= 0
    return settle(preview(balance), credit)
}
