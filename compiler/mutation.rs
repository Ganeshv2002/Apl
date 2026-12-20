//! Deterministic, first-order mutations of return expressions. Source stays
//! immutable. Never pass an unproved mutant to the equivalence checker.
use super::{
    analysis, fail, frontend, invariants,
    ir::{self, Function, Kind, Program},
    quote,
    verification::{attempt, prove, Proofs},
};
use std::collections::{BTreeMap, BTreeSet};

const LIMIT: usize = 64;
const TOTAL: usize = 512;

struct Alternative {
    text: String,
    family: &'static str,
}

fn alternatives(
    src: &str,
    p: &Program,
    f: &Function,
    extended: bool,
    limit: usize,
) -> (Vec<Alternative>, bool) {
    let span = &f.return_span;
    let mut variants = vec![];
    let mut seen = BTreeSet::new();
    let mut truncated = false;
    let mut add = |text: String, family| {
        if !seen.insert(text.clone()) {
            return;
        }
        if variants.len() >= limit {
            truncated = true;
            return;
        }
        variants.push(Alternative { text, family });
    };
    if let Some(tags) = p.errors.get(&f.returns) {
        for tag in tags {
            add(format!("{}.{tag}", f.returns), "variant");
        }
    } else {
        for lit in ["0", "1"] {
            add(
                if f.returns == "Int" {
                    lit.into()
                } else {
                    format!("{}({lit})", f.returns)
                },
                "constant",
            );
        }
    }
    let typed = extended.then(|| super::domains::substitutions(src, p, f));
    let mut variable = |name: &str, family| {
        if let Some(convert) = &typed {
            if let Some(text) = convert(name) {
                let kind = if text == name { family } else { "conversion" };
                add(text, kind);
            }
        } else {
            add(name.to_owned(), family);
        }
    };
    for (param, _) in &f.params {
        variable(param, "parameter");
    }
    for b in f.groups.iter().flatten().filter(|b| !b.name.contains('.')) {
        variable(&b.name, "binding");
    }
    if extended {
        let mut swap = |pos: usize, from: &str, to: &str, family| {
            // Synthetic nodes (div_or, desugared conditions, error tags)
            // may share an offset. Only replace real tokens at their own spans.
            if pos < span.start || pos >= span.end || !src[pos..span.end].starts_with(from) {
                return;
            }
            let mut text = src[span.clone()].to_owned();
            text.replace_range(pos - span.start..pos - span.start + from.len(), to);
            add(text, family);
        };
        f.result.walk(&mut |e| match &e.kind {
            Kind::Binary(k, ..) => {
                let other = match k.as_str() {
                    "+" => "-",
                    "-" => "+",
                    "*" => "/",
                    "/" => "*",
                    "min" => "max",
                    "max" => "min",
                    _ => return,
                };
                swap(e.pos, k, other, "operator");
            }
            Kind::Select(c, ..) => {
                let other = match c.op.as_str() {
                    "==" => "!=",
                    "!=" => "==",
                    ">" => ">=",
                    ">=" => ">",
                    "<" => "<=",
                    "<=" => "<",
                    _ => return,
                };
                swap(c.pos, &c.op, other, "condition");
            }
            Kind::Literal(n) if span.contains(&e.pos) && src.as_bytes()[e.pos].is_ascii_digit() => {
                let digits = src[e.pos..span.end]
                    .bytes()
                    .take_while(u8::is_ascii_digit)
                    .count();
                let old = &src[e.pos..e.pos + digits];
                if old.parse::<i64>() != Ok(*n) {
                    return;
                }
                if *n > 0 {
                    swap(e.pos, old, &(n - 1).to_string(), "boundary");
                }
                if *n < i64::MAX {
                    swap(e.pos, old, &(n + 1).to_string(), "boundary");
                }
            }
            _ => {}
        });
    }
    (variants, truncated)
}

