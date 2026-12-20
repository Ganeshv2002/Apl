//! Read-only native proof queries. No command writes to the build proof cache.
use super::{
    analysis::{self, Summary},
    fail, frontend, invariants,
    ir::{self, Function, Kind, Program},
    proof::Proof,
    quote, Diagnostic,
};
use std::{
    collections::{BTreeMap, BTreeSet},
    fs, io,
    panic::{self, AssertUnwindSafe},
};

// Diagnostics contain only compiler-generated identifier -> i64 bindings.
// Re-evaluate both sides at every claimed output witness before reporting it.
pub(super) fn values(d: &str, proof: &Proof) -> Option<Vec<i64>> {
    if let Some((_, rest)) = d.split_once(r#""counterexample":{"#) {
        let (pairs, _) = rest.split_once('}')?;
        let mut bindings = BTreeMap::new();
        for pair in pairs.split(',').filter(|p| !p.is_empty()) {
            let (k, v) = pair.split_once(':')?;
            bindings.insert(k.trim_matches('"'), v.parse::<i64>().ok()?);
        }
        return proof
            .inputs()
            .iter()
            .map(|(k, _)| bindings.get(k).copied())
            .collect();
    }
    d.contains("Contract failed for concrete values")
        .then(|| proof.inputs().iter().map(|(_, n)| *n).collect())
}

pub(super) fn witness(proof: &Proof, inputs: &[i64]) -> String {
    let pairs = proof
        .inputs()
        .iter()
        .zip(inputs)
        .map(|((k, _), n)| format!("{}:{n}", quote(k)))
        .collect::<Vec<_>>();
    format!("{{{}}}", pairs.join(","))
}

pub(super) type Proofs = BTreeMap<String, Proof>;

pub(super) fn attempt<T>(action: impl FnOnce() -> T) -> Result<T, String> {
    match panic::catch_unwind(AssertUnwindSafe(action)) {
        Ok(value) => Ok(value),
        Err(payload) => match payload.downcast::<Diagnostic>() {
            Ok(d) => Err(d.0),
            Err(other) => panic::resume_unwind(other),
        },
    }
}

pub(super) fn prove(src: &str, p: &Program) -> Proofs {
    let mut proofs = Proofs::new();
    for n in &p.order {
        let f = &p.functions[n];
        let proof = ir::lower(src, f, &proofs);
        proof.verify(src, n);
        invariants::generate(src, n, f, &p.functions);
        proofs.insert(n.clone(), proof);
    }
    proofs
}

fn eligible(f: &Function) -> bool {
    let mut simple = f.groups.is_empty() && !f.ensures.is_empty();
    for c in f.requires.iter().chain(&f.ensures) {
        for e in [&c.left, &c.right] {
            e.walk(&mut |x| {
                if matches!(x.kind, Kind::Call(..) | Kind::Fold { .. }) {
                    simple = false;
                }
            });
        }
    }
    simple
}

// Prove with fresh results under previously established contracts. Retain
// exact DAGs so a weak summary never blocks a valid program or supplies a
// spurious witness. Concrete main defaults still go through exact verification.
fn modular(src: &str, p: &Program) -> String {
    let mut exact = Proofs::new();
    let mut modular = vec![];
    let mut fallback = vec![];
    for n in &p.order {
        let f = &p.functions[n];
        let proof = ir::lower(src, f, &exact);
        let mut discharged = false;
        if !f.calls.is_empty() && f.calls.iter().all(|k| eligible(&p.functions[k])) {
            let summaries = f
                .calls
                .iter()
                .map(|k| (k.clone(), exact[k].summary()))
                .collect();
            let result = attempt(|| ir::lower(src, f, &summaries).symbolic(src, n));
            if result.is_ok() {
                modular.push(quote(n));
                discharged = n != "main";
            } else {
                fallback.push(quote(n));
            }
        }
        if !discharged {
            proof.verify(src, n);
        }
        invariants::generate(src, n, f, &p.functions);
        exact.insert(n.clone(), proof);
    }
    format!(
        r#"{{"status":"proved","by_contract":[{}],"body_fallback":[{}]}}"#,
        modular.join(","),
        fallback.join(",")
    )
}

