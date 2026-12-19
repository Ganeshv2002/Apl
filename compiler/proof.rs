// Side-effect-free integer obligations. Indexes always point to earlier operands.
use std::{collections::HashMap, ffi::{c_char,c_void,CStr,CString}};
use super::{fail,quote};

type Ptr = *mut c_void;
#[cfg_attr(target_os="linux",link(name="libz3.so.4",kind="dylib",modifiers="+verbatim"))]
#[cfg_attr(not(target_os="linux"),link(name="z3"))]
extern "C" {
    fn Z3_mk_config() -> Ptr;
    fn Z3_del_config(c:Ptr);
    fn Z3_mk_context(c:Ptr) -> Ptr;
    fn Z3_del_context(c:Ptr);
    fn Z3_eval_smtlib2_string(c:Ptr, text:*const c_char) -> *const c_char;
}
struct Solver(Ptr);
impl Solver {
    fn new() -> Self {
        // Z3 owns its buffers. Copy every response before the next query.
        unsafe {
            let config=Z3_mk_config();
            let ctx=Z3_mk_context(config);
            Z3_del_config(config);
            Solver(ctx)
        }
    }
    fn ask(&self, query:&str) -> String {
        let input=CString::new(query).unwrap();
        unsafe {
            let ptr=Z3_eval_smtlib2_string(self.0,input.as_ptr());
            if ptr.is_null() { return "unknown".into(); }
            CStr::from_ptr(ptr).to_string_lossy().trim().to_string()
        }
    }
}
impl Drop for Solver {
    fn drop(&mut self) { unsafe { Z3_del_context(self.0); } }
}

