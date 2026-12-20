//! Rust backend. No source parsing or proof construction.
use super::ir::*;

fn expr(e:&Int)->String {
    match &e.kind {
        Kind::Literal(n) if *n==i64::MIN=>"i64::MIN".into(),
        Kind::Literal(n) if *n<0=>format!("({n}i64)"),
        Kind::Literal(n)=>format!("{n}i64"),
        Kind::Read(key)=>variable(key),
        Kind::Convert(_,value)=>expr(value),
        Kind::Binary(op,a,b)=>{
            let (a,b)=(expr(a),expr(b));
            let method=match op.as_str() {
                "min"=>return format!("std::cmp::min({a}, {b})"),
                "max"=>return format!("std::cmp::max({a}, {b})"),
                "+"=>"add","-"=>"sub","*"=>"mul","/"=>"div",_=>unreachable!()
            };
            format!("({a}).checked_{method}({b}).expect(\"arithmetic error\")")
        }
        Kind::Select(c,a,b)=>format!("if {} {} {} {{ {} }} else {{ {} }}",
            expr(&c.left),c.op,expr(&c.right),expr(a),expr(b)),
        Kind::Call(name,args)=>format!("apl_{name}({})",args.iter().map(expr).collect::<Vec<_>>().join(", ")),
        Kind::Fold{list,count,initial,reducer}=>{
            let mut value=expr(initial);
            for i in 0..*count {
                let item=variable(&format!("{list}.{i}"));
                value=format!("apl_{reducer}({value}, {item})");
            }
            value
        }
    }
}

fn checks(cs:&[Predicate],code:&str)->String {
        let clauses:Vec<_>=cs.iter().map(|c|(expr(&c.left),c.op.as_str(),expr(&c.right))).collect();
        let mut conditions = Vec::new();
        let mut i=0;
        while i < clauses.len() {
            let (var,op,lo) = &clauses[i];
            // Only combine adjacent checks on the same immutable value with
            // literal bounds. An arbitrary expression might trap if evaluated early.
            if let Some((var2,"<=",hi)) = clauses.get(i+1) {
                if *op == ">=" && var == var2 && var.starts_with("v_")
                    && literal(lo) && literal(hi) {
                    conditions.push(format!("!({lo}..={hi}).contains(&{var})"));
                    i+=2;
                    continue;
                }
            }
            conditions.push(format!("!({var} {op} {lo})"));
            i+=1;
        }
        if conditions.is_empty() { return String::new(); }
        format!("    if {} {{ eprintln!(\"{code}\"); std::process::exit(1); }}\n",conditions.join(" || "))
    }

pub fn emit(symbol:&str,f:&Function,trace:bool)->String {
    let params=f.params.iter().map(|(k,_)|format!("{}: i64",variable(k))).collect::<Vec<_>>();
    let mut out=if symbol=="main" {String::from("fn main() {\n")}
                else {format!("fn apl_{symbol}({}) -> i64 {{\n",params.join(", "))};
    let count=f.groups.iter().flatten().filter(|b|b.input).count();
    if count>0 {out.push_str(&include_str!("inputs.rs.txt").replace("COUNT",&count.to_string()));}
    let mut input_index=0;
    for group in &f.groups {
        if group.len()==1 {
            let b=&group[0];
            let mut value=expr(&b.value);
            if b.input {
                value=format!("apl_args.get({input_index}).copied().unwrap_or({value})");
                input_index+=1;
            }
            out.push_str(&format!("    let {} = {value};\n",variable(&b.name)));
        } else {
            let pending:Vec<_>=group.iter().map(|b|(&b.name,expr(&b.value))).collect();
                let names=pending.iter().map(|(n,_)|format!("v_{n}")).collect::<Vec<_>>().join(", ");
                out.push_str(&format!("    let ({names}) = std::thread::scope(|scope| {{\n"));
                for (n,val) in &pending {
                    if trace {
                        out.push_str(&format!("        let id_{n} = apl_schedule::child();\n        let h_{n} = scope.spawn(move || apl_schedule::worker(id_{n}, || {val}));\n"));
                    } else {
                        out.push_str(&format!("        let h_{n} = scope.spawn(move || {val});\n"));
                    }
                }
                for (n,_) in &pending {
                    out.push_str(&format!("        let r_{n} = h_{n}.join();\n"));
                }
                let values=pending.iter().map(|(n,_)|format!("r_{n}.expect(\"concurrent task failed\")")).collect::<Vec<_>>().join(", ");
                out.push_str(&format!("        ({values})\n    }});\n"));
        }
    }
    out.push_str(&checks(&f.requires,"E011"));
    let post=checks(&f.ensures,"E012");
    let value=expr(&f.result);
        out.push_str(&format!("    let v_result = {value};\n{post}"));
        if symbol=="main" {out.push_str("    println!(\"{}\", v_result);\n}\n");}
        else {out.push_str("    v_result\n}\n");}
    out
}

fn variable(key:&str) -> String {
    match key.split_once('.') {
        Some((name,field))=>format!("f{}_{name}_{field}",name.len()),
        None=>format!("v_{key}"),
    }
}

fn literal(s: &str) -> bool {
    s.strip_suffix("i64").is_some_and(|x| x.parse::<i64>().is_ok())
}
