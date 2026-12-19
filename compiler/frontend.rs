//! Source parsing and declaration resolution. Lowering is still inline.
use super::{fail, quote, proof::{Proof, Expr}};
use std::collections::{BTreeMap, BTreeSet, HashSet};

pub(super) struct Program {
    pub order: Vec<String>,
    pub functions: BTreeMap<String, Function>,
    pub records: BTreeMap<String, Vec<String>>,
}

pub(super) fn parse(src: &str) -> Program {
    let mut parser=Parser{tokens:Vec::new(),proof:Proof::default(),src,offset:0,token:"",names:HashSet::new(),
                          records:BTreeMap::new(),objects:BTreeMap::new(),lists:BTreeMap::new(),functions:BTreeMap::new(),calls:BTreeSet::new()};
    parser.advance();
    while parser.token=="record" {parser.record();}
    let mut order=vec![];
    loop {
        let name=parser.function();
        let done=name=="main";
        order.push(name);
        if done {break;}
    }
    parser.take("");
    Program { order, functions: parser.functions, records: parser.records }
}

fn skip_space(mut rest:&str) -> &str {
    loop {
        rest=rest.trim_start();
        if !rest.starts_with("//") {return rest;}
        rest=&rest[rest.find('\n').unwrap_or(rest.len())..];
    }
}

fn identifier(s: &str) -> bool {
    s.starts_with(|c: char| c.is_ascii_alphabetic() || c == '_')
}

pub(super) struct Function {
    pub(super) tokens:Vec<String>,
    pub(super) proof:Proof,
    types:Vec<String>,
    pub(super) calls:BTreeSet<String>,
    pub(super) rust:String,
    pub(super) metadata:String,
    pub(super) start:usize,
    pub(super) end:usize,
}

fn reserved(name:&str) -> bool {
    matches!(name,"fold"|"len"|"if"|"else"|"record"|"fn"|"main"|"Int"|"let"|"return"|"min"|"requires"|"ensures"|"result"|"concurrent"|"input")
}

struct Parser<'a> {
    tokens:Vec<String>,
    functions:BTreeMap<String,Function>,
    records:BTreeMap<String,Vec<String>>,
    objects:BTreeMap<String,String>,
    lists:BTreeMap<String,usize>,
    calls:BTreeSet<String>,
    src: &'a str,
    proof: Proof,
    offset: usize,
    token: &'a str,
    names: HashSet<&'a str>,
}