#[derive(Clone)]
pub struct Expr { pub code:String, pub id:usize }
#[derive(Clone)]
enum Op {
    Literal(i64), Input(String,i64), Result,
    Branch(String,usize,usize), Otherwise, Choose(usize,usize),
    CallRequires(String,usize,usize),
    Math(String,usize,usize), Guard(String,usize,usize,bool),
}
#[derive(Default)]
pub struct Proof {
    nodes:Vec<(usize,Op)>,
    derived:std::collections::HashSet<usize>,
    pub names:HashMap<String,usize>,
    post_start:usize,
    post_end:usize,
    pub result:usize,
}
impl Proof {
    fn push(&mut self,pos:usize,op:Op) -> usize {
        let id=self.nodes.len();
        self.nodes.push((pos,op));
        id
    }
    pub fn number(&mut self,pos:usize,n:i64) -> usize {self.push(pos,Op::Literal(n))}
    pub fn input(&mut self,pos:usize,name:&str,n:i64) -> usize {
        self.push(pos,Op::Input(name.into(),n))
    }
    pub fn math(&mut self,pos:usize,op:&str,a:usize,b:usize) -> usize {
        self.push(pos,Op::Math(op.into(),a,b))
    }
    pub fn branch(&mut self,pos:usize,op:&str,a:usize,b:usize) -> usize {
        self.push(pos,Op::Branch(op.into(),a,b))
    }
    pub fn otherwise(&mut self,pos:usize) -> usize {self.push(pos,Op::Otherwise)}
    pub fn choose(&mut self,pos:usize,a:usize,b:usize) -> usize {self.push(pos,Op::Choose(a,b))}
    pub fn guard(&mut self,pos:usize,op:&str,a:usize,b:usize,post:bool) {
        self.push(pos,Op::Guard(op.into(),a,b,post));
    }
    pub fn begin_post(&mut self) {
        self.post_start=self.nodes.len();
        let id=self.push(0,Op::Result);
        self.names.insert("result".into(),id);
    }
    pub fn end_post(&mut self) {self.post_end=self.nodes.len();}
    fn order(&self) -> impl Iterator<Item=usize> {
        (0..self.post_start).chain(self.post_end..self.nodes.len()).chain(self.post_start..self.post_end)
    }
    // Instantiate an already proved helper at a call site. Its own requirements
    // become caller obligations. Its body supplies the exact result expression.
    // Safety of derived math and nested calls was established in the callee.
    pub fn apply(&mut self,src:&str,pos:usize,helper:&Proof,args:&[Expr]) -> usize {
        if self.nodes.len()+helper.nodes.len()>100_000 {
            fail(src,pos,"E024","Expanded proof exceeds the node budget");
        }
        let mut map=vec![0;helper.nodes.len()];
        let mut params=args.iter();
        for i in (0..helper.post_start).chain(helper.post_end..helper.nodes.len()) {
            map[i]=match &helper.nodes[i].1 {
                Op::Input(..)=>params.next().unwrap().id,
                Op::Literal(n)=>self.number(pos,*n),
                Op::Branch(op,a,b)=>self.branch(pos,op,map[*a],map[*b]),
                Op::Otherwise=>self.otherwise(pos),
                Op::Choose(a,b)=>self.choose(pos,map[*a],map[*b]),
                Op::Math(op,a,b)=>{
                    let id=self.math(pos,op,map[*a],map[*b]);
                    self.derived.insert(id);
                    id
                }
                Op::Guard(op,a,b,false)=>self.push(pos,Op::CallRequires(op.clone(),map[*a],map[*b])),
                Op::CallRequires(..)=>continue,
                _=>unreachable!()
            };
        }
        map[helper.result]
    }
    pub fn input_count(&self) -> usize {
        self.nodes.iter().filter(|(_,op)|matches!(op,Op::Input(..))).count()
    }
    pub fn verify(&self,src:&str,helper:bool) {
        let inputs=self.input_count();
        if helper && inputs>0 {
            self.symbolic(src,true);
            return;
        }
        // Constant propagation also checks the concrete defaults of symbolic inputs.
        let mut active=true;
        let mut stack=Vec::new();
        let mut v=vec![0i64;self.nodes.len()];
        for i in self.order() {
            let (pos,op)=&self.nodes[i];
            v[i]=match op {
                Op::Branch(k,a,b)=>{
                    let (x,y)=(v[*a],v[*b]);
                    let condition=match k.as_str() {
                        "<"=>x<y,">"=>x>y,"<="=>x<=y,">="=>x>=y,"=="=>x==y,"!="=>x!=y,
                        _=>unreachable!()
                    };
                    stack.push((active,condition));
                    active &= condition;
                    0
                }
                Op::Otherwise=>{
                    let &(outer,condition)=stack.last().unwrap();
                    active=outer && !condition;
                    0
                }
                Op::Choose(a,b)=>{
                    let (outer,condition)=stack.pop().unwrap();
                    active=outer;
                    v[if condition {*a} else {*b}]
                }
                _ if !active=>0,
                Op::Input(_,n)|Op::Literal(n)=>*n,
                Op::Result=>v[self.result],
                Op::Math(k,a,b)=>{
                    let (x,y)=(v[*a],v[*b]);
                    match k.as_str() {
                        "+"=>x.checked_add(y), "-"=>x.checked_sub(y), "*"=>x.checked_mul(y),
                        "/" if y==0=>fail(src,*pos,"E007","Division by zero"),
                        "/"=>x.checked_div(y), "min"=>Some(x.min(y)), _=>unreachable!()
                    }.unwrap_or_else(||fail(src,*pos,"E008","Signed 64-bit overflow"))
                }
                Op::Guard(k,a,b,_)|Op::CallRequires(k,a,b)=>{
                    let (x,y)=(v[*a],v[*b]);
                    let valid=match k.as_str() {
                        "<"=>x<y,">"=>x>y,"<="=>x<=y,">="=>x>=y,"=="=>x==y,"!="=>x!=y,
                        _=>unreachable!()
                    };
                    if !valid { fail(src,*pos,if matches!(op,Op::Guard(_,_,_,true)) {"E012"} else {"E011"},"Contract failed for concrete values"); }
                    0
                }
            }
        }
        if inputs!=0 {self.symbolic(src,false);}
    }
    fn symbolic(&self,src:&str,helper:bool) {
        let solver=Solver::new();
        let mut script=String::from("(set-option :timeout 3000)\n(define-fun safe ((n Int)) Bool (and (<= (- 9223372036854775808) n) (<= n 9223372036854775807)))\n");
        let mut inputs=Vec::new();
        for (i,(_,op)) in self.nodes.iter().enumerate() {
            if let Op::Input(name,_)=op {
                inputs.push((name,i));
                script.push_str(&format!("(declare-const t{i} Int)(assert (safe t{i}))\n"));
            }
        }
        // SMT terms are total. Only assert safety on a reachable path.
        let mut path:Vec<(usize,bool)>=Vec::new();
        for i in self.order() {
            let (pos,op)=&self.nodes[i];
            let mut obligation=None;
            let term=match op {
                Op::Input(..)=>continue,
                Op::Branch(k,a,b)=>{
                    let cmp=match k.as_str() {"=="=>"=","!="=>"distinct",x=>x};
                    script.push_str(&format!("(define-fun p{i} () Bool ({cmp} t{a} t{b}))\n"));
                    path.push((i,true));
                    continue;
                }
                Op::Otherwise=>{path.last_mut().unwrap().1=false;continue;}
                Op::Choose(a,b)=>{
                    let (test,_)=path.pop().unwrap();
                    format!("(ite p{test} t{a} t{b})")
                }
                Op::Literal(n)=>n.to_string(),
                Op::Result=>format!("t{}",self.result),
                Op::Math(k,a,b)=>{
                    let safe=format!("(safe t{i})");
                    if !self.derived.contains(&i) { obligation=Some((if k=="/" {format!("(and (distinct t{b} 0) {safe})")} else {safe},"E017")); }
                    match k.as_str() {
                        "min"=>format!("(ite (<= t{a} t{b}) t{a} t{b})"),
                        "/"=>format!("(let ((q (div (abs t{a}) (abs t{b})))) (ite (= (< t{a} 0) (< t{b} 0)) q (- q)))"),
                        _=>format!("({k} t{a} t{b})")
                    }
                }
                Op::Guard(k,a,b,_)|Op::CallRequires(k,a,b)=>{
                    let cmp=match k.as_str() {"=="=>"=","!="=>"distinct",x=>x};
                    let predicate=format!("({cmp} t{a} t{b})");
                    if matches!(op,Op::Guard(_,_,_,false)) {
                        script.push_str(&format!("(assert {predicate})\n"));
                        continue;
                    }
                    obligation=Some((predicate,if matches!(op,Op::CallRequires(..)) {"E011"} else {"E012"}));
                    "0".into()
                }
            };
            script.push_str(&format!("(define-fun t{i} () Int {term})\n"));
            if let Some((mut good,code))=obligation {
                for &(test,positive) in path.iter().rev() {
                    let cond=if positive {format!("p{test}")} else {format!("(not p{test})")};
                    good=format!("(=> {cond} {good})");
                }
                script.push_str(&format!("(push)(assert (not {good}))(check-sat)"));
                match solver.ask(&script).as_str() {
                    "unsat"=>{},
                    "sat"=>{
                        let mut pairs=Vec::new();
                        for (name,j) in &inputs {
                            let raw=solver.ask(&format!("(get-value (t{j}))"));
                            let val=raw.strip_prefix(&format!("((t{j} ")).and_then(|s|s.strip_suffix("))"))
                                .map(|s|s.replace("(- ","-").replace(')',"")).and_then(|s|s.parse::<i64>().ok())
                                .unwrap_or_else(||fail(src,*pos,"E018","Invalid solver model"));
                            pairs.push(format!("{}:{val}",quote(name)));
                        }
                        let line=src[..*pos].matches('\n').count()+1;
                        let col=src[..*pos].rsplit('\n').next().unwrap().chars().count()+1;
                        let msg=if code=="E017" {"Possible overflow or division by zero"} else if code=="E011" {"Call violates precondition"} else {"Postcondition violated"};
                        super::reject(format!(r#"{{"code":"{code}","line":{line},"column":{col},"message":"{msg}","counterexample":{{{}}}}}"#,pairs.join(",")))
                    }
                    _=>fail(src,*pos,"E018","Proof inconclusive"),
                }
                script=format!("(pop)(assert {good})\n");
            }
        }
        // Named parameters have no concrete default to witness feasibility.
        if helper {
            script.push_str("(check-sat)");
            match solver.ask(&script).as_str() {
                "sat"=>{},
                "unsat"=>fail(src,self.nodes[0].0,"E020","Inconsistent helper preconditions"),
                _=>fail(src,self.nodes[0].0,"E018","Proof inconclusive"),
            }
        }
    }
}
