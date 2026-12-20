//! Validate the scalar IR before any consumer sees it. All present values are
//! immutable copies. A parallel group's outputs become visible together.
use super::{fail,ir::*,quote};
use std::collections::{BTreeMap,BTreeSet};

#[derive(Default)]
pub struct Summary {
    pub effects:BTreeSet<String>,
    pub captures:Vec<BTreeSet<String>>,
    pub callers:BTreeSet<String>,
}

fn validate_expr(src:&str, e:&Int, names:&BTreeSet<String>, prior:&BTreeMap<String,Summary>,
                 p:&Program, calls:&mut BTreeSet<String>)->BTreeSet<String> {
    let mut reads=BTreeSet::new();
    e.walk(&mut |node| {
        let mut call=|name:&String,arity:usize| {
            if !prior.contains_key(name) || p.functions[name].params.len()!=arity {
                fail(src,node.pos,"E022","Unresolved typed call");
            }
            calls.insert(name.clone());
        };
        match &node.kind {
            Kind::Read(k)=>{ reads.insert(k.clone()); }
            Kind::Call(name,args)=>call(name,args.len()),
            Kind::Fold{list,count,reducer,..}=>{
                call(reducer,2);
                for i in 0..*count {reads.insert(format!("{list}.{i}"));}
            }
            _=>{}
        }
    });
    if !reads.is_subset(names) {fail(src,e.pos,"E005","Read outside binding scope");}
    reads
}

pub fn analyze(src:&str,p:&Program)->BTreeMap<String,Summary> {
    let mut map:BTreeMap<String,Summary>=BTreeMap::new();
    for name in &p.order {
        let f=&p.functions[name];
        let mut summary=Summary::default();
        let mut calls=BTreeSet::new();
        let mut names:BTreeSet<_>=f.params.iter().map(|(n,_)|n.clone()).collect();
        let mut check=|e:&Int,scope:&BTreeSet<String>|validate_expr(src,e,scope,&map,p,&mut calls);
        for group in &f.groups {
            let mut captures=BTreeSet::new();
            for binding in group {
                if binding.input {summary.effects.insert("args".into());}
                captures.extend(check(&binding.value,&names));
            }
            if group.len()>1 {
                summary.effects.insert("scoped_threads".into());
                summary.captures.push(captures);
            }
            for binding in group {
                if !names.insert(binding.name.clone()) {fail(src,binding.value.pos,"E003","Duplicate local");}
            }
        }
        check(&f.result,&names);
        for c in &f.requires {check(&c.left,&names);check(&c.right,&names);}
        names.insert("result".into());
        for c in &f.ensures {check(&c.left,&names);check(&c.right,&names);}
        if name=="main" {summary.effects.insert("stdout".into());}
        for callee in &calls {
            let dep=map.get_mut(callee).unwrap();
            summary.effects.extend(dep.effects.iter().cloned());
            dep.callers.insert(name.clone());
        }
        if let Some(allowed)=&f.allowed {
            if let Some(effect)=summary.effects.difference(allowed).next() {
                fail(src,f.start,"E035",&format!("{name} needs effect {effect}"));
            }
        }
        super::domains::validate(src,p,f);
        assert_eq!(calls,f.calls,"IR call graph drift");
        map.insert(name.clone(),summary);
    }
    map
}

pub(super) fn strings<'a>(values:impl IntoIterator<Item=&'a String>)->String {
    format!("[{}]",values.into_iter().map(|n|quote(n)).collect::<Vec<_>>().join(","))
}

pub(super) fn impact(p:&Program,map:&BTreeMap<String,Summary>,symbol:&str)->(BTreeSet<String>,BTreeSet<String>) {
    let f=&p.functions[symbol];
    let mut affected=BTreeSet::new();
    let mut pending=vec![symbol.to_string()];
    while let Some(n)=pending.pop() {
        if affected.insert(n.clone()) {pending.extend(map[&n].callers.iter().cloned());}
    }
    let mut dependencies=BTreeSet::new();
    let mut pending:Vec<_>=f.calls.iter().cloned().collect();
    while let Some(n)=pending.pop() {
        if dependencies.insert(n.clone()) {pending.extend(p.functions[&n].calls.iter().cloned());}
    }
    (dependencies,affected)
}

