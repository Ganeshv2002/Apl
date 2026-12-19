struct Invoice {
    subtotal: i64,
    credit: i64,
}

impl Invoice {
    #[inline(never)]
    fn due(self) -> i64 {
        if self.subtotal < 0 || self.credit < 0 {
            eprintln!("E011");
            std::process::exit(1);
        }
        let result = if self.credit >= self.subtotal {
            0
        } else {
            self.subtotal.checked_sub(self.credit).expect("arithmetic error")
        };
        if result < 0 || result > self.subtotal {
            eprintln!("E012");
            std::process::exit(1);
        }
        result
    }
}