fn code(d: &str) -> &str {
    d.split_once(r#""code":""#)
        .and_then(|(_, s)| s.split_once('"'))
        .map_or("", |(c, _)| c)
}

fn killed(d: &str) -> bool {
    matches!(code(d), "E007" | "E008" | "E011" | "E012" | "E017")
}

// Recheck every transitive caller. Other proof DAGs were established on the
// same baseline, and only the selected return span can change.
fn mutant(
    src: &str,
    name: &str,
    start: usize,
    len: usize,
    base: &Proofs,
    affected: &BTreeSet<String>,
) -> Proofs {
    let p = frontend::parse(src);
    analysis::analyze(src, &p);
    if p.functions[name].return_span != (start..start + len) {
        fail(src, start, "E037", "Escaped expression");
    }
    let mut proofs = BTreeMap::new();
    for n in &p.order {
        if affected.contains(n) {
            let f = &p.functions[n];
            let proof = ir::lower(src, f, &proofs);
            proof.verify(src, n);
            invariants::generate(src, n, f, &p.functions);
            proofs.insert(n.clone(), proof);
        } else {
            proofs.insert(n.clone(), base[n].clone());
        }
    }
    proofs
}

fn suggestions(src: &str, f: &Function, survivors: &[String]) -> Vec<String> {
    let mut candidates = vec![];
    if f.returns == "Int" {
        candidates.push("result >= 0".to_string());
        for (key, _) in f.params.iter().take(8) {
            candidates.extend([format!("result <= {key}"), format!("result >= {key}")]);
        }
    }
    candidates.push(format!("result == {}", &src[f.return_span.clone()]));
    let mut found = vec![];
    for clause in candidates {
        let check = |expr: &str| {
            let mut text = src.to_owned();
            text.replace_range(f.return_span.clone(), expr);
            text.insert_str(f.return_keyword, &format!("ensures {clause}\n"));
            attempt(|| {
                let p = frontend::parse(&text);
                analysis::analyze(&text, &p);
                prove(&text, &p);
            })
        };
        if check(&src[f.return_span.clone()]).is_err() {
            continue;
        }
        let rejects: Vec<_> = survivors
            .iter()
            .filter(|v| check(v).is_err_and(|d| code(&d) == "E012"))
            .collect();
        if rejects.is_empty() {
            continue;
        }
        let exact = clause.starts_with("result == ");
        let caution = if exact {
            r#","caution":"Restates the implementation. Pair it with an independent test.""#
        } else {
            ""
        };
        let json = format!(
            r#"{{"ensures":{},"rejects":{}{caution}}}"#,
            quote(&clause),
            analysis::strings(rejects.iter().copied())
        );
        found.push((std::cmp::Reverse(rejects.len()), exact, json));
    }
    found.sort_by_key(|(count, exact, _)| (*count, *exact));
    found.into_iter().take(3).map(|(_, _, json)| json).collect()
}

pub(super) fn run(
    args: &[String],
    src: &str,
    p: &Program,
    map: &BTreeMap<String, analysis::Summary>,
    cases: &[super::cases::Case],
) {
    let audit = args[1] == "audit";
    let brief = args[1] == "mutation-summary";
    let names = args.get(3).map(std::slice::from_ref).unwrap_or(&p.order);
    if names.iter().any(|n| !p.functions.contains_key(n)) {
        fail(src, 0, "E031", "Unknown function");
    }
    let base = prove(src, p);
    if !cases.is_empty() {
        let name = &names[0];
        super::cases::baseline(src, name, &base[name], cases);
        if args[1] == "test" {
            println!(
                r#"{{"status":"passed","symbol":{},"cases":{}}}"#,
                quote(name),
                cases.len()
            );
            return;
        }
    }
    let mut killed_by_test = 0;
    let mut reports = vec![];
    let mut remaining = TOTAL;
    let mut gate = true;
    let mut totals = [0usize; 4];
    for name in names {
        if remaining == 0 {
            gate = false;
            break;
        }
        let f = &p.functions[name];
        let (_, affected) = analysis::impact(p, map, name);
        let (variants, truncated) = alternatives(src, p, f, !audit, LIMIT.min(remaining));
        remaining -= variants.len();
        let mut probes = vec![];
        let mut survivors = vec![];
        let mut unknown = truncated;
        let mut counts = [0usize; 4];
        for alt in variants {
            let mut text = src.to_owned();
            text.replace_range(f.return_span.clone(), &alt.text);
            let mut extra = String::new();
            let outcome = match attempt(|| {
                mutant(
                    &text,
                    name,
                    f.return_span.start,
                    alt.text.len(),
                    &base,
                    &affected,
                )
            }) {
                Err(d) => {
                    extra = format!(r#","code":{}"#, quote(code(&d)));
                    if !audit && !brief {
                        extra.push_str(&format!(r#","diagnostic":{d}"#));
                    }
                    if killed(&d) || (audit && code(&d) == "E033") {
                        0
                    } else {
                        3
                    }
                }
                Ok(changed) => {
                    if let Some(line) = super::cases::check(&text, name, &changed[name], cases) {
                        killed_by_test += 1;
                        extra = format!(r#","case_line":{line}"#);
                        0
                    } else {
                        match attempt(|| {
                            base[name].compare(src, name, f.return_keyword, &changed[name])
                        }) {
                            Ok(()) => 1,
                            Err(d)
                                if code(&d) == "E012"
                                    && d.contains(r#""violated":"result equivalence""#) =>
                            {
                                // The solver emits only identifier-to-integer pairs here.
                                let witness = d
                                    .split_once(r#""counterexample":"#)
                                    .and_then(|(_, s)| s.split_once('}'))
                                    .map_or_else(
                                        || quote("concrete defaults"),
                                        |(pairs, _)| format!("{pairs}}}"),
                                    );
                                extra = format!(r#","witness":{witness}"#);
                                survivors.push(alt.text.clone());
                                2
                            }
                            Err(d) => {
                                extra = format!(r#","diagnostic":{d}"#);
                                3
                            }
                        }
                    }
                }
            };
            counts[outcome] += 1;
            totals[outcome] += 1;
            // Selection affects presentation only. Count every probe before
            // retaining one witness and one unknown per symbol.
            if brief && (outcome < 2 || counts[outcome] > 1) {
                continue;
            }
            let status = ["rejected", "equivalent", "survived", "unknown"][outcome];
            let family = if audit {
                String::new()
            } else {
                format!(r#","family":"{}""#, alt.family)
            };
            probes.push(format!(
                r#"{{"alternative":{}{family},"status":"{status}"{extra}}}"#,
                quote(&alt.text)
            ));
        }
        unknown |= counts[3] > 0;
        let verdict = if counts[2] > 0 {
            "weak"
        } else if unknown {
            "inconclusive"
        } else {
            "no-witness"
        };
        gate &= verdict == "no-witness" && counts.iter().any(|&n| n > 0);
        if brief {
            reports.push(format!(
                r#"{{"symbol":{},"verdict":"{verdict}","truncated":{truncated},"survived":{},"unknown":{},"examples":[{}]}}"#,
                quote(name),counts[2],counts[3],probes.join(",")
            ));
            continue;
        }
        let mut fields = String::new();
        if audit && !survivors.is_empty() {
            let options = suggestions(src, f, &survivors);
            fields = format!(
                r#","actionable":{},"suggestions":[{}]"#,
                !options.is_empty(),
                options.join(",")
            );
            if options.is_empty() {
                fields.push_str(r#","note":"No simple stronger clause found. Add an exact ensures or an independent test if the alternatives matter.""#);
            }
        }
        let limit = if audit && !truncated {
            String::new()
        } else {
            format!(r#","truncated":{truncated}"#)
        };
        reports.push(format!(
            r#"{{"symbol":{},"verdict":"{verdict}"{limit},"probes":[{}]{fields}}}"#,
            quote(name),
            probes.join(",")
        ));
    }
    if audit {
        println!("{}", reports[0]);
        return;
    }
    let [rejected, equivalent, survived, unknown] = totals;
    let skipped = names.len() - reports.len();
    let score = if rejected + survived == 0 {
        "null".into()
    } else {
        format!("{:.6}", rejected as f64 / (rejected + survived) as f64)
    };
    let tests = if cases.is_empty() {
        String::new()
    } else {
        format!(
            r#","cases":{},"killed_by_test":{killed_by_test}"#,
            cases.len()
        )
    };
    let report = format!(
        r#"{{"gate":{gate}{tests},"skipped_symbols":{skipped},"rejected":{rejected},"equivalent":{equivalent},"survived":{survived},"unknown":{unknown},"score":{score},"reports":[{}]}}"#,
        reports.join(",")
    );
    if !gate && args[1] == "mutation-gate" {
        super::reject(report);
    }
    println!("{report}");
}
