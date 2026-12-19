//! Inference over the actual fold reducer, independent of its spelling.
//! Prefixes are mathematical summaries. Checked machine arithmetic and
//! reducer preconditions are still discharged by the ordinary proof pass.
use super::{fail,ir::*,proof::Solver,quote};

struct Rule {
    label: &'static str,
    equation: String,
    empty: String,
    extend: String,
    expected: String,
    transition: String,
}

fn read(e:&Int,name:&str)->bool {
    matches!(&e.kind, Kind::Read(key) if key==name)
}

fn infer(f:&Function)->Option<Rule> {
    let Kind::Binary(op,l,r)=&f.result.kind else {return None;};
    let acc=&f.params[0].0;
    let item=&f.params[1].0;
    // Only direct, exact recurrences. A similar function name is not evidence.
    let (other,reverse)=if read(l,acc) {(r,false)}
        else if read(r,acc) && op!="-" {(l,true)}
        else {return None;};
    if let Kind::Literal(k)=other.kind {
        if !matches!(op.as_str(),"+"|"-") {return None;}
        return Some(Rule{
            label:"stride",equation:format!("acc = initial {op} i * {k}"),
            empty:"0".into(),extend:"(+ p 1)".into(),
            expected:format!("({op} initial (* p {k}))"),
            transition:format!("({op} a {k})"),
        });
    }
    if !read(other,item) {return None;}
    let (label,form,empty,extend,expected)=match op.as_str() {
        "+"=>("sum","initial + sum(prefix)","0","(+ p x)","(+ initial p)"),
        "-"=>("subtract","initial - sum(prefix)","0","(+ p x)","(- initial p)"),
        "*"=>("product","initial * product(prefix)","1","(* p x)","(* initial p)"),
        "min"=>("minimum","min(initial, prefix)","initial","(ite (< p x) p x)","p"),
        _=>return None,
    };
    let transition=if op=="min" {"(ite (< a x) a x)".into()}
        else if reverse {format!("({op} x a)")} else {format!("({op} a x)")};
    Some(Rule{label,equation:format!("acc = {form}"),empty:empty.into(),
              extend:extend.into(),expected:expected.into(),transition})
}

// Disprove any possible violation of initialization, preservation or
// progress. Arbitrary p and x make this stronger than sampling prefixes.
fn induction(rule:&Rule)->String {
    let query=format!("(set-option :timeout 3000)
        (declare-const initial Int) (declare-const p Int)
        (declare-const x Int) (declare-const a Int)
        (declare-const i Int) (declare-const n Int)
        (define-fun summary ((p Int)) Int {})
        (assert (or
            (distinct initial (summary {}))
            (and (= a (summary p)) (distinct {} (summary {})))
            (and (<= 0 i) (< i n)
                 (not (and (<= (+ i 1) n)
                           (<= 0 (- n (+ i 1)))
                           (< (- n (+ i 1)) (- n i)))))))
        (check-sat)",rule.expected,rule.empty,rule.transition,rule.extend);
    Solver::new().ask(&query)
}

pub fn generate(src:&str,name:&str,f:&Function,funcs:&std::collections::BTreeMap<String,Function>)->Vec<String> {
    let mut reports=Vec::new();
    f.walk(&mut |expr| {
        let Kind::Fold{list,count,reducer,..}=&expr.kind else {return;};
        let (kind,equation)=match infer(&funcs[reducer]) {
            Some(rule)=>{
                match induction(&rule).as_str() {
                    "unsat"=>{},
                    "sat"=>fail(src,expr.pos,"E032","Invalid inferred fold invariant"),
                    _=>fail(src,expr.pos,"E018","Fold induction inconclusive")
                }
                (rule.label,quote(&rule.equation))
            }
            None=>("bounds-only","null".into()),
        };
        reports.push(format!(concat!(r#"{{"function":{},"offset":{},"list":{},"length":{},"reducer":{},"pattern":{},"#,
            r#""bounds":"0 <= i <= length","decreases":"length - i","invariant":{}}}"#),
            quote(name),expr.pos,quote(list),count,quote(reducer),quote(kind),equation));
    });
    reports
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn induction_rejects_wrong_initialization_and_step() {
        let mut sum=Rule {
            label:"sum", equation:String::new(), empty:"0".into(),
            extend:"(+ p x)".into(), expected:"(+ initial p)".into(),
            transition:"(+ a x)".into(),
        };
        assert_eq!(induction(&sum),"unsat");
        sum.empty="1".into();
        assert_eq!(induction(&sum),"sat");
        sum.empty="0".into();
        sum.transition="(- a x)".into();
        assert_eq!(induction(&sum),"sat");
    }
}
