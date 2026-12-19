fn main() -> Int {
    input balance = 95
    input credit = 20
    input limit = 60
    requires balance >= 0
    requires credit >= 0
    requires limit >= 0
    return balance - min(balance, credit)
}
