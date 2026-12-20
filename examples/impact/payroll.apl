// Impact analysis demo: requirement-tagged payroll helpers.
context { req "PAY-1042" intent "Cap employee contributions at 400 cents per period" business "Plan rule: contribution limit" }
fn cap(amount: Int) -> Int {
    requires amount >= 0
    ensures result <= 400
    return min(amount, 400)
}

context { req "PAY-1100" intent "Contribution is 5 percent of gross pay, capped" }
fn contribution(gross: Int) -> Int {
    requires gross >= 0 && gross <= 100000000
    return cap(gross / 20)
}

context { req "PAY-1200" intent "Net pay is gross minus the contribution and never negative" }
fn net(gross: Int) -> Int {
    requires gross >= 0 && gross <= 100000000
    ensures result >= 0
    return gross - contribution(gross)
}

context { req "PAY-1300" intent "Bonus is 1000 cents per level" }
fn bonus(level: Int) -> Int {
    requires level >= 0 && level <= 10
    return level * 1000
}

fn main() -> Int {
    input gross = 600000
    input level = 2
    requires gross >= 0 && gross <= 100000000
    requires level >= 0 && level <= 10
    return net(gross) + bonus(level)
}
