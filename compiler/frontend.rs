//! Parse and resolve names once, without emitting backend code.
use super::{fail,quote,ir::*};
use std::collections::{BTreeMap,BTreeSet,HashSet};

pub(super) fn parse(src: &str) -> Program {
    let mut parser=lexer(src);
    parser.advance();
    while parser.token=="domain" {
        parser.advance();
        let name=parser.token;
        if !identifier(name) || reserved(name) || !parser.domains.insert(name.to_owned()) {
            fail(src,parser.offset,"E034","Invalid or duplicate domain");
        }
        parser.advance();
    }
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

fn lexer(src:&str)->Parser<'_> {
    Parser{domains:BTreeSet::new(),tokens:Vec::new(),src,offset:0,previous_end:0,token:"",names:HashSet::new(),
                          records:BTreeMap::new(),objects:BTreeMap::new(),lists:BTreeMap::new(),functions:BTreeMap::new(),calls:BTreeSet::new()}
}

// Scalar, single-scope rename. Skip metadata, strings and comments and
// check the entire preview with the same production front end.
pub fn rename(src:&str,p:&Program,old:&str,new:&str)->String {
    let f=&p.functions["main"];
    let mut names=f.groups.iter().flatten().map(|b|b.name.as_str());
    if p.order.len()!=1 || !p.records.is_empty() || names.clone().any(|n|n.contains('.')) ||
        !names.clone().any(|n|n==old) || names.any(|n|n==new) ||
        !identifier(new) || !new.bytes().all(|b|b.is_ascii_alphanumeric() || b==b'_') || reserved(new) {
        fail(src,0,"E013","Invalid scalar rename or name collision");
    }
    let mut scan=lexer(src);
    scan.offset=f.start;
    let mut result=String::new();
    let mut cursor=0;
    scan.advance();
    while !scan.token.is_empty() {
        if scan.token==old {
            result.push_str(&src[cursor..scan.offset]);
            result.push_str(new);
            cursor=scan.offset+old.len();
        }
        scan.advance();
    }
    result.push_str(&src[cursor..]);
    let preview=parse(&result);
    super::analysis::analyze(&result,&preview);
    result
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

fn reserved(name:&str) -> bool {
    matches!(name,"fold"|"len"|"if"|"else"|"record"|"fn"|"main"|"Int"|"let"|"return"|"min"|"requires"|"ensures"|"result"|"concurrent"|"input")
}

struct Parser<'a> {
    domains:BTreeSet<String>,
    tokens:Vec<String>,
    functions:BTreeMap<String,Function>,
    records:BTreeMap<String,Vec<String>>,
    objects:BTreeMap<String,String>,
    lists:BTreeMap<String,usize>,
    calls:BTreeSet<String>,
    src: &'a str,
    offset: usize,
    previous_end: usize,
    token: &'a str,
    names: HashSet<&'a str>,
}

impl<'a> Parser<'a> {
    fn advance(&mut self) -> &'a str {
        let prev = self.token;
        self.previous_end=self.offset+prev.len();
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
        if !identifier(name) || reserved(name) || self.domains.contains(name) || self.records.contains_key(name) {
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

    fn field(&self,name:&str,field:&str,pos:usize) -> Int {
        if let Some(kind)=self.objects.get(name) {
            if !self.records[kind].iter().any(|k| k==field) {
                fail(self.src,self.offset,"E028","Unknown field");
            }
        }
        Int{pos,kind:Kind::Read(format!("{name}.{field}"))}
    }

    fn expr(&mut self, min: u8, depth: usize) -> Int {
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
                    Int{pos,kind:Kind::Literal(count as i64)}
                } else {
                    self.take(",");
                    let acc=self.expr(1,depth+1);
                    self.take(",");
                    let reducer=self.token;
                    let Some(helper)=self.functions.get(reducer) else {
                        fail(self.src,self.offset,"E021","Unknown reducer");
                    };
                    if helper.types!=["Int","Int"] {fail(self.src,self.offset,"E022","Reducer needs two Int parameters");}
                    self.advance();
                    self.take(")");
                    self.calls.insert(reducer.into());
                    Int{pos,kind:Kind::Fold{list:name.into(),count,initial:Box::new(acc),reducer:reducer.into()}}
                }
            }
            s if self.lists.contains_key(s)=>{
                self.take("[");
                let index=self.token.parse::<usize>().ok().filter(|i|*i<self.lists[s])
                    .unwrap_or_else(||fail(self.src,self.offset,"E030","Expected in-range literal index"));
                self.advance();
                self.take("]");
                self.field(s,&index.to_string(),pos)
            }
            "if" => {
                let a=self.expr(1,depth+1);
                if !matches!(self.token,"=="|"!="|"<"|">"|"<="|">=") {
                    fail(self.src,self.offset,"E010","Expected a comparison");
                }
                let test_op=self.offset;
                let op=self.advance();
                let b=self.expr(1,depth+1);
                let test_end=self.previous_end;
                self.take("{");

                let yes=self.expr(1,depth+1);
                self.take("}");
                self.take("else");
                self.take("{");

                let no=self.expr(1,depth+1);
                self.take("}");
                let test=Predicate{pos:test_op,span:pos..test_end,op:op.into(),left:a,right:b};
                Int{pos,kind:Kind::Select(Box::new(test),Box::new(yes),Box::new(no))}
            }
            "min" => {
                self.take("(");
                let x = self.expr(1,depth+1);
                self.take(",");
                let y = self.expr(1,depth+1);
                self.take(")");
                Int::binary(pos,"min",x,y)
            }
            s if self.token=="(" && (s=="Int" || self.domains.contains(s))=>{
                self.take("(");
                let value=self.expr(1,depth+1);
                self.take(")");
                Int{pos,kind:Kind::Convert(s.into(),Box::new(value))}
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
                        if kind=="Int" || self.domains.contains(kind.as_str()) {
                            args.push(self.expr(1,depth+1));
                        } else {
                            if self.objects.get(self.token)!=Some(&kind) {
                                fail(self.src,self.offset,"E028","Expected matching record argument");
                            }
                            let arg_pos=self.offset;
                            let object=self.advance();
                            for field in &self.records[&kind] {
                                args.push(self.field(object,field,arg_pos));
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
                Int{pos,kind:Kind::Call(s.into(),args)}
            }
            s if self.objects.contains_key(s)=>{
                if self.token!="." {fail(self.src,pos,"E028","Expected field selection");}
                self.advance();
                let value=self.field(s,self.token,pos);
                self.advance();
                value
            }
            s if self.names.contains(s) => Int{pos,kind:Kind::Read(s.into())},
            s if identifier(s) => fail(self.src,pos,"E005","Unknown binding"),
            s if s.starts_with(|c: char| c.is_ascii_digit()) => {
                match s.parse::<i64>() {
                    Ok(n) if s.len() <= 19 => Int{pos,kind:Kind::Literal(n)},
                    _ => fail(self.src,pos,"E004","Integer literal out of range"),
                }
            }
            _ => fail(self.src,pos,"E006","Expected integer expression"),
        };
        let mut chain=depth;
        loop {
            let prec=match self.token {"+"|"-"=>1,"*"|"/"=>2,_=>break};
            if prec < min { break; }
            let op_pos=self.offset;
            let symbol=self.advance();
            let rhs = self.expr(prec+1,depth+1);
            chain+=1;
            if chain>256 {fail(self.src,op_pos,"E009","Expression too deep");}
            left=Int::binary(op_pos,symbol,left,rhs);
        }
        left
    }