pub(super) fn contracts(src:&str,f:&Function)->String {
    let contracts=f.requires.iter().map(|c|("requires",c)).chain(f.ensures.iter().map(|c|("ensures",c)))
        .map(|(keyword,c)|quote(&clause_text(src,c,keyword))).collect::<Vec<_>>().join(",");
    format!("[{contracts}]")
}

pub fn deps(src:&str, p:&Program, map:&BTreeMap<String,Summary>, symbol:&str)->String {
    let Some(f)=p.functions.get(symbol) else {fail(src,0,"E031","Unknown function");};
    let info=&map[symbol];
    let (dependencies,affected)=impact(p,map,symbol);
    let contracts=contracts(src,f);
    let captures=info.captures.iter().map(strings).collect::<Vec<_>>().join(",");
    let line=src[..f.start].matches('\n').count()+1;
    format!(concat!(r#"{{"schema":1,"symbol":{},"line":{},"bytes":[{},{}],"parameters":{},"returns":{},"#,
        r#""calls":{},"callers":{},"dependencies":{},"recheck":{},"effects":{},"captures":[{}],"ownership":"immutable-copy","#,
        r#""return_keyword":{},"return_bytes":[{},{}],"signature":{},"contracts":{},"context":{{{}}},"verification":"not-run"}}"#),
        quote(symbol),line,f.start,f.end,strings(&f.types),quote(&f.returns),strings(&f.calls),strings(&info.callers),
        strings(&dependencies),strings(&affected),strings(&info.effects),captures,f.return_keyword,f.return_span.start,f.return_span.end,quote(&f.signature),contracts,f.metadata)
}

// Versioned, post-resolution interchange. Every integer expression carries
// its source byte offset. Predicates occupy distinct comparison slots.
fn pred(c:&Predicate)->String {
    format!(r#"["Bool",{},{},{},{}]"#,c.pos,quote(&c.op),expr(&c.left),expr(&c.right))
}
fn expr(e:&Int)->String {
    let payload=match &e.kind {
        Kind::Literal(n)=>format!(r#""literal",{n}"#),
        Kind::Convert(target,value)=>format!(r#""convert",{},{}"#,quote(target),expr(value)),
        Kind::Read(k)=>format!(r#""read",{}"#,quote(k)),
        Kind::Binary(op,a,b)=>format!(r#""binary",{},{},{}"#,quote(op),expr(a),expr(b)),
        Kind::Call(n,args)=>format!(r#""call",{},[{}]"#,quote(n),args.iter().map(expr).collect::<Vec<_>>().join(",")),
        Kind::Select(c,a,b)=>format!(r#""if",{},{},{}"#,pred(c),expr(a),expr(b)),
        Kind::Fold{list,count,initial,reducer}=>format!(r#""fold",{},{count},{},{}"#,quote(list),expr(initial),quote(reducer)),
    };
    format!(r#"["Int",{},{}]"#,e.pos,payload)
}
pub fn dump(p:&Program)->String {
    let rows=p.order.iter().map(|name|{
        let f=&p.functions[name];
        let groups=f.groups.iter().map(|g|{
            let bindings=g.iter().map(|b|format!("[{},{},{}]",quote(&b.name),b.input,expr(&b.value)))
                .collect::<Vec<_>>().join(",");
            format!("[{bindings}]")
        }).collect::<Vec<_>>().join(",");
        let clauses=|cs:&[Predicate]|cs.iter().map(pred).collect::<Vec<_>>().join(",");
        format!(concat!(r#"{{"name":{},"params":{},"types":{},"returns":{},"groups":[{}],"requires":[{}],"ensures":[{}],"value":{},"context":{{{}}}}}"#),
            quote(name),strings(f.params.iter().map(|(k,_)|k)),strings(&f.types),quote(&f.returns),groups,
            clauses(&f.requires),clauses(&f.ensures),expr(&f.result),f.metadata)
    }).collect::<Vec<_>>().join(",");
    let layouts=p.records.iter().map(|(k,v)|format!("{}:{}",quote(k),strings(v))).collect::<Vec<_>>().join(",");
    format!(r#"{{"schema":1,"records":{{{layouts}}},"functions":[{rows}]}}"#)
}

// Clauses after && in `requires a && b` start at the comparison. Show each with
// its keyword so a listed or violated clause reads as written.
pub(crate) fn clause_text(src:&str,c:&super::ir::Predicate,keyword:&str)->String {
    let text=src[c.span.clone()].split_whitespace().collect::<Vec<_>>().join(" ");
    if text.starts_with(keyword) {text} else {format!("{keyword} {text}")}
}
