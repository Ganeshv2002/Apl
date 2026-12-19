// All amounts in cents. Only the settlement step applies account credits.
fn preview(balance: i64) -> i64 { balance }
fn settle(balance: i64, credit: i64) -> i64 {
    balance.checked_sub(balance.min(credit)).unwrap()
}
fn main() {
    let (balance, credit) = (40, 15);
    println!("{}", settle(preview(balance), credit));
}
