//! Nominal units use i64 storage. No implicit conversions between units.
use super::{ir::*,fail};
use std::collections::BTreeMap;

fn same(src:&str,pos:usize,expected:&str,actual:&str) {
    if expected!=actual {
        // Type names are ASCII identifiers from the parser.
        fail(src,pos,"E033",&format!("Expected {expected}, found {actual}"));
    }
}

fn parameters(f:&Function,p:&Program)->Vec<String> {
    let mut result=Vec::new();
    for ty in &f.types {
        match p.records.get(ty) {
            Some(fields)=>result.extend(fields.iter().map(|_|"Int".to_owned())),
            None=>result.push(ty.clone()),
        }
    }
    result
}

struct Scope<'a> {
    src:&'a str,
    program:&'a Program,
    names:BTreeMap<String,String>,
}

impl Scope<'_> {
    fn predicate(&self,c:&Predicate) {
        same(self.src,c.pos,&self.infer(&c.left),&self.infer(&c.right));
    }

    fn infer(&self,e:&Int)->String {
        match &e.kind {
            Kind::Literal(_)=>"Int".into(),
            Kind::Read(n)=>self.names[n].clone(),
            Kind::Convert(target,value)=>{
                let from=self.infer(value);
                if self.program.errors.contains_key(&from) {fail(self.src,e.pos,"E036","Cannot cast error values");}
                if target!="Int" {same(self.src,e.pos,"Int",&from);}
                target.clone()
            }
            Kind::Binary(op,a,b)=>{
                let left=self.infer(a);
                let right=self.infer(b);
                if self.program.errors.contains_key(&left) || self.program.errors.contains_key(&right) {
                    fail(self.src,e.pos,"E036","Cannot use arithmetic on error values");
                }
                match op.as_str() {
                    "*" if left=="Int"=>return right,
                    "*"|"/"=>same(self.src,b.pos,"Int",&right),
                    _=>same(self.src,b.pos,&left,&right),
                }
                left
            }
            Kind::Select(test,a,b)=>{
                self.predicate(test);
                let t=self.infer(a);
                same(self.src,b.pos,&t,&self.infer(b));
                t
            }
            Kind::Call(name,args)=>{
                let helper=&self.program.functions[name];
                for (arg,ty) in args.iter().zip(parameters(helper,self.program)) {
                    same(self.src,arg.pos,&ty,&self.infer(arg));
                }
                helper.returns.clone()
            }
            Kind::Fold{initial,reducer,..}=>{
                same(self.src,initial.pos,"Int",&self.infer(initial));
                same(self.src,e.pos,"Int",&self.program.functions[reducer].returns);
                "Int".into()
            }
        }
    }
}

pub fn validate(src:&str,p:&Program,f:&Function) {
    checked_scope(src,p,f);
}

fn checked_scope<'a>(src:&'a str,p:&'a Program,f:&Function)->Scope<'a> {
    let names=f.params.iter().map(|(n,_)|n.clone()).zip(parameters(f,p)).collect();
    let mut scope=Scope{src,program:p,names};
    for group in &f.groups {
        for binding in group {
            let ty=scope.infer(&binding.value);
            if binding.name.contains('.') {same(src,binding.value.pos,"Int",&ty);}
            scope.names.insert(binding.name.clone(),ty);
        }
    }
    for pre in &f.requires {scope.predicate(pre);}
    same(src,f.result.pos,&f.returns,&scope.infer(&f.result));
    scope.names.insert("result".into(),f.returns.clone());
    for post in &f.ensures {scope.predicate(post);}
    scope
}

// Reuse the checked types, including flattened record parameters and locals.
// A nominal unit mix-up is a useful executable fault when made explicit.
// Error tags have no legal conversion to or from an integer.
pub(super) fn substitutions<'a>(src:&'a str,p:&'a Program,f:&'a Function)
    -> impl Fn(&str)->Option<String> + 'a {
    let scope=checked_scope(src,p,f);
    move |name| {
        let from=&scope.names[name];
        let to=&f.returns;
        if from==to {return Some(name.to_string());}
        if p.errors.contains_key(from) || p.errors.contains_key(to) {return None;}
        let raw=if from=="Int" {name.to_string()} else {format!("Int({name})")};
        Some(if to=="Int" {raw} else {format!("{to}({raw})")})
    }
}

include!("ranges.rs");
