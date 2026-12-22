// Native build path for APL's integer grammar. apl.py is the reference interpreter.
mod proof;
mod impact;
mod verification;
mod mutation;
mod cases;
mod replay;
mod frontend;
mod ir;
mod backend;
mod cache;
mod card;
mod analysis;
mod domains;
mod invariants;
use std::{collections::{BTreeSet,BTreeMap}, env, fs, io::{BufRead,Write}, process::{self, Command, Stdio}};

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

fn quote(s:&str) -> String {
    let mut out=String::from("\"");
    for c in s.chars() {
        match c {
            '"' | '\\' => {out.push('\\'); out.push(c);}
            '\n'=>out.push_str("\\n"), '\r'=>out.push_str("\\r"), '\t'=>out.push_str("\\t"),
            '\x08'=>out.push_str("\\b"), '\x0c'=>out.push_str("\\f"),
            c if c<' '  => out.push_str(&format!("\\u{:04x}",c as u32)),
            _ => out.push(c),
        }
    }
    out.push('"');
    out
}

// Only the last completely proved revision is trusted. An in-process cache
// fixes compiler, solver, and options for its lifetime. Keys use exact tokens.
type Cache = BTreeMap<String,Vec<String>>;

fn request(args:&[String], cache:&mut Cache, session:bool, cards:&mut card::Session) -> std::io::Result<()> {
    if matches!(args[1].as_str(),"card"|"bundle"|"focus"|"delta") {return cards.lookup(args);}
    let src = fs::read_to_string(&args[2])?;
    let program=frontend::parse(&src);
    let summaries=analysis::analyze(&src,&program);
    match args[1].as_str() {
        "impact"=>return impact::run(args,&src,program,&summaries),
        "bounds"=>{domains::bounds(&src,&program,&args[3..]);return Ok(());}
        "double-check"|"smt"=>{replay::run(&src,&program,args[1]=="smt");return Ok(());}
        "test-binary"=>return cases::binary(args,&src,&program),
        "audit"|"mutate"|"mutation-summary"|"mutation-gate"|"test"=>{
            let cases=if args.len()==5 {cases::read(&args[4])?} else {vec![]};
            mutation::run(args,&src,&program,&summaries,&cases);
            return Ok(());
        }
        "unique"|"spec"|"goals"|"modular"|"preserve"|"equivalent"=>{
            return verification::command(args,&src,&program,&summaries);
        }
        "rename"=>{print!("{}",frontend::rename(&src,&program,&args[3],&args[4]));return Ok(());}
        "ir"=>{println!("{}",analysis::dump(&program));return Ok(());}
        "spans"=>{
            let mut spans=BTreeMap::new();
            for name in &args[3..] {
                let Some(f)=program.functions.get(name) else {fail(&src,0,"E031","Unknown function");};
                spans.insert(name,format!("{}:[{},{}]",quote(name),f.return_span.start,f.return_span.end));
            }
            println!("{{{}}}",spans.into_values().collect::<Vec<_>>().join(","));
            return Ok(());
        }
        "deps"=>{println!("{}",analysis::deps(&src,&program,&summaries,&args[3]));return Ok(());}
        _=>{}
    }
    let persistent=if args[1]=="cached" {
        let store=cache::Store::open(&args[2])?;
        *cache=store.load(&program);
        Some(store)
    } else {None};
    let ir::Program { order, functions: funcs, records, .. } = &program;
    let main=&funcs["main"];
    let first=main.start;
    let fields=&main.metadata;
    let trace=args[1]=="trace-build";
    let emit=|| {
        let mut code=if trace {include_str!("trace.rs.txt").to_owned()} else {String::new()};
        for n in order { code.push_str(&backend::emit(n,&funcs[n],trace)); }
        code
    };
    if args[1]=="context" {
        if order.len()>1 || !records.is_empty() {
            let entries=order.iter().map(|name| {
                let f=&funcs[name];
                let line=src[..f.start].matches('\n').count()+1;
                let calls=f.calls.iter().map(|n|quote(n)).collect::<Vec<_>>().join(",");
                format!(r#"{{"symbol":{},"calls":[{calls}],"context":{{{}}},"line":{line},"code":{}}}"#,
                        quote(name),f.metadata,quote(&src[f.start..f.end]))
            }).collect::<Vec<_>>();
            let layouts=records.iter().map(|(name,fields)| {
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
    if args[1]=="emit-rust" { print!("{}",emit()); return Ok(()); }
    let mut inferred=Vec::new();
    let mut proofs=BTreeMap::new();
    let mut verified=Vec::new();
    let mut reused=Vec::new();
    // Only an in-process session can skip reconstructing unrelated proofs.
    // Plan forward invalidation first, then walk backwards to include every
    // callee whose body is needed by a fresh proof (including contract calls).
    let mut changed=BTreeSet::new();
    for n in order {
        let f=&funcs[n];
        if cache.get(n)!=Some(&f.tokens) || f.calls.iter().any(|k|changed.contains(k)) {
            changed.insert(n);
            verified.push(quote(n));
        } else {
            reused.push(quote(n));
        }
    }
    let mut needed=changed.clone();
    if session && !cache.is_empty() {
        for n in order.iter().rev() {
            if needed.contains(n) {needed.extend(&funcs[n].calls);}
        }
    }
    for n in order {
        if session && !cache.is_empty() && !needed.contains(n) {continue;}
        let f=&funcs[n];
        let proof=ir::lower(&src,f,&proofs);
        if changed.contains(n) {
            proof.verify(&src,n);
            inferred.extend(invariants::generate(&src,n,f,&funcs));
        }
        proofs.insert(n.clone(),proof);
    }
    let inputs=main.groups.iter().flatten().filter(|b|b.input).count();
    let removed=cache.keys().filter(|n|!funcs.contains_key(*n)).map(|n|quote(n)).collect::<Vec<_>>();
    let report = format!(r#"{{"status":"proved","symbolic_inputs":{inputs},"verified":[{}],"reused":[{}],"removed":[{}]}}"#,
                          verified.join(","),reused.join(","),removed.join(","));
    if matches!(args[1].as_str(),"build"|"trace-build") {
        compile(args,&src,&emit())?;
    }
    if let Some(store)=persistent {
        store.save(&program)?;
        println!("{report}");
    } else if session {
        *cache=program.functions.into_iter().map(|(n,f)|(n,f.tokens)).collect();
        if args.get(3).is_some_and(|s|s=="--brief") {
            println!(r#"{{"status":"proved","verified":{},"reused":{},"symbolic_inputs":{inputs}}}"#,verified.len(),reused.len());
        } else {println!("{report}");}
    } else if matches!(args[1].as_str(),"build"|"trace-build") {
        // One line tells the agent the proof ran, so it need not run check again.
        let scope=if inputs>0 {"all admissible i64 inputs"} else {"concrete values"};
        println!(r#"{{"status":"proved","symbolic_inputs":{inputs},"scope":"{scope}","output":{}}}"#,quote(&args[4]));
    } else if args[1]=="invariants" {
        println!(r#"{{"status":"proved","scope":"checked fixed folds","folds":[{}]}}"#,inferred.join(","));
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

fn dispatch(args:&[String],cache:&mut Cache,session:bool, cards:&mut card::Session) -> Result<(),String> {
    let result=std::panic::catch_unwind(std::panic::AssertUnwindSafe(||request(args,cache,session,cards)));
    match result {
        Ok(Ok(()))=>Ok(()),
        Ok(Err(e))=>Err(format!(r#"{{"code":"E009","message":{}}}"#,quote(&e.to_string()))),
        Err(payload)=>match payload.downcast::<Diagnostic>() {
            Ok(d)=>Err(d.0),
            Err(other)=>std::panic::resume_unwind(other),
        }
    }
}

// Agent documentation ships inside the driver, so `aplc help` needs no checkout.
const QUICKSTART:&str=include_str!("../docs/agent-quickstart.md");
const GUIDE:&str=include_str!("../docs/usage.md");

fn help(topic:Option<&str>) -> Result<String,String> {
    let Some(topic)=topic else {return Ok(QUICKSTART.into());};
    // Sections are the guide's level-2 and level-3 headings.
    let mut sections:Vec<(String,String)>=Vec::new();
    for line in GUIDE.lines() {
        if let Some(title)=line.strip_prefix("## ").or_else(||line.strip_prefix("### ")) {
            sections.push((title.trim().into(),String::new()));
        }
        if let Some((_,body))=sections.last_mut() {body.push_str(line);body.push('\n');}
    }
    let names:Vec<_>=sections.iter().map(|(t,_)|t.to_lowercase()).collect();
    if topic=="topics" {
        return Ok(format!("Topics (any word from a title works):\n{}\n",names.iter().map(|n|format!("  {n}")).collect::<Vec<_>>().join("\n")));
    }
    let wanted=match topic.to_lowercase().as_str() {
        "edit"|"edits"=>"transactional edits".into(), "audit"=>"weak-contract".into(),
        "cache"=>"persistent proof".into(), "errors"|"error"=>"diagnose".into(),
        "syntax"=>"compact grammar".into(), other=>other.trim_end_matches('s').to_string(),
    };
    sections.iter().zip(&names).find(|(_,n)|n.contains(wanted.as_str())).map(|((_,body),_)|body.clone())
        .ok_or_else(||format!("Unknown topic {}. Try: aplc help topics",quote(topic)))
}

fn main() -> std::io::Result<()> {
    let args:Vec<_>=env::args().collect();
    let mut cache=Cache::new();
    let mut cards=card::Session::default();
    if args.len()>=2 && args.len()<=3 && args[1]=="help" {
        match help(args.get(2).map(String::as_str)) {
            Ok(text)=>print!("{text}"),
            Err(error)=>{eprintln!("{error}");process::exit(2);}
        }
        return Ok(());
    }
    if args.len()==3 && args[1]=="session" {
        for line in std::io::stdin().lock().lines() {
            let command=line?;
            let mut job=args.clone();
            match command.as_str() {
                "quit"=>break,
                "verify"=>{job[1]="check".into(); job.push("--brief".into());}
                "check"=>job[1]="check".into(),
                "clean"=>{cards=Default::default();cache.clear(); job[1]="check".into();}
                x if x.starts_with("focus ") || x.starts_with("delta ")=>{
                    let (op,rest)=x.split_once(' ').unwrap();
                    job[1]=op.into();
                    job.extend(rest.splitn(2,'\t').map(String::from));
                }
                x if x.starts_with("bundle ") && (2..=3).contains(&x.split_whitespace().count())=>{
                    job[1]="bundle".into();
                    job.extend(x.split_whitespace().skip(1).map(String::from));
                }
                x if x.starts_with("card ") && (2..=4).contains(&x.split_whitespace().count())=>{
                    job[1]="card".into();
                    job.extend(x.split_whitespace().skip(1).map(String::from));
                }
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
            if let Err(error)=dispatch(&job,&mut cache,true,&mut cards) {
                // The proof diagnostic emitter puts the optional hint last.
                // Retain the code, position, violated clause and witness.
                let error=if command=="verify" {
                    error.rsplit_once(r#","hint":"#).map(|(head,_)|format!("{head}}}")).unwrap_or(error)
                } else {error};
                println!(r#"{{"status":"error","diagnostic":{error}}}"#);
            }
            std::io::stdout().flush()?;
        }
    } else if (args.len()==3 && matches!(args[1].as_str(),"emit-rust"|"context"|"check"|"cached"|"ir"|"invariants")) ||
              (args[1]=="impact" && (args.len()==4 || (args.len()==5 && args[4]=="--brief"))) ||
              (args.len()==5 && args[1]=="test") ||
              (args.len()==4 && args[1]=="test-binary") ||
              ((3..=5).contains(&args.len()) && matches!(args[1].as_str(),"mutate"|"mutation-summary"|"mutation-gate")) ||
              (args.len()==6 && args[1]=="bounds") ||
              (args.len()==4 && args[1]=="audit") ||
              (args.len()==3 && matches!(args[1].as_str(),"goals"|"modular"|"spec"|"smt"|"double-check")) ||
              (args.len()==4 && matches!(args[1].as_str(),"unique"|"spec"|"equivalent"|"preserve")) ||
              ((4..=5).contains(&args.len()) && matches!(args[1].as_str(),"focus"|"bundle")) ||
              ((4..=6).contains(&args.len()) && args[1]=="card") ||
              (args.len()>=4 && args[1]=="spans") ||
              (args.len()==4 && args[1]=="deps") ||
              (args.len()==5 && args[1]=="rename") ||
              (args.len()==5 && matches!(args[1].as_str(),"build"|"trace-build") && args[3]=="-o") {
        if let Err(error)=dispatch(&args,&mut cache,false,&mut cards) {
            eprintln!("{error}");
            process::exit(1);
        }
    } else {
        eprintln!("Usage: aplc unique FILE SYMBOL | aplc impact OLD NEW [--brief] | aplc bounds FILE DOMAIN LOW HIGH | aplc audit FILE SYMBOL | aplc test FILE SYMBOL CASES | aplc test-binary FILE CASES | aplc mutate|mutation-summary|mutation-gate FILE [SYMBOL [CASES]] | aplc spec FILE [SYMBOL] | aplc goals|modular|smt|double-check FILE | aplc preserve|equivalent OLD NEW | aplc help [TOPIC] | aplc check|cached|session|context|ir|invariants|emit-rust FILE | aplc bundle FILE NAME[,NAME...] [BYTES] | aplc focus FILE QUERY [BYTES] | aplc card FILE SYMBOL [LEVEL|impl [BYTES]] | aplc deps FILE SYMBOL | aplc rename FILE OLD NEW | aplc build|trace-build FILE -o OUTPUT");
        process::exit(2);
    }
    Ok(())
}