impl<'a> Parser<'a> {
    fn advance(&mut self) -> &'a str {
        let prev = self.token;
        self.tokens.push(prev.to_owned());
        let rest=skip_space(&self.src[self.offset + prev.len()..]);
        self.offset = self.src.len() - rest.len();
        let n = if let Some(tail) = rest.strip_prefix('"') {
            match tail.find(['"', '\n']) {
                Some(i) if tail.as_bytes()[i] == b'"' => i+2,
                _ => fail(self.src,self.offset,"E015","Unclosed context string"),
            }
        } else if identifier(rest) {
            rest.bytes().take_while(|b| b.is_ascii_alphanumeric() || *b == b'_').count()
        } else if rest.starts_with(|c: char| c.is_ascii_digit()) {
            rest.bytes().take_while(u8::is_ascii_digit).count()
        } else if ["->","<=",">=","==","!="].iter().any(|s| rest.starts_with(s)) {
            2
        } else {
            rest.chars().next().map_or(0, char::len_utf8)
        };
        self.token = &rest[..n];
        prev
    }

    fn take(&mut self, expected: &str) {
        if self.token != expected { fail(self.src, self.offset, "E001", "Unexpected token"); }
        self.advance();
    }

    fn record(&mut self) {
        self.take("record");
        let name=self.token;
        if !identifier(name) || reserved(name) || self.records.contains_key(name) {
            fail(self.src,self.offset,"E027","Invalid or duplicate record");
        }
        self.advance();
        self.take("{");
        let mut fields=Vec::new();
        loop {
            let field=self.token;
            if !identifier(field) || reserved(field) || fields.iter().any(|x|x==field) {
                fail(self.src,self.offset,"E027","Invalid or duplicate field");
            }
            fields.push(field.to_string());
            self.advance();
            self.take(":");
            self.take("Int");
            if self.token!="," {break;}
            self.advance();
        }
        self.take("}");
        self.records.insert(name.into(),fields);
    }

    // Include the referenced layout in the function's incremental proof key.
    fn layout(&mut self,kind:&str) -> Vec<String> {
        let fields=self.records[kind].clone();
        self.tokens.push(format!("#{}:{}",kind,fields.join(",")));
        fields
    }

    fn field(&self,name:&str,field:&str) -> Expr {
        let key=format!("{name}.{field}");
        let Some(&id)=self.proof.names.get(&key) else {
            fail(self.src,self.offset,"E028","Unknown field");
        };
        Expr{code:variable(&key),id}
    }

    fn expr(&mut self, min: u8, depth: usize) -> Expr {
        if depth > 256 { fail(self.src,self.offset,"E009","Expression too deep"); }
        let pos = self.offset;
        let word = self.advance();
        let mut left = match word {
            "(" => {
                let value = self.expr(1,depth+1);
                self.take(")");
                value
            }
            "fold"|"len"=>{
                self.take("(");
                let name=self.token;
                let Some(&count)=self.lists.get(name) else {fail(self.src,self.offset,"E030","Expected list");};
                self.advance();
                if word=="len" {
                    self.take(")");
                    Expr{code:format!("{count}i64"),id:self.proof.number(pos,count as i64)}
                } else {
                    self.take(",");
                    let mut acc=self.expr(1,depth+1);
                    self.take(",");
                    let reducer=self.token;
                    let Some(helper)=self.functions.get(reducer) else {
                        fail(self.src,self.offset,"E021","Unknown reducer");
                    };
                    if helper.types!=["Int","Int"] {fail(self.src,self.offset,"E022","Reducer needs two Int parameters");}
                    self.advance();
                    self.take(")");
                    self.calls.insert(reducer.into());
                    for i in 0..count {
                        let item=self.field(name,&i.to_string());
                        let code=format!("apl_{reducer}({}, {})",acc.code,item.code);
                        let id=self.proof.apply(self.src,pos,&self.functions[reducer].proof,&[acc,item]);
                        acc=Expr{code,id};
                    }
                    acc
                }
            }
            s if self.lists.contains_key(s)=>{
                self.take("[");
                let index=self.token.parse::<usize>().ok().filter(|i|*i<self.lists[s])
                    .unwrap_or_else(||fail(self.src,self.offset,"E030","Expected in-range literal index"));
                self.advance();
                self.take("]");
                self.field(s,&index.to_string())
            }
            "if" => {
                let a=self.expr(1,depth+1);
                if !matches!(self.token,"=="|"!="|"<"|">"|"<="|">=") {
                    fail(self.src,self.offset,"E010","Expected a comparison");
                }
                let op=self.advance();
                let b=self.expr(1,depth+1);
                self.take("{");
                self.proof.branch(pos,op,a.id,b.id);
                let yes=self.expr(1,depth+1);
                self.take("}");
                self.take("else");
                self.take("{");
                self.proof.otherwise(pos);
                let no=self.expr(1,depth+1);
                self.take("}");
                Expr{code:format!("if {} {op} {} {{ {} }} else {{ {} }}",a.code,b.code,yes.code,no.code),
                     id:self.proof.choose(pos,yes.id,no.id)}
            }
            "min" => {
                self.take("(");
                let x = self.expr(1,depth+1);
                self.take(",");
                let y = self.expr(1,depth+1);
                self.take(")");
                Expr{code:format!("std::cmp::min({}, {})",x.code,y.code),id:self.proof.math(pos,"min",x.id,y.id)}
            }
            s if identifier(s) && self.token=="("=>{
                if !self.functions.contains_key(s) {
                    fail(self.src,pos,"E021","Helper must be declared earlier. Recursion is unsupported");
                }
                self.take("(");
                let mut args=Vec::new();
                let mut index=0;
                if self.token!=")" {
                    loop {
                        let Some(kind)=self.functions[s].types.get(index).cloned() else {
                            fail(self.src,pos,"E022","Wrong argument count");
                        };
                        if kind=="Int" {
                            args.push(self.expr(1,depth+1));
                        } else {
                            if self.objects.get(self.token)!=Some(&kind) {
                                fail(self.src,self.offset,"E028","Expected matching record argument");
                            }
                            let object=self.advance();
                            for field in &self.records[&kind] {
                                args.push(self.field(object,field));
                            }
                        }
                        index+=1;
                        if self.token!="," {break;}
                        self.advance();
                    }
                }
                self.take(")");
                let helper=&self.functions[s];
                if helper.types.len()!=index {fail(self.src,pos,"E022","Wrong argument count");}
                self.calls.insert(s.into());
                let id=self.proof.apply(self.src,pos,&helper.proof,&args);
                let values=args.iter().map(|v|v.code.as_str()).collect::<Vec<_>>().join(", ");
                Expr{code:format!("apl_{s}({values})"),id}
            }
            s if self.objects.contains_key(s)=>{
                if self.token!="." {fail(self.src,pos,"E028","Expected field selection");}
                self.advance();
                let value=self.field(s,self.token);
                self.advance();
                value
            }
            s if self.names.contains(s) => Expr{code:format!("v_{s}"),id:self.proof.names[s]},
            s if identifier(s) => fail(self.src,pos,"E005","Unknown binding"),
            s if s.starts_with(|c: char| c.is_ascii_digit()) => {
                match s.parse::<i64>() {
                    Ok(n) if s.len() <= 19 => Expr{code:format!("{n}i64"),id:self.proof.number(pos,n)},
                    _ => fail(self.src,pos,"E004","Integer literal out of range"),
                }
            }
            _ => fail(self.src,pos,"E006","Expected integer expression"),
        };
        loop {
            let (prec,method) = match self.token {
                "+" => (1,"add"), "-" => (1,"sub"), "*" => (2,"mul"), "/" => (2,"div"),
                _ => break,
            };
            if prec < min { break; }
            let op_pos=self.offset;
            let symbol=self.advance();
            let rhs = self.expr(prec+1,depth+1);
            left = Expr{code:format!("({}).checked_{method}({}).expect(\"arithmetic error\")",left.code,rhs.code),
                        id:self.proof.math(op_pos,symbol,left.id,rhs.id)};
        }
        left
    }

    fn checks(&mut self, keyword: &str, code: &str) -> String {
        let mut clauses = Vec::new();
        while self.token == keyword {
            self.advance();
            let left = self.expr(1,0);
            if !matches!(self.token, "<"|">"|"<="|">="|"=="|"!=") {
                fail(self.src,self.offset,"E010","Expected a comparison");
            }
            let pos=self.offset;
            let op = self.advance();
            let right = self.expr(1,0);
            self.proof.guard(pos,op,left.id,right.id,keyword=="ensures");
            clauses.push((left.code,op,right.code));
        }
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

    fn function(&mut self) -> String {
        self.names.clear();
        self.objects.clear();
        self.lists.clear();
        let keys = ["functionality","architecture","intent","business"];
        let mut meta = std::collections::BTreeMap::new();
        if self.token == "context" {
            self.advance();
            self.take("{");
            while self.token != "}" {
                let field = self.token;
                if !keys.contains(&field) || meta.contains_key(field) {
                    fail(self.src,self.offset,"E015","Unknown or duplicate context field");
                }
                self.advance();
                let val=self.token;
                if !val.starts_with('"') || val[1..val.len()-1].trim().is_empty() {
                    fail(self.src,self.offset,"E015","Expected nonempty quoted context");
                }
                meta.insert(field,&val[1..val.len()-1]);
                self.advance();
            }
            if meta.len()!=4 { fail(self.src,self.offset,"E015","Context needs all four fields"); }
            self.advance();
        }
        let first = self.offset;
        self.tokens.clear(); // Ignore metadata, comments and whitespace.
        let fields=meta.iter().map(|(k,v)|format!("\"{k}\":{}",quote(v))).collect::<Vec<_>>().join(",");

        self.take("fn");
        let symbol=self.token;
        if !identifier(symbol) || (symbol!="main" && reserved(symbol)) || self.records.contains_key(symbol) || self.functions.contains_key(symbol) {
            fail(self.src,self.offset,"E023","Invalid or duplicate function");
        }
        self.advance();
        self.take("(");
        let mut params=Vec::new();
        let mut types=Vec::new();
        if symbol!="main" && self.token!=")" {
            loop {
                let name=self.token;
                if !identifier(name) || reserved(name) || !self.names.insert(name) {
                    fail(self.src,self.offset,"E002","Invalid or duplicate parameter");
                }
                let pos=self.offset;
                self.advance();
                self.take(":");
                let kind=self.token;
                types.push(kind.to_owned());
                let keys=if kind=="Int" {vec![name.to_string()]} else {
                    if !self.records.contains_key(kind) {fail(self.src,self.offset,"E027","Unknown parameter type");}
                    self.objects.insert(name.into(),kind.into());
                    self.layout(kind).iter().map(|field|format!("{name}.{field}")).collect()
                };
                self.advance();
                for key in keys {
                    let id=self.proof.input(pos,&key,0);
                    params.push(format!("{}: i64",variable(&key)));
                    self.proof.names.insert(key,id);
                }
                if self.token!="," {break;}
                self.advance();
            }
        }
        for token in [")","->","Int","{"] {self.take(token);}
        let mut out = if symbol=="main" {String::from("fn main() {\n")}
                      else {format!("fn apl_{symbol}({}) -> i64 {{\n",params.join(", "))};
        let header=out.len();
        let mut input_index=0;
        while matches!(self.token,"let"|"input"|"concurrent") {
            let concurrent = self.token=="concurrent";
            if concurrent { self.advance(); self.take("{"); }
            let mut pending = Vec::new();
            let mut constructed=false;
            while self.token=="let" || (!concurrent && self.token=="input") {
                if self.token=="input" && symbol!="main" {
                    fail(self.src,self.offset,"E019","Use typed parameters in helpers");
                }
                let input=self.advance()=="input";
                let name = self.token;
                if !identifier(name) || reserved(name) {
                    fail(self.src,self.offset,"E002","Invalid binding");
                }
                if self.names.contains(name) || pending.iter().any(|(n,_)| *n==name) {
                    fail(self.src,self.offset,"E003","Duplicate binding");
                }
                self.advance();
                self.take("=");
                let pos=self.offset;
                if !input && !concurrent && self.token=="[" {
                    self.advance();
                    let mut size=0;
                    loop {
                        if size==64 || self.token=="]" {fail(self.src,self.offset,"E030","Expected 1 to 64 elements");}
                        let item=self.expr(1,0);
                        let key=format!("{name}.{size}");
                        out.push_str(&format!("    let {} = {};\n",variable(&key),item.code));
                        self.proof.names.insert(key,item.id);
                        size+=1;
                        if self.token!="," {break;}
                        self.advance();
                    }
                    self.take("]");
                    self.names.insert(name);
                    self.lists.insert(name.into(),size);
                    constructed=true;
                    break;
                }
                if !input && !concurrent && self.records.contains_key(self.token) &&
                    skip_space(&self.src[self.offset+self.token.len()..]).starts_with('{') {
                    let kind=self.advance();
                    self.take("{");
                    let mut fields=Vec::new();
                    for field in self.layout(kind) {
                        if !fields.is_empty() {self.take(",");}
                        if self.token!=field {fail(self.src,self.offset,"E028","Expected named fields in declaration order");}
                        self.advance();
                        self.take(":");
                        fields.push((format!("{name}.{field}"),self.expr(1,0)));
                    }
                    self.take("}");
                    for (key,value) in fields {
                        out.push_str(&format!("    let {} = {};\n",variable(&key),value.code));
                        self.proof.names.insert(key,value.id);
                    }
                    self.objects.insert(name.into(),kind.into());
                    self.names.insert(name);
                    constructed=true;
                    break;
                }
                let literal_default=self.token.as_bytes().first().is_some_and(u8::is_ascii_digit);
                let expr=self.expr(1,0);
                let id=if input {
                    if !literal_default {fail(self.src,pos,"E019","Input requires a literal default");}
                    let n=expr.code.strip_suffix("i64").and_then(|x|x.parse::<i64>().ok())
                        .unwrap_or_else(||fail(self.src,pos,"E019","Input requires a literal default"));
                    self.proof.input(pos,name,n)
                } else {expr.id};
                self.proof.names.insert(name.into(),id);
                let code=if input {
                    let value=format!("apl_args.get({input_index}).copied().unwrap_or({})",expr.code);
                    input_index+=1;
                    value
                } else {expr.code};
                pending.push((name,code));
                if !concurrent { break; }
            }
            if constructed {continue;}
            if concurrent {
                if !(2..=8).contains(&pending.len()) {
                    fail(self.src,self.offset,"E016","Expected 2 to 8 independent bindings");
                }
                self.take("}");
                let names=pending.iter().map(|(n,_)|format!("v_{n}")).collect::<Vec<_>>().join(", ");
                out.push_str(&format!("    let ({names}) = std::thread::scope(|scope| {{\n"));
                for (n,val) in &pending {
                    out.push_str(&format!("        let h_{n} = scope.spawn(move || {val});\n"));
                }
                for (n,_) in &pending {
                    out.push_str(&format!("        let r_{n} = h_{n}.join();\n"));
                }
                let values=pending.iter().map(|(n,_)|format!("r_{n}.expect(\"concurrent task failed\")")).collect::<Vec<_>>().join(", ");
                out.push_str(&format!("        ({values})\n    }});\n"));
            } else {
                let (name,value) = &pending[0];
                out.push_str(&format!("    let v_{name} = {value};\n"));
            }
            self.names.extend(pending.into_iter().map(|(n,_)|n));
        }
        if input_index>0 {
            out.insert_str(header,&include_str!("inputs.rs.txt").replace("COUNT",&input_index.to_string()));
        }
        out.push_str(&self.checks("requires","E011"));
        self.proof.begin_post();
        self.names.insert("result");
        let post = self.checks("ensures","E012");
        self.names.remove("result");
        self.proof.end_post();
        self.take("return");
        let expr = self.expr(1,0);
        self.proof.result=expr.id;
        let value=expr.code;
        let end=self.offset+1;
        self.take("}");
        out.push_str(&format!("    let v_result = {value};\n{post}"));
        if symbol=="main" {out.push_str("    println!(\"{}\", v_result);\n}\n");}
        else {out.push_str("    v_result\n}\n");}
        self.functions.insert(symbol.into(),Function{
            tokens:std::mem::take(&mut self.tokens),
            proof:std::mem::take(&mut self.proof), types,
            calls:std::mem::take(&mut self.calls),rust:out,metadata:fields,start:first,end,
        });
        symbol.into()
    }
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
