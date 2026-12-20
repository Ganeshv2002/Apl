use super::proof::Proof;
use std::cell::Cell;

pub(super) struct Range<'a> {
    scope: Scope<'a>,
    name: &'a str,
    low: i64,
    high: i64,
    checked: &'a Cell<usize>,
}

impl Range<'_> {
    fn assert_value(&self, proof: &mut Proof, pos: usize, value: usize) {
        self.checked.set(self.checked.get() + 1);
        for (op, bound) in [(">=", self.low), ("<=", self.high)] {
            let k = proof.number(pos, bound);
            proof.guard(
                pos,
                op,
                value,
                k,
                true,
                format!("domain {} {op} {bound}", self.name),
            );
        }
    }

    pub(super) fn parameters(&self, proof: &mut Proof, f: &Function) {
        // Require evidence from the existing preconditions. Never narrow
        // the parameter domain merely because a check was requested.
        for (key, pos) in &f.params {
            if self.scope.names[key] == self.name {
                self.assert_value(proof, *pos, proof.names[key]);
            }
        }
    }

    pub(super) fn expression(&self, proof: &mut Proof, e: &Int, value: usize) {
        // Reads, selections and calls propagate values checked at their
        // origin. New domain values arise at casts and arithmetic nodes.
        if matches!(e.kind, Kind::Convert(..) | Kind::Binary(..))
            && self.scope.infer(e) == self.name
        {
            self.assert_value(proof, e.pos, value);
        }
    }
}

pub(super) fn bounds(src: &str, p: &Program, args: &[String]) {
    let name = &args[0];
    let (Ok(low), Ok(high)) = (args[1].parse::<i64>(), args[2].parse::<i64>()) else {
        fail(src, 0, "E039", "Expected signed 64-bit bounds");
    };
    if low > high || !p.domains.contains(name) {
        fail(src, 0, "E039", "Invalid domain or reversed interval");
    }
    let checked = Cell::new(0);
    let mut proofs = BTreeMap::new();
    for n in &p.order {
        let f = &p.functions[n];
        let range = Range {
            scope: checked_scope(src, p, f),
            name,
            low,
            high,
            checked: &checked,
        };
        let proof = super::ir::lower_with(src, f, &proofs, Some(&range));
        proof.verify(src, n);
        super::invariants::generate(src, n, f, &p.functions);
        proofs.insert(n.clone(), proof);
    }
    if checked.get() == 0 {
        fail(src, 0, "E039", "No values of this domain");
    }
    println!(
        r#"{{"status":"proved","domain":{},"low":{low},"high":{high},"sites":{}}}"#,
        super::quote(name),
        checked.get()
    );
}
