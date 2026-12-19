context {
    functionality "Compute two independent preview amounts simultaneously."
    architecture "A scoped group copies integer inputs, joins both workers and returns a sum."
    intent "Keep partial results private until both tasks finish."
    business "Synthetic example with two fixed deductions from pay in cents."
}
fn main() -> Int {
    let pay = 10000
    concurrent {
        let savings = pay / 20
        let insurance = pay / 100
    }
    ensures result == 600
    return savings + insurance
}
