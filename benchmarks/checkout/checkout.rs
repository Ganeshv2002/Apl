fn main() {
    let mut args = std::env::args().skip(1);
    let subtotal: i64 = args.next().unwrap().parse().unwrap();
    let member: i64 = args.next().unwrap().parse().unwrap();
    assert!((0..=100_000_000).contains(&subtotal));
    assert!((0..=1).contains(&member));

    let discount = if member == 1 { subtotal / 10 } else { 0 };
    let net = subtotal - discount;
    let total = net + if net >= 5000 { 0 } else { 499 };
    assert!((0..=subtotal + 499).contains(&total));
    println!("{total}");
}
