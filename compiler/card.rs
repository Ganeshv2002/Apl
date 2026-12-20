//! Project-aware symbol lookup. Match tools/project.py's flattened snapshot,
//! including the trailing newline for each file and blanked import headers.
use super::{analysis, cache, frontend, quote};
use std::{
    collections::{BTreeMap, BTreeSet},
    fs, io,
    path::{Path, PathBuf},
};

struct Unit {
    path: PathBuf,
    module: Option<String>,
    direct: BTreeSet<String>,
    start: usize,
}

#[derive(Default)]
struct Project {
    src: String,
    seen: BTreeSet<PathBuf>,
    active: BTreeSet<PathBuf>,
    units: Vec<Unit>,
}

impl Project {
    fn visit(&mut self, path: &Path, module: Option<&str>) -> io::Result<()> {
        if self.seen.contains(path) {
            return Ok(());
        }
        if !self.active.insert(path.to_owned()) {
            return Err(io::Error::other("Import cycle"));
        }
        if path.is_symlink() {
            return Err(io::Error::other("Expected local module files"));
        }
        let text = fs::read_to_string(path)?;
        let mut direct = BTreeSet::new();
        let mut chunk = String::new();
        let mut header = true;
        for line in text.split_inclusive('\n') {
            if header {
                let code = line.split("//").next().unwrap().trim_ascii();
                if !code.is_empty() {
                    let mut parts = code.split_ascii_whitespace();
                    if let (Some("import"), Some(name), None) =
                        (parts.next(), parts.next(), parts.next())
                    {
                        if name.as_bytes()[0].is_ascii_alphabetic()
                            && name.bytes().all(|c| c.is_ascii_alphanumeric())
                        {
                            if !direct.insert(name.to_owned()) {
                                return Err(io::Error::other("Duplicate import"));
                            }
                            self.visit(&path.with_file_name(format!("{name}.aplm")), Some(name))?;
                            chunk.push('\n');
                            continue;
                        }
                    }
                    header = false;
                }
            }
            chunk.push_str(line);
        }
        let start = self.src.len();
        self.src.push_str(&chunk);
        self.src.push('\n');
        self.units.push(Unit {
            path: path.to_owned(),
            module: module.map(str::to_owned),
            direct,
            start,
        });
        self.active.remove(path);
        self.seen.insert(path.to_owned());
        Ok(())
    }
}

const GROUPS: [&[&str]; 4] = [
    &["signature", "context"],
    &["contracts", "effects"],
    &["calls", "callers", "dependencies", "recheck"],
    &["revision", "code"],
];

