//! Compare two immutable source snapshots. Reuse the exact proof DAGs for
//! all affected functions. No generated source and no dependence on the cache.
use super::{
    analysis::{self, strings, Summary},
    frontend,
    ir::{Function, Program},
    proof::Proof,
    quote,
    verification::{attempt, prove, Proofs},
};
use std::{
    collections::{BTreeMap, BTreeSet},
    fs, io,
};

struct Revision<'a> {
    src: &'a str,
    program: Program,
    proofs: Option<Proofs>,
    failure: Option<String>,
    default: Option<i64>,
}

impl<'a> Revision<'a> {
    fn new(src: &'a str, mut program: Program) -> Self {
        let (proofs, failure) = match attempt(|| prove(src, &program)) {
            Ok(ok) => (Some(ok), None),
            Err(d) => {
                // Retain the original failure. Comparing underlying calculations
                // is useful even when a proposed edit broke an ensures clause.
                for f in program.functions.values_mut() {
                    f.ensures.clear();
                }
                (attempt(|| prove(src, &program)).ok(), Some(d))
            }
        };
        let default = proofs
            .as_ref()
            .and_then(|p| attempt(|| p["main"].concrete(src, "main", None)).ok());
        Self {
            src,
            program,
            proofs,
            failure,
            default,
        }
    }
    fn function(&self, name: &str) -> &Function {
        &self.program.functions[name]
    }
    fn proof(&self, name: &str) -> &Proof {
        &self.proofs.as_ref().unwrap()[name]
    }
    fn status(&self) -> String {
        match &self.failure {
            Some(d) => format!(r#"{{"status":"failed","diagnostic":{d}}}"#),
            None => r#"{"status":"proved"}"#.to_string(),
        }
    }
}

// Diagnostics contain only compiler-generated identifier -> i64 bindings.
// Re-evaluate both sides at every claimed output witness before reporting it.
fn values(d: &str, proof: &Proof) -> Option<Vec<i64>> {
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

fn witness(proof: &Proof, inputs: &[i64]) -> String {
    let pairs = proof
        .inputs()
        .iter()
        .zip(inputs)
        .map(|((k, _), n)| format!("{}:{n}", quote(k)))
        .collect::<Vec<_>>();
    format!("{{{}}}", pairs.join(","))
}

fn compare(name: &str, a: &Revision, b: &Revision) -> (&'static str, String) {
    let unknown = || ("unknown", String::new());
    let Some(f) = a.program.functions.get(name) else {
        return ("added", String::new());
    };
    let g = b.function(name);
    if f.types != g.types
        || f.returns != g.returns
        || a.program.errors.get(&f.returns) != b.program.errors.get(&g.returns)
        || f.params
            .iter()
            .map(|x| &x.0)
            .ne(g.params.iter().map(|x| &x.0))
    {
        return ("signature-changed", String::new());
    }
    if a.proofs.is_none() || b.proofs.is_none() {
        return unknown();
    }
    let (old, new) = (a.proof(name), b.proof(name));
    if old
        .inputs()
        .iter()
        .map(|x| x.0)
        .ne(new.inputs().iter().map(|x| x.0))
    {
        return ("signature-changed", String::new());
    }
    // Inclusion in both directions. A proof on just the intersection could
    // silently discard inputs which used to be accepted.
    for (left, right, direction) in [(a, b, "removed"), (b, a, "added")] {
        if right.function(name).requires.is_empty() {
            continue;
        }
        if let Err(d) = attempt(|| {
            left.proof(name).compare_with(
                left.src,
                name,
                left.function(name).return_keyword,
                right.proof(name),
                false,
            )
        }) {
            if d.contains(r#""code":"E011""#) {
                if let Some(xs) = values(&d, left.proof(name)) {
                    return (
                        "domain-changed",
                        format!(
                            r#","direction":"{direction}","witness":{}"#,
                            witness(old, &xs)
                        ),
                    );
                }
            }
            return unknown();
        }
    }
    if let Err(d) = attempt(|| new.compare(b.src, name, g.return_keyword, old)) {
        if !d.contains(r#""violated":"result equivalence""#) {
            return unknown();
        }
        let Some(xs) = values(&d, new) else {
            return unknown();
        };
        let Ok((x, y)) = attempt(|| {
            (
                old.concrete(a.src, name, Some(&xs)),
                new.concrete(b.src, name, Some(&xs)),
            )
        }) else {
            return unknown();
        };
        if x == y {
            return unknown();
        }
        return (
            "changed",
            format!(r#","witness":{},"old":{x},"new":{y}"#, witness(old, &xs)),
        );
    }
    if name == "main" && a.default != b.default {
        if let (Some(x), Some(y)) = (a.default, b.default) {
            return (
                "changed",
                format!(r#","evidence":"defaults","old":{x},"new":{y}"#),
            );
        }
        return unknown();
    }
    ("unchanged", String::new())
}

pub(super) fn run(
    args: &[String],
    src: &str,
    old: Program,
    before: &BTreeMap<String, Summary>,
) -> io::Result<()> {
    let text = fs::read_to_string(&args[3])?;
    let new = frontend::parse(&text);
    let after = analysis::analyze(&text, &new);
    let mut changed = BTreeSet::new();
    let mut added = BTreeSet::new();
    let mut affected = BTreeSet::new();
    let mut untouched = vec![];
    for name in &new.order {
        let g = &new.functions[name];
        if let Some(f) = old.functions.get(name) {
            if f.tokens != g.tokens || src[f.start..f.end] != text[g.start..g.end] {
                changed.insert(name.clone());
            }
        } else {
            added.insert(name.clone());
        }
        // Source order is topological.
        if changed.contains(name) || added.contains(name) || !affected.is_disjoint(&g.calls) {
            affected.insert(name.clone());
        } else {
            untouched.push(name.clone());
        }
    }
    let removed = old
        .order
        .iter()
        .filter(|n| !new.functions.contains_key(*n))
        .cloned()
        .collect::<BTreeSet<_>>();
    let a = Revision::new(src, old);
    let b = Revision::new(&text, new);
    let mut rows = vec![];
    let mut effects = vec![];
    let mut reqs = vec![];
    let mut visible = "";
    for name in b.program.order.iter().filter(|n| affected.contains(*n)) {
        let (status, detail) = compare(name, &a, &b);
        if name == "main" {
            visible = status;
        }
        let key = quote(name);
        rows.push(format!(r#"{key}:{{"status":"{status}"{detail}}}"#));
        let metadata = &a
            .program
            .functions
            .get(name)
            .unwrap_or_else(|| b.function(name))
            .metadata;
        if !metadata.is_empty() {
            let state = if b
                .failure
                .as_ref()
                .is_some_and(|s| s.starts_with(&format!(r#"{{"symbol":{key},"#)))
            {
                "violated"
            } else {
                match status {
                    "changed" => "behaviour-changed",
                    "unchanged" => "unchanged",
                    "added" => "new",
                    _ => "review",
                }
            };
            reqs.push(format!(
                r#"{{{metadata},"symbol":{key},"status":"{state}"}}"#
            ));
        }
        if let Some(prior) = before.get(name) {
            if prior.effects != after[name].effects {
                effects.push(format!(
                    r#"{key}:{{"old":{},"new":{}}}"#,
                    strings(&prior.effects),
                    strings(&after[name].effects)
                ));
            }
        }
    }
    let summary = match visible {
        "changed" => "changes program output",
        "domain-changed" => "changes accepted inputs",
        "unchanged" => "no visible behaviour change (proved)",
        _ if changed.is_empty() && added.is_empty() && removed.is_empty() => "no changes",
        _ => "output impact unknown",
    };
    let defaults = match (a.default, b.default) {
        (Some(x), Some(y)) => (x != y).to_string(),
        _ => "null".into(),
    };
    let extra = if args.len() == 5 {
        format!(r#""not_affected_count":{}"#, untouched.len())
    } else {
        format!(r#""not_affected":{}"#, strings(&untouched))
    };
    println!(
        r#"{{"summary":{},"default_output_changes":{defaults},"changed":{},"added":{},"removed":{},"proof":{},"baseline_proof":{},"behaviour":{{{}}},"requirements":[{}],"effects_changed":{{{}}},{extra}}}"#,
        quote(summary),
        strings(&changed),
        strings(&added),
        strings(&removed),
        b.status(),
        a.status(),
        rows.join(","),
        reqs.join(","),
        effects.join(",")
    );
    Ok(())
}
