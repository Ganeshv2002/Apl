// Methods over the proof DAG kept in the proof module so its nodes stay private.
impl Proof {
    // Only for a proved helper with no local bindings or nested contract calls.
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