fn locked_source(src: &str, p: &Program) -> String {
    let mut text = src.to_owned();
    for n in p.order.iter().rev() {
        text.replace_range(p.functions[n].return_span.clone(), "<return>");
    }
    text
}

fn preserve(old: &str, a: &Program, new: &str, b: &Program, equivalent: bool) {
    if a.order != b.order || locked_source(old, a) != locked_source(new, b) {
        fail(new, 0, "E037", "Only return expressions may change");
    }
    let old_proofs = prove(old, a);
    let new_proofs = prove(new, b);
    let mut protected = BTreeSet::new();
    for n in &a.order {
        let f = &a.functions[n];
        let mut record = |e: &ir::Int| {
            e.walk(&mut |node| match &node.kind {
                Kind::Call(k, _) | Kind::Fold { reducer: k, .. } => {
                    protected.insert(k.clone());
                }
                _ => {}
            })
        };
        for c in f.requires.iter().chain(&f.ensures) {
            record(&c.left);
            record(&c.right);
        }
        for binding in f.groups.iter().flatten() {
            record(&binding.value);
        }
    }
    // A clause may depend on a changed helper through local bindings.
    // Require both domain inclusions and identical results for those helpers.
    for n in &a.order {
        if equivalent || protected.contains(n) {
            new_proofs[n].compare(new, n, b.functions[n].return_keyword, &old_proofs[n]);
            old_proofs[n].compare(old, n, a.functions[n].return_keyword, &new_proofs[n]);
        }
    }
}

pub(super) fn command(
    args: &[String],
    src: &str,
    p: &Program,
    map: &BTreeMap<String, Summary>,
) -> io::Result<()> {
    match args[1].as_str() {
        "unique" => {
            let name = &args[3];
            let Some(f) = p.functions.get(name) else {
                fail(src, 0, "E031", "Unknown function")
            };
            let proofs = prove(src, p);
            let tags = p.errors.get(&f.returns);
            proofs[name].unique(src, name, f.return_keyword, tags.map(Vec::len));
            println!(r#"{{"status":"unique","symbol":{}}}"#, quote(name));
        }
        "modular" => println!("{}", modular(src, p)),
        "preserve" | "equivalent" => {
            let new = fs::read_to_string(&args[3])?;
            let next = frontend::parse(&new);
            let after = analysis::analyze(&new, &next);
            for (n, info) in &after {
                if map
                    .get(n)
                    .is_some_and(|prior| !info.effects.is_subset(&prior.effects))
                {
                    fail(&new, next.functions[n].start, "E037", "New effect");
                }
            }
            preserve(src, p, &new, &next, args[1] == "equivalent");
            println!(r#"{{"status":"proved","mode":{}}}"#, quote(&args[1]));
        }
        "spec" => {
            let names = args.get(3).map(std::slice::from_ref).unwrap_or(&p.order);
            let mut rows = vec![];
            for n in names {
                let Some(f) = p.functions.get(n) else {
                    fail(src, 0, "E031", "Unknown function");
                };
                rows.push(format!(r#"{{"symbol":{},"signature":{},"contracts":{},"effects":{},"context":{{{}}}}}"#,
                    quote(n),quote(&f.signature),analysis::contracts(src,f),analysis::strings(&map[n].effects),f.metadata));
            }
            println!(
                r#"{{"verification":"not-run","specs":[{}]}}"#,
                rows.join(",")
            );
        }
        "goals" => {
            let mut proofs = Proofs::new();
            let mut goals = vec![];
            for n in &p.order {
                let f = &p.functions[n];
                let proof = ir::lower(src, f, &proofs);
                goals.extend(proof.goals(src, n));
                if let Err(error) = attempt(|| {
                    proof.verify(src, n);
                    invariants::generate(src, n, f, &p.functions);
                }) {
                    super::reject(format!(
                        r#"{{"status":"unproved","symbol":{},"diagnostic":{error},"goals":[{}]}}"#,
                        quote(n),
                        goals.join(",")
                    ));
                }
                proofs.insert(n.clone(), proof);
            }
            println!(r#"{{"status":"proved","goals":[{}]}}"#, goals.join(","));
        }
        _ => unreachable!(),
    }
    Ok(())
}
