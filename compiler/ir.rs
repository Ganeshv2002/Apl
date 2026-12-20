//! Typed, resolved, immutable IR. Comparisons cannot inhabit integer slots.
//! Record fields and list elements have collision-free qualified local names.
use std::collections::{BTreeMap,BTreeSet};
use super::{fail,proof::Proof};

pub struct Program {
    pub domains:BTreeSet<String>,
    pub errors:BTreeMap<String,Vec<String>>,
    pub order: Vec<String>,
    pub functions: BTreeMap<String, Function>,
    pub records: BTreeMap<String, Vec<String>>,
}

pub struct Function {
    pub allowed: Option<BTreeSet<String>>,
    pub signature: String,
    pub returns: String,
    pub tokens: Vec<String>,
    pub types: Vec<String>,
    pub params: Vec<(String,usize)>,
    pub groups: Vec<Vec<Binding>>,
    pub requires: Vec<Predicate>,
    pub ensures: Vec<Predicate>,
    pub result: Int,
    pub return_keyword: usize,
    pub return_span: std::ops::Range<usize>,
    pub calls: BTreeSet<String>,
    pub metadata: String,
    pub start: usize,
    pub end: usize,
}

pub struct Binding {
    pub name: String,
    pub value: Int,
    pub input: bool,
}
impl Binding {
    pub fn local(name:String,value:Int)->Self {Self{name,value,input:false}}
}

#[derive(Clone)]
pub struct Predicate {
    pub span: std::ops::Range<usize>,
    pub pos: usize,
    pub op: String,
    pub left: Int,
    pub right: Int,
}

#[derive(Clone)]
pub struct Int {
    pub pos: usize,
    pub kind: Kind,
}
#[derive(Clone)]
pub enum Kind {
    Literal(i64),
    Convert(String,Box<Int>),
    Read(String),
    Binary(String,Box<Int>,Box<Int>),
    Select(Box<Predicate>,Box<Int>,Box<Int>),
    Call(String,Vec<Int>),
    Fold { list:String, count:usize, initial:Box<Int>, reducer:String },
}

impl Int {
    pub fn binary(pos:usize,op:&str,a:Int,b:Int)->Self {
        Self{pos,kind:Kind::Binary(op.into(),Box::new(a),Box::new(b))}
    }
    // Traverse in evaluation order. A fold's list is an immutable local.
    pub fn walk(&self, visit:&mut impl FnMut(&Int)) {
        match &self.kind {
            Kind::Convert(_,value)=>value.walk(visit),
            Kind::Binary(_,a,b)=>{a.walk(visit);b.walk(visit);}
            Kind::Select(cond,a,b)=>{
                cond.left.walk(visit);cond.right.walk(visit);a.walk(visit);b.walk(visit);
            }
            Kind::Call(_,args)=>for arg in args {arg.walk(visit);},
            Kind::Fold{initial,..}=>initial.walk(visit),
            _=>{}
        }
        visit(self);
    }
}

impl Function {
    pub fn walk(&self,visit:&mut impl FnMut(&Int)) {
        for b in self.groups.iter().flatten() { b.value.walk(visit); }
        for c in self.requires.iter().chain(&self.ensures) {
            c.left.walk(visit); c.right.walk(visit);
        }
        self.result.walk(visit);
    }
}

// Reconstruct obligations from resolved names. Reuse exactly the same IR
// that reaches the emitter, including branch boundaries and fold order.
pub fn lower(src:&str,f:&Function,prior:&BTreeMap<String,Proof>)->Proof {
    lower_with(src,f,prior,None)
}

// Only the domain gate attaches additional assertions. They never become
// assumptions at callers or entries in the ordinary proof cache.
pub(super) fn lower_with(src:&str,f:&Function,prior:&BTreeMap<String,Proof>,
                         range:Option<&super::domains::Range>)->Proof {
    struct Lower<'a> { range:Option<&'a super::domains::Range<'a>>, src:&'a str, prior:&'a BTreeMap<String,Proof>, p:Proof }
    impl Lower<'_> {
        fn expr(&mut self,e:&Int)->usize {
            let pos=e.pos;
            let value=match &e.kind {
                Kind::Literal(n)=>self.p.number(pos,*n),
                Kind::Convert(_,value)=>self.expr(value),
                Kind::Read(k)=>self.p.names[k],
                Kind::Binary(op,a,b)=>{
                    let (x,y)=(self.expr(a),self.expr(b));
                    self.p.math(pos,op,x,y)
                }
                Kind::Select(c,a,b)=>{
                    let (x,y)=(self.expr(&c.left),self.expr(&c.right));
                    self.p.branch(c.pos,&c.op,x,y);
                    let yes=self.expr(a);
                    self.p.otherwise(pos);
                    let no=self.expr(b);
                    self.p.choose(pos,yes,no)
                }
                Kind::Call(name,args)=>{
                    let ids:Vec<_>=args.iter().map(|v|self.expr(v)).collect();
                    self.p.apply(self.src,pos,name,&self.prior[name],&ids)
                }
                Kind::Fold{list,count,initial,reducer}=>{
                    let mut id=self.expr(initial);
                    for i in 0..*count {
                        let item=self.p.names[&format!("{list}.{i}")];
                        id=self.p.apply(self.src,pos,reducer,&self.prior[reducer],&[id,item]);
                    }
                    id
                }
            };
            if let Some(range)=self.range {
                range.expression(&mut self.p,e,value);
            }
            value
        }
        fn contracts(&mut self,cs:&[Predicate],post:bool) {
            for c in cs {
                let (a,b)=(self.expr(&c.left),self.expr(&c.right));
                self.p.guard(c.pos,&c.op,a,b,post,super::analysis::clause_text(self.src,c,if post {"ensures"} else {"requires"}));
            }
        }
    }
    let mut l=Lower{src,prior,range,p:Proof::default()};
    for (key,pos) in &f.params {
        let id=l.p.input(*pos,key,0);
        l.p.names.insert(key.clone(),id);
    }
    for b in f.groups.iter().flatten() {
        let id=if b.input {
            let Kind::Literal(n)=b.value.kind else {fail(src,b.value.pos,"E019","Expected literal input");};
            l.p.input(b.value.pos,&b.name,n)
        } else {l.expr(&b.value)};
        l.p.names.insert(b.name.clone(),id);
    }
    l.contracts(&f.requires,false);
    if let Some(r)=range {r.parameters(&mut l.p,f);}
    l.p.begin_post();
    l.contracts(&f.ensures,true);
    l.p.end_post();
    l.p.result=l.expr(&f.result);
    l.p
}
