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
enum Op {
    Literal(i64), Input(String,i64), Result,
    Math(String,usize,usize), Guard(String,usize,usize,bool),
}
#[derive(Default)]
pub struct Proof {
    nodes:Vec<(usize,Op)>,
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
    pub fn check(&self,src:&str) -> usize {
        let inputs=self.nodes.iter().filter(|(_,op)|matches!(op,Op::Input(..))).count();
        // Constant propagation also checks the concrete defaults of symbolic inputs.
        let mut v=vec![0i64;self.nodes.len()];
        for i in self.order() {
            let (pos,op)=&self.nodes[i];
            v[i]=match op {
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
                Op::Guard(k,a,b,post)=>{
                    let (x,y)=(v[*a],v[*b]);
                    let valid=match k.as_str() {
                        "<"=>x<y,">"=>x>y,"<="=>x<=y,">="=>x>=y,"=="=>x==y,"!="=>x!=y,
                        _=>unreachable!()
                    };
                    if !valid { fail(src,*pos,if *post {"E012"} else {"E011"},"Contract failed for concrete values"); }
                    0
                }
            }
        }
        if inputs!=0 {self.symbolic(src);}
        inputs
    }
    fn symbolic(&self,src:&str) {
        let solver=Solver::new();
        let mut script=String::from("(set-option :timeout 3000)\n(define-fun safe ((n Int)) Bool (and (<= (- 9223372036854775808) n) (<= n 9223372036854775807)))\n");
        let mut inputs=Vec::new();
        for (i,(_,op)) in self.nodes.iter().enumerate() {
            if let Op::Input(name,_)=op {
                inputs.push((name,i));
                script.push_str(&format!("(declare-const t{i} Int)(assert (safe t{i}))\n"));
            }
        }
        for i in self.order() {
            let (pos,op)=&self.nodes[i];
            let mut obligation=None;
            let term=match op {
                Op::Input(..)=>continue,
                Op::Literal(n)=>n.to_string(),
                Op::Result=>format!("t{}",self.result),
                Op::Math(k,a,b)=>{
                    let safe=format!("(safe t{i})");
                    obligation=Some((if k=="/" {format!("(and (distinct t{b} 0) {safe})")} else {safe},"E017"));
                    match k.as_str() {
                        "min"=>format!("(ite (<= t{a} t{b}) t{a} t{b})"),
                        "/"=>format!("(let ((q (div (abs t{a}) (abs t{b})))) (ite (= (< t{a} 0) (< t{b} 0)) q (- q)))"),
                        _=>format!("({k} t{a} t{b})")
                    }
                }
                Op::Guard(k,a,b,post)=>{
                    let cmp=match k.as_str() {"=="=>"=","!="=>"distinct",x=>x};
                    let predicate=format!("({cmp} t{a} t{b})");
                    if !post {
                        script.push_str(&format!("(assert {predicate})\n"));
                        continue;
                    }
                    obligation=Some((predicate,"E012"));
                    "0".into()
                }
            };
            script.push_str(&format!("(define-fun t{i} () Int {term})\n"));
            if let Some((good,code))=obligation {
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
                        let msg=if code=="E017" {"Possible overflow or division by zero"} else {"Postcondition violated"};
                        eprintln!(r#"{{"code":"{code}","line":{line},"column":{col},"message":"{msg}","counterexample":{{{}}}}}"#,pairs.join(","));
                        std::process::exit(1)
                    }
                    _=>fail(src,*pos,"E018","Proof inconclusive"),
                }
                script=format!("(pop)(assert {good})\n");
            }
        }
        // Passing concrete defaults already witness satisfiable requirements.
    }
}