    fn checks(&mut self, keyword: &str) -> Vec<Predicate> {
        let mut clauses = Vec::new();
        while self.token == keyword {
            let start=self.offset;
            self.advance();
            let left = self.expr(1,0);
            if !matches!(self.token, "<"|">"|"<="|">="|"=="|"!=") {
                fail(self.src,self.offset,"E010","Expected a comparison");
            }
            let pos=self.offset;
            let op = self.advance();
            let right = self.expr(1,0);
            clauses.push(Predicate{pos,span:start..self.previous_end,op:op.into(),left,right});
        }
        clauses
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
        if !identifier(symbol) || (symbol!="main" && reserved(symbol)) || self.domains.contains(symbol) || self.records.contains_key(symbol) || self.functions.contains_key(symbol) {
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
                let keys=if kind=="Int" || self.domains.contains(kind) {vec![name.to_string()]} else {
                    if !self.records.contains_key(kind) {fail(self.src,self.offset,"E027","Unknown parameter type");}
                    self.objects.insert(name.into(),kind.into());
                    self.layout(kind).iter().map(|field|format!("{name}.{field}")).collect()
                };
                self.advance();
                for key in keys {
                    params.push((key,pos));
                }
                if self.token!="," {break;}
                self.advance();
            }
        }
        self.take(")");
        self.take("->");
        if self.token!="Int" && !self.domains.contains(self.token) {
            fail(self.src,self.offset,"E001","Expected a scalar return type");
        }
        let returns=self.advance().to_owned();
        self.take("{");
        let signature=self.src[first..self.previous_end-1].trim_end().to_string();
        let mut groups=Vec::new();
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
                        groups.push(vec![Binding::local(key,item)]);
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
                        groups.push(vec![Binding::local(key,value)]);
                    }
                    self.objects.insert(name.into(),kind.into());
                    self.names.insert(name);
                    constructed=true;
                    break;
                }
                let literal_default=self.token.as_bytes().first().is_some_and(u8::is_ascii_digit);
                let expr=self.expr(1,0);
                if input && (!literal_default || !matches!(expr.kind,Kind::Literal(_))) {
                    fail(self.src,pos,"E019","Input requires a literal default");
                }
                pending.push((name,Binding{name:name.into(),value:expr,input}));
                if !concurrent { break; }
            }
            if constructed {continue;}
            if concurrent {
                if !(2..=8).contains(&pending.len()) {
                    fail(self.src,self.offset,"E016","Expected 2 to 8 independent bindings");
                }
                self.take("}");
            }
            self.names.extend(pending.iter().map(|(n,_)|*n));
            groups.push(pending.into_iter().map(|(_,b)|b).collect());
        }
        let requires=self.checks("requires");
        self.names.insert("result");
        let ensures=self.checks("ensures");
        self.names.remove("result");
        let return_keyword=self.offset;
        self.take("return");
        let begin=self.offset;
        let expr = self.expr(1,0);
        let return_span=begin..self.previous_end;
        let end=self.offset+1;
        self.take("}");
        self.functions.insert(symbol.into(),Function{
            tokens:std::mem::take(&mut self.tokens),
            signature,params,types,returns,groups,requires,ensures,result:expr,return_keyword,return_span,
            calls:std::mem::take(&mut self.calls),metadata:fields,start:first,end,
        });
        symbol.into()
    }
}
