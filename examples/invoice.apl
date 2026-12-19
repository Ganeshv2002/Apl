record Invoice { subtotal: Int, credit: Int }

context {
    functionality "Find the outstanding amount after applying credit."
    architecture "Pure calculation over an immutable Invoice."
    intent "Prevent a negative balance without subtracting excess credit."
    business "Amounts are nonnegative cents. Excess credit cannot produce a payout."
}
fn due(bill: Invoice) -> Int {
    requires bill.subtotal >= 0
    requires bill.credit >= 0
    ensures result >= 0
    ensures result <= bill.subtotal
    ensures result == bill.subtotal - min(bill.credit, bill.subtotal)
    return if bill.credit >= bill.subtotal { 0 } else { bill.subtotal - bill.credit }
}

fn main() -> Int {
    input total = 1200
    input credit = 300
    let current = Invoice { subtotal: total, credit: credit }
    requires total >= 0
    requires credit >= 0
    return due(current)
}
