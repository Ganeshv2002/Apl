// Native build path for APL's integer grammar. apl.py is the reference interpreter.
mod proof;
use proof::{Proof,Expr};
use std::{collections::HashSet, env, fs, io::Write, process::{self, Command, Stdio}};

fn fail(src: &str, offset: usize, code: &str, message: &str) -> ! {
    let prefix = &src[..offset];
    let line = prefix.matches('\n').count() + 1;
    let col = prefix.rsplit('\n').next().unwrap().chars().count() + 1;
    eprintln!(r#"{{"code":"{code}","line":{line},"column":{col},"message":"{message}"}}"#);
    process::exit(1)
}

fn identifier(s: &str) -> bool {
    s.starts_with(|c: char| c.is_ascii_alphabetic() || c == '_')
}

struct Parser<'a> {
    src: &'a str,
    proof: Proof,
    offset: usize,
    token: &'a str,
    names: HashSet<&'a str>,
}

impl<'a> Parser<'a> {
    fn advance(&mut self) -> &'a str {
        let prev = self.token;
        let mut rest = &self.src[self.offset + prev.len()..];
        loop {
            rest = rest.trim_start();
            if !rest.starts_with("//") { break; }
            rest = &rest[rest.find('\n').unwrap_or(rest.len())..];
        }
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
            "min" => {
                self.take("(");
                let x = self.expr(1,depth+1);
                self.take(",");
                let y = self.expr(1,depth+1);
                self.take(")");
                Expr{code:format!("std::cmp::min({}, {})",x.code,y.code),id:self.proof.math(pos,"min",x.id,y.id)}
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

    fn emit(mut self) -> (String,String,usize,Proof) {
        self.advance();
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
        let fields=meta.iter().map(|(k,v)|format!("\"{k}\":{}",quote(v))).collect::<Vec<_>>().join(",");

        for token in ["fn","main","(",")","->","Int","{"] { self.take(token); }
        let mut out = String::from("fn main() {\n");
        while matches!(self.token,"let"|"input"|"concurrent") {
            let concurrent = self.token=="concurrent";
            if concurrent { self.advance(); self.take("{"); }
            let mut pending = Vec::new();
            while self.token=="let" || (!concurrent && self.token=="input") {
                let input=self.advance()=="input";
                let name = self.token;
                if !identifier(name) || matches!(name,"fn"|"main"|"Int"|"let"|"return"|"min"|"requires"|"ensures"|"result"|"concurrent"|"input") {
                    fail(self.src,self.offset,"E002","Invalid binding");
                }
                if self.names.contains(name) || pending.iter().any(|(n,_)| *n==name) {
                    fail(self.src,self.offset,"E003","Duplicate binding");
                }
                self.advance();
                self.take("=");
                let pos=self.offset;
                let expr=self.expr(1,0);
                let id=if input {
                    let n=expr.code.strip_suffix("i64").and_then(|x|x.parse::<i64>().ok())
                        .unwrap_or_else(||fail(self.src,pos,"E019","Input requires a literal default"));
                    self.proof.input(pos,name,n)
                } else {expr.id};
                self.proof.names.insert(name.into(),id);
                pending.push((name,expr.code));
                if !concurrent { break; }
            }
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
        self.take("}");
        self.take("");
        out.push_str(&format!("    let v_result = {value};\n{post}"));
        out.push_str("    println!(\"{}\", v_result);\n}\n");
        (out,fields,first,self.proof)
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

fn main() -> std::io::Result<()> {
    let args: Vec<_> = env::args().collect();
    if !((args.len()==3 && matches!(args[1].as_str(),"emit-rust"|"context"|"check")) ||
        (args.len()==5 && args[1]=="build" && args[3]=="-o")) {
        eprintln!("Usage: aplc check FILE | aplc context FILE | aplc emit-rust FILE | aplc build FILE -o OUTPUT");
        process::exit(2);
    }
    let src = fs::read_to_string(&args[2])?;
    let (rust,fields,first,proof) = Parser{proof:Proof::default(),src:&src,offset:0,token:"",names:HashSet::new()}.emit();
    if args[1]=="context" {
        let line=src[..first].matches('\n').count()+1;
        println!(r#"{{"schema":1,"symbol":"main","context":{{{fields}}},"line":{line},"code":{}}}"#,quote(&src[first..]));
        return Ok(());
    }
    if args[1]=="emit-rust" { print!("{rust}"); return Ok(()); }
    let inputs=proof.check(&src);
    if args[1]=="check" {
        println!(r#"{{"status":"proved","symbolic_inputs":{inputs}}}"#);
        return Ok(());
    }
    if fs::canonicalize(&args[4]).is_ok_and(|p| Some(p)==fs::canonicalize(&args[2]).ok()) {
        fail(&src,0,"E009","Output would overwrite source");
    }
    let mut child = Command::new("rustc").args(["--edition=2021","-O","-","-o",&args[4]])
        .stdin(Stdio::piped()).spawn()?;
    let sent = child.stdin.take().unwrap().write_all(rust.as_bytes());
    let result = child.wait()?;
    if !result.success() { process::exit(result.code().unwrap_or(1)); }
    sent
}
