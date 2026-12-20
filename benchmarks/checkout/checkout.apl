fn main() -> Int {
    input subtotal = 0
    input member = 0
    let discount = if member == 1 { subtotal / 10 } else { 0 }
    let net = subtotal - discount
    requires subtotal >= 0 && subtotal <= 100000000
    requires member >= 0 && member <= 1
    ensures result >= 0 && result <= subtotal + 499
    return net + if net >= 5000 { 0 } else { 499 }
}
