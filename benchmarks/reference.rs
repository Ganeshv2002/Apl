fn main() {
    let pay = 10005i64;
    let rate = 500i64;
    let cap = 400i64;
    if pay < 0 || !(0..=10000).contains(&rate) || cap < 0 {
        eprintln!("E011");
        std::process::exit(1);
    }
    let result = (pay.checked_mul(rate).expect("arithmetic error") / 10000).min(cap);
    if result < 0 || result > cap {
        eprintln!("E012");
        std::process::exit(1);
    }
    println!("{}", result);
}