pub fn lookup(args: &[String]) -> io::Result<()> {
    let arg = |i: usize, default: usize| {
        args.get(i).map_or(Ok(default), |s| {
            s.parse()
                .map_err(|_| io::Error::other("Expected unsigned integer"))
        })
    };
    let implementation = args.get(4).is_some_and(|s| s == "impl");
    let level = if implementation { 4 } else { arg(4, 2)? };
    let budget = arg(5, 2048)?;
    if level > 4 {
        return Err(io::Error::other("Expected level 0-4"));
    }
    let symbol = &args[3];
    let mut project = Project::default();
    project.visit(Path::new(&args[2]), None)?;
    let src = &project.src;
    let cuts: Vec<_> = project.units.iter().skip(1).map(|u| u.start).collect();
    let program = frontend::parse_project(src, &cuts);
    let map = analysis::analyze(src, &program);
    // Validate every symbol, even for a level-zero query. Definitions are
    // topological, so a callee's owner is known before its caller.
    let mut owners = BTreeMap::new();
    for name in &program.order {
        let f = &program.functions[name];
        let unit = &project.units[cuts.partition_point(|&at| at <= f.start)];
        if let Some(owner) = &unit.module {
            if !name.starts_with(&format!("{owner}_")) {
                return Err(io::Error::other(format!(
                    "Expected {owner}_ prefix on {name}"
                )));
            }
        }
        for callee in &f.calls {
            if let Some(owner) = owners[callee] {
                if Some(owner) != unit.module.as_deref() && !unit.direct.contains(owner) {
                    return Err(io::Error::other(format!(
                        "Missing direct import of {owner}"
                    )));
                }
            }
        }
        owners.insert(name, unit.module.as_deref());
    }
    let Some(f) = program.functions.get(symbol) else {
        super::fail(src, 0, "E031", "Unknown function");
    };
    let unit = &project.units[cuts.partition_point(|&at| at <= f.start)];
    let path = &unit.path;
    let module = &unit.module;
    let line = src[unit.start..f.start].matches('\n').count() + 1;
    let info = &map[symbol];
    if implementation {
        // Preserve the exact function. Its signature and contracts are in
        // the source already. Empty sets and trivial closures have defaults.
        let mut fields = vec![format!(r#""code":{}"#, quote(&src[f.start..f.end]))];
        if project.units.len() == 1 {
            // Flattening added one newline, which is not on disk.
            let revision = cache::digest(&src.as_bytes()[..src.len() - 1])?;
            fields.push(format!(r#""revision":"{revision}""#));
        } else {
            let revision = cache::digest(src.as_bytes())?;
            fields.push(format!(
                r#""project_revision":"{revision}","file":{},"line":{line},"module":{}"#,
                quote(&path.to_string_lossy()),
                module
                    .as_deref()
                    .map(quote)
                    .unwrap_or_else(|| "null".into())
            ));
        }
        if !f.metadata.is_empty() {
            fields.push(format!(r#""context":{{{}}}"#, f.metadata));
        }
        for (key, set) in [
            ("effects", &info.effects),
            ("calls", &f.calls),
            ("callers", &info.callers),
        ] {
            if !set.is_empty() {
                fields.push(format!(r#""{key}":{}"#, analysis::strings(set)));
            }
        }
        let (dependencies, affected) = analysis::impact(&program, &map, symbol);
        if dependencies != f.calls {
            fields.push(format!(
                r#""dependencies":{}"#,
                analysis::strings(&dependencies)
            ));
        }
        if affected.len() != info.callers.len() + 1 {
            fields.push(format!(r#""recheck":{}"#, analysis::strings(&affected)));
        }
        let out = format!("{{{}}}", fields.join(","));
        if out.len() >= budget {
            return Err(io::Error::other("Implementation exceeds byte budget"));
        }
        println!("{out}");
        return Ok(());
    }
    let mut values = Vec::new();
    if level >= 1 {
        values.extend([quote(&f.signature), format!("{{{}}}", f.metadata)]);
    }
    if level >= 2 {
        values.extend([
            analysis::contracts(src, f),
            analysis::strings(&info.effects),
        ]);
    }
    if level >= 3 {
        let (dependencies, affected) = analysis::impact(&program, &map, symbol);
        values.extend([
            analysis::strings(&f.calls),
            analysis::strings(&info.callers),
            analysis::strings(&dependencies),
            analysis::strings(&affected),
        ]);
    }
    if level >= 4 {
        values.extend([
            quote(&cache::digest(src.as_bytes())?),
            quote(&src[f.start..f.end]),
        ]);
    }
    for n in (0..=level).rev() {
        let mut out = format!(
            r#"{{"symbol":{},"line":{line},"file":{},"module":{},"level":{n}"#,
            quote(symbol),
            quote(&path.to_string_lossy()),
            module
                .as_deref()
                .map(quote)
                .unwrap_or_else(|| "null".into())
        );
        for (key, value) in GROUPS[..n].iter().copied().flatten().zip(&values) {
            out.push_str(&format!(r#","{key}":{value}"#));
        }
        if n < level {
            let omitted = GROUPS[n..level]
                .iter()
                .copied()
                .flatten()
                .map(|k| quote(k))
                .collect::<Vec<_>>()
                .join(",");
            out.push_str(&format!(r#","omitted":[{omitted}]"#));
        }
        out.push('}');
        if out.len() < budget {
            println!("{out}");
            return Ok(());
        }
    }
    Err(io::Error::other(
        "Budget cannot fit symbol and omission list",
    ))
}
