domain Cents
domain BasisPoints

fn contribution(pay: Cents, rate: BasisPoints) -> Cents {
    requires pay >= Cents(0)
    requires pay <= Cents(100000000)
    requires rate >= BasisPoints(0)
    requires rate <= BasisPoints(10000)
    ensures result >= Cents(0)
    ensures result == pay * Int(rate) / 10000
    return pay * Int(rate) / 10000
}

fn main() -> Cents {
    input salary = 10005
    input percentage = 500
    requires salary >= 0
    requires salary <= 100000000
    requires percentage >= 0
    requires percentage <= 10000
    return contribution(Cents(salary), BasisPoints(percentage))
}
