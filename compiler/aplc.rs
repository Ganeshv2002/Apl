// Native build path for APL's integer grammar. apl.py is the reference interpreter.
mod proof;
use proof::{Proof,Expr};
use std::{collections::{HashSet,BTreeSet,BTreeMap}, env, fs, io::{BufRead,Write}, process::{self, Command, Stdio}};

// Abort just this request. Unexpected panics are never treated as diagnostics.
struct Diagnostic(String);
fn reject(message:String) -> ! {
    std::panic::resume_unwind(Box::new(Diagnostic(message)))
}

fn fail(src: &str, offset: usize, code: &str, message: &str) -> ! {
    let prefix = &src[..offset];
    let line = prefix.matches('\n').count() + 1;
    let col = prefix.rsplit('\n').next().unwrap().chars().count() + 1;
    reject(format!(r#"{{"code":"{code}","line":{line},"column":{col},"message":"{message}"}}"#))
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

struct Function {
    tokens:Vec<String>,
    proof:Proof,
    types:Vec<String>,
    calls:BTreeSet<String>,
    rust:String,
    metadata:String,
    start:usize,
    end:usize,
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

fn quote(s:&str) -> String {
    let mut out=String::from("\"");
    for c in s.chars() {
        match c {
            '"' | '\\' => {out.push('\\'); out.push(c);}
            c if c<' ' => out.push_str(&format!("\\u{:04x}",c as u32)),
            _ => out.push(c),
        }
    }
    out.push('"');
    out
}

fn literal(s: &str) -> bool {
    s.strip_suffix("i64").is_some_and(|x| x.parse::<i64>().is_ok())
}

// Only the last completely proved revision is trusted. An in-process cache
// fixes compiler, solver, and options for its lifetime. Keys use exact tokens.
type Cache = BTreeMap<String,Vec<String>>;

fn request(args:&[String], cache:&mut Cache, session:bool) -> std::io::Result<()> {
    let src = fs::read_to_string(&args[2])?;
    let mut parser=Parser{tokens:Vec::new(),proof:Proof::default(),src:&src,offset:0,token:"",names:HashSet::new(),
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
    let funcs=parser.functions;
    let main=&funcs["main"];
    let first=main.start;
    let fields=&main.metadata;
    let rust=order.iter().map(|n|funcs[n].rust.as_str()).collect::<String>();
    if args[1]=="context" {
        if order.len()>1 || !parser.records.is_empty() {
            let entries=order.iter().map(|name| {
                let f=&funcs[name];
                let line=src[..f.start].matches('\n').count()+1;
                let calls=f.calls.iter().map(|n|quote(n)).collect::<Vec<_>>().join(",");
                format!(r#"{{"symbol":{},"calls":[{calls}],"context":{{{}}},"line":{line},"code":{}}}"#,
                        quote(name),f.metadata,quote(&src[f.start..f.end]))
            }).collect::<Vec<_>>();
            let layouts=parser.records.iter().map(|(name,fields)| {
                let keys=fields.iter().map(|s|quote(s)).collect::<Vec<_>>().join(",");
                format!("{}:[{keys}]",quote(name))
            }).collect::<Vec<_>>().join(",");
            println!(r#"{{"schema":2,"records":{{{layouts}}},"functions":[{}]}}"#,entries.join(","));
            return Ok(());
        }
        let line=src[..first].matches('\n').count()+1;
        println!(r#"{{"schema":1,"symbol":"main","context":{{{fields}}},"line":{line},"code":{}}}"#,quote(&src[first..]));
        return Ok(());
    }
    if args[1]=="emit-rust" { print!("{rust}"); return Ok(()); }
    let mut changed=BTreeSet::new();
    let mut verified=Vec::new();
    let mut reused=Vec::new();
    // Definition order is topological. A changed dependency invalidates all
    // its callers, including references in contracts and concurrent groups.
    for n in &order {
        let f=&funcs[n];
        if cache.get(n)==Some(&f.tokens) && f.calls.is_disjoint(&changed) {
            reused.push(quote(n));
        } else {
            f.proof.verify(&src,n!="main");
            changed.insert(n.clone());
            verified.push(quote(n));
        }
    }
    let inputs=main.proof.input_count();
    let removed=cache.keys().filter(|n|!funcs.contains_key(*n)).map(|n|quote(n)).collect::<Vec<_>>();
    let report = format!(r#"{{"status":"proved","symbolic_inputs":{inputs},"verified":[{}],"reused":[{}],"removed":[{}]}}"#,
                          verified.join(","),reused.join(","),removed.join(","));
    if args[1]=="build" {
        compile(args,&src,&rust)?;
    }
    if session {
        *cache=funcs.into_iter().map(|(n,f)|(n,f.tokens)).collect();
        println!("{report}");
    } else if args[1]=="check" {
        println!(r#"{{"status":"proved","symbolic_inputs":{inputs}}}"#);
    }
    Ok(())
}

fn compile(args:&[String],src:&str,rust:&str) -> std::io::Result<()> {
    if fs::canonicalize(&args[4]).is_ok_and(|p| Some(p)==fs::canonicalize(&args[2]).ok()) {
        fail(&src,0,"E009","Output would overwrite source");
    }
    let mut child = Command::new("rustc").args(["--edition=2021","-O","-","-o",&args[4]])
        .stdin(Stdio::piped()).spawn()?;
    let sent = child.stdin.take().unwrap().write_all(rust.as_bytes());
    let result = child.wait()?;
    if !result.success() { fail(src,0,"E025","Backend compilation failed"); }
    sent
}

fn dispatch(args:&[String],cache:&mut Cache,session:bool) -> Result<(),String> {
    let result=std::panic::catch_unwind(std::panic::AssertUnwindSafe(||request(args,cache,session)));
    match result {
        Ok(Ok(()))=>Ok(()),
        Ok(Err(e))=>Err(format!(r#"{{"code":"E009","message":{}}}"#,quote(&e.to_string()))),
        Err(payload)=>match payload.downcast::<Diagnostic>() {
            Ok(d)=>Err(d.0),
            Err(other)=>std::panic::resume_unwind(other),
        }
    }
}

fn main() -> std::io::Result<()> {
    let args:Vec<_>=env::args().collect();
    let mut cache=Cache::new();
    if args.len()==3 && args[1]=="session" {
        for line in std::io::stdin().lock().lines() {
            let command=line?;
            let mut job=args.clone();
            match command.as_str() {
                "quit"=>break,
                "check"=>job[1]="check".into(),
                "clean"=>{cache.clear(); job[1]="check".into();}
                x if x.starts_with("build ") && x.len()>6=>{
                    job[1]="build".into();
                    job.extend(["-o".into(),x[6..].into()]);
                }
                _=>{
                    println!(r#"{{"status":"error","code":"E026","message":"Expected check, clean, build PATH or quit"}}"#);
                    std::io::stdout().flush()?;
                    continue;
                }
            }
            if let Err(error)=dispatch(&job,&mut cache,true) {
                println!(r#"{{"status":"error","diagnostic":{error}}}"#);
            }
            std::io::stdout().flush()?;
        }
    } else if (args.len()==3 && matches!(args[1].as_str(),"emit-rust"|"context"|"check")) ||
              (args.len()==5 && args[1]=="build" && args[3]=="-o") {
        if let Err(error)=dispatch(&args,&mut cache,false) {
            eprintln!("{error}");
            process::exit(1);
        }
    } else {
        eprintln!("Usage: aplc check|session|context|emit-rust FILE | aplc build FILE -o OUTPUT");
        process::exit(2);
    }
    Ok(())
}
