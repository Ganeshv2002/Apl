// Methods over the proof DAG kept in the proof module so its nodes stay private.
impl Proof {
    // Use only after proving the body. Modular callers impose extra eligibility
    // rules. The uniqueness gate separately replays the alternate result.
    // The result node becomes a fresh constrained i64 at each application.
    pub(super) fn summary(&self) -> Self {
        let mut copy = self.clone();
        copy.nodes.truncate(copy.post_end);
        copy.result = copy.post_start;
        copy.summary = true;
        copy
    }

    // Compare under self's input assumptions. The other preconditions become
    // obligations at the same inputs. The assertion is appended after both bodies.
    pub(super) fn compare(&self, src: &str, name: &str, pos: usize, other: &Self) {
        self.compare_with(src, name, pos, other, true);
    }

    pub(super) fn inputs(&self) -> Vec<(&str, i64)> {
        self.nodes
            .iter()
            .filter_map(|(_, op)| match op {
                Op::Input(name, value) => Some((name.as_str(), *value)),
                _ => None,
            })
            .collect()
    }

    pub(super) fn compare_with(
        &self,
        src: &str,
        name: &str,
        pos: usize,
        other: &Self,
        results: bool,
    ) {
        let mut joint = self.clone();
        let args: Vec<_> = self
            .nodes
            .iter()
            .enumerate()
            .filter_map(|(i, (_, op))| matches!(op, Op::Input(..)).then_some(i))
            .collect();
        if args.len() != other.input_count() {
            fail(src, pos, "E037", "Input shape changed");
        }
        let rhs = joint.apply(src, pos, name, other, &args);
        if results {
            joint.guard(
                pos,
                "==",
                self.result,
                rhs,
                true,
                "result equivalence".into(),
            );
        }
        joint.verify(src, name);
    }

    pub(super) fn goals(&self, src: &str, symbol: &str) -> Vec<String> {
        let mut out = vec![];
        for i in self.order() {
            let (pos, op) = &self.nodes[i];
            let mut add = |kind: &str, goal: &str| {
                let line = src[..*pos].matches('\n').count() + 1;
                let id = format!("{symbol}.{}", out.len() + 1);
                out.push(format!(
                    r#"{{"id":{},"kind":{},"line":{line},"byte":{pos},"goal":{}}}"#,
                    quote(&id),
                    quote(kind),
                    quote(goal)
                ));
            };
            match op {
                Op::Math(k, ..) if !self.derived.contains(&i) => {
                    if k == "/" {
                        add("divisor", "divisor != 0");
                    }
                    add("range", &format!("{k} result fits i64"));
                }
                Op::CallRequires(..) => add("call", &explain(op).1),
                Op::Guard(_, _, _, true, t) => add("postcondition", t),
                Op::Guard(_, _, _, false, t) => add("assumption", t),
                _ => {}
            }
        }
        out
    }
}

impl Proof {
    // Existence follows from the exact proof of the original body. Ask
    // whether *any* other representable result satisfies the same clauses.
    pub(super) fn unique(&self, src: &str, name: &str, pos: usize, tags: Option<usize>) {
        use super::verification::{attempt, values, witness};
        let mut joint = self.clone();
        let args: Vec<_> = self
            .nodes
            .iter()
            .enumerate()
            .filter_map(|(i, (_, op))| matches!(op, Op::Input(..)).then_some(i))
            .collect();
        // Copy bindings and clauses at the same inputs without the return
        // expression. Expose the alternate result in the solver's model.
        let rhs = joint.apply(src, pos, name, &self.summary(), &args);
        joint.nodes[rhs].1 = Op::Input("$alternative".into(), 0);
        if let Some(count) = tags {
            for (cmp, limit) in [(">=", 0), ("<", count as i64)] {
                let bound = joint.number(pos, limit);
                joint.push(pos, Op::Assume(cmp.into(), rhs, bound));
            }
        }
        joint.guard(pos, "==", self.result, rhs, true, "unique result".into());
        let Err(d) = attempt(|| joint.symbolic(src, name)) else {
            return;
        };
        if !d.contains(r#""violated":"unique result""#) {
            super::reject(d);
        }
        let Some(mut inputs) = values(&d, &joint) else {
            fail(src, pos, "E018", "Missing uniqueness model")
        };
        let alternative = inputs.pop().expect("additional model input");
        // Summary arithmetic is total in SMT. Re-evaluate the candidate with
        // checked arithmetic and actual call guards before claiming ambiguity.
        let mut alternate = self.clone();
        alternate.nodes[self.post_start].1 = Op::Literal(alternative);
        let replay = attempt(|| {
            alternate.concrete(src, name, Some(&inputs));
            self.concrete(src, name, Some(&inputs))
        });
        let Ok(actual) = replay else {
            fail(
                src,
                pos,
                "E018",
                "Alternative failed concrete contract replay",
            )
        };
        if alternative == actual {
            fail(src, pos, "E018", "Inconsistent uniqueness model");
        }
        super::reject(format!(
            r#"{{"status":"ambiguous","code":"E042","symbol":{},"inputs":{},"actual":{actual},"alternative":{alternative}}}"#,
            quote(name),
            witness(self, &inputs)
        ));
    }
}
