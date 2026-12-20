//! Project-aware symbol lookup. Match tools/project.py's flattened snapshot,
//! including the trailing newline for each file and blanked import headers.
use super::{analysis, cache, frontend, quote};
use std::{
    collections::{BTreeMap, BTreeSet},
    fs, io,
    path::{Path, PathBuf},
};

#[derive(Default)]
struct Project {
    src: String,
    seen: BTreeSet<PathBuf>,
    active: BTreeSet<PathBuf>,
    locations: BTreeMap<String, (PathBuf, usize, Option<String>)>,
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
                            if !direct.insert(name) {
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
        let end = self.src.len();
        if module.is_some() {
            self.src.push_str("fn main() -> Int { return 0 }");
        }
        let p = frontend::parse(&self.src);
        analysis::analyze(&self.src, &p);
        self.src.truncate(end);
        for name in &p.order {
            let f = &p.functions[name];
            if f.start < start || f.start >= end {
                continue;
            }
            if let Some(owner) = module {
                if !name.starts_with(&format!("{owner}_")) {
                    return Err(io::Error::other(format!(
                        "Expected {owner}_ prefix on {name}"
                    )));
                }
            }
            for callee in &f.calls {
                let owner = self.locations[callee].2.as_deref();
                if owner != module && !owner.is_some_and(|m| direct.contains(m)) {
                    return Err(io::Error::other(format!(
                        "Missing direct import of {}",
                        owner.unwrap_or("entry")
                    )));
                }
            }
            let line = self.src[start..f.start].matches('\n').count() + 1;
            self.locations.insert(
                name.clone(),
                (path.to_owned(), line, module.map(str::to_owned)),
            );
        }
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
    let level = arg(4, 2)?;
    let budget = arg(5, 2048)?;
    if level > 4 {
        return Err(io::Error::other("Expected level 0-4"));
    }
    let symbol = &args[3];
    let mut project = Project::default();
    project.visit(Path::new(&args[2]), None)?;
    let src = &project.src;
    let program = frontend::parse(src);
    let map = analysis::analyze(src, &program);
    let Some((path, line, module)) = project.locations.get(symbol) else {
        super::fail(src, 0, "E031", "Unknown function");
    };
    let f = &program.functions[symbol];
    let info = &map[symbol];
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
