//! Project-aware symbol lookup. Match tools/project.py's flattened snapshot,
//! including the trailing newline for each file and blanked import headers.
use super::{analysis, cache, frontend, quote};
use std::{
    collections::{BTreeMap, BTreeSet},
    fs, io,
    path::{Path, PathBuf},
};

#[derive(PartialEq)]
struct Unit {
    path: PathBuf,
    module: Option<String>,
    direct: BTreeSet<String>,
    start: usize,
}

#[derive(Default, PartialEq)]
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

struct Snapshot {
    project: Project,
    cuts: Vec<usize>,
    program: super::ir::Program,
    map: BTreeMap<String, analysis::Summary>,
    index: std::cell::OnceCell<BTreeMap<String, BTreeSet<String>>>,
    revision: std::cell::OnceCell<String>,
}

#[derive(Default)]
pub struct Session {
    current: Option<Snapshot>,
    prior: Option<View>,
}

impl Session {
    pub fn lookup(&mut self, args: &[String]) -> io::Result<()> {
        let mut project = Project::default();
        project.visit(Path::new(&args[2]), None)?;
        // Compare all flattened bytes and module boundaries, even on a
        // same-size edit. Publish only a successfully analyzed replacement.
        if !self.current.as_ref().is_some_and(|s| s.project == project) {
            self.current = Some(Snapshot::new(project)?);
        }
        let snapshot = self.current.as_ref().unwrap();
        if args[1] == "card" {
            println!("{}", snapshot.render(args)?);
            return Ok(());
        }
        let query = &args[3];
        let budget = args.get(4).map_or(Ok(16384), |n| {
            n.parse::<usize>()
                .map_err(|_| io::Error::other("Invalid budget"))
        })?;
        if args[1] == "bundle" {
            println!("{}", snapshot.bundle(query, budget)?);
            return Ok(());
        }
        let previous = self
            .prior
            .as_ref()
            .filter(|p| args[1] == "delta" && p.query == *query);
        let next = snapshot.focus(query, budget)?;
        let response = next.response(previous);
        if response.len() >= budget {
            return Err(io::Error::other("Focus exceeds byte budget"));
        }
        println!("{response}");
        self.prior = Some(next);
        Ok(())
    }
}

struct View {
    query: String,
    revision: String,
    kind: &'static str,
    cards: BTreeMap<String, String>,
}

impl View {
    fn response(&self, previous: Option<&View>) -> String {
        let old = previous.filter(|v| v.kind == self.kind);
        let changed = self
            .cards
            .iter()
            .filter(|(name, card)| old.and_then(|v| v.cards.get(*name)) != Some(*card))
            .map(|(name, card)| format!("{}:{card}", quote(name)))
            .collect::<Vec<_>>()
            .join(",");
        let removed = old
            .map(|v| {
                v.cards
                    .keys()
                    .filter(|k| !self.cards.contains_key(*k))
                    .map(|k| quote(k))
                    .collect::<Vec<_>>()
                    .join(",")
            })
            .unwrap_or_default();
        if changed.is_empty()
            && removed.is_empty()
            && old.is_some_and(|v| v.revision == self.revision)
        {
            return r#"{"unchanged":true}"#.into();
        }
        let mode = if old.is_some() {
            format!(r#""removed":[{removed}]"#)
        } else {
            r#""reset":true"#.into()
        };
        format!(
            r#"{{"{}":"{}",{mode},"cards":{{{changed}}}}}"#,
            self.kind, self.revision
        )
    }
}

impl Snapshot {
    // Exact selection in caller order. Keep one revision for all cards and
    // commit the response only when every symbol and the final newline fit.
    fn bundle(&self, query: &str, budget: usize) -> io::Result<String> {
        let key = if self.project.units.len() == 1 { "revision" } else { "project_revision" };
        let mut out = format!(r#"{{"{key}":"{}","functions":["#, self.revision()?);
        let mut seen = BTreeSet::new();
        for name in query.split(',') {
            if name.is_empty() || !seen.insert(name) {
                return Err(io::Error::other("Expected distinct nonempty function names"));
            }
            if seen.len() > 1 {
                out.push(',');
            }
            let remaining = budget.saturating_sub(out.len() + 2);
            out.push_str(&self.format_card(&name.to_owned(), 4, remaining, true, true)?);
        }
        out.push_str("]}");
        Ok(out)
    }

    // Resolve exact symbols before metadata terms. Match every word of a
    // task, then use resolved call edges, never strings, to expand one hop.
    fn focus(&self, query: &str, budget: usize) -> io::Result<View> {
        let index = self.index.get_or_init(|| {
            let mut index = BTreeMap::<String, BTreeSet<String>>::new();
            for (name, f) in &self.program.functions {
                for word in f
                    .metadata
                    .split(|c: char| !c.is_alphanumeric() && !"-_#.".contains(c))
                    .chain(name.split('_'))
                    .filter(|v| !v.is_empty())
                {
                    index
                        .entry(word.to_lowercase())
                        .or_default()
                        .insert(name.clone());
                }
            }
            index
        });
        let mut matches = None::<BTreeSet<String>>;
        for word in query.split_whitespace() {
            let hits = if self.program.functions.contains_key(word) {
                BTreeSet::from([word.to_owned()])
            } else {
                index.get(&word.to_lowercase()).cloned().unwrap_or_default()
            };
            matches = Some(match matches {
                None => hits,
                Some(prev) => prev.intersection(&hits).cloned().collect(),
            });
        }
        let roots = matches.unwrap_or_default();
        let mut names = roots.clone();
        for root in roots {
            names.extend(self.program.functions[&root].calls.iter().cloned());
            names.extend(self.map[&root].callers.iter().cloned());
        }
        let mut cards = BTreeMap::new();
        let mut size = 0;
        for name in names {
            let card = self.format_card(&name, 4, usize::MAX, true, true)?;
            size += card.len();
            if size > budget.max(16384) {
                return Err(io::Error::other("Narrow the query or raise the budget"));
            }
            cards.insert(name, card);
        }
        Ok(View {
            query: query.into(),
            revision: self.revision()?.into(),
            kind: if self.project.units.len() == 1 {
                "revision"
            } else {
                "project_revision"
            },
            cards,
        })
    }

    fn new(project: Project) -> io::Result<Self> {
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
        Ok(Self {
            project,
            cuts,
            program,
            map,
            index: Default::default(),
            revision: Default::default(),
        })
    }

    fn revision(&self) -> io::Result<&str> {
        if let Some(hash) = self.revision.get() {
            return Ok(hash);
        }
        let src = &self.project.src;
        let end = src.len() - usize::from(self.project.units.len() == 1);
        let hash = cache::digest(&src.as_bytes()[..end])?;
        Ok(self.revision.get_or_init(|| hash))
    }
    fn render(&self, args: &[String]) -> io::Result<String> {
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
        self.format_card(&args[3], level, budget, implementation, false)
    }

    fn format_card(
        &self,
        symbol: &String,
        level: usize,
        budget: usize,
        implementation: bool,
        shared: bool,
    ) -> io::Result<String> {
        let Self {
            project,
            cuts,
            program,
            map,
            ..
        } = self;
        let src = &project.src;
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
            if !shared {
                let key = if project.units.len() == 1 {
                    "revision"
                } else {
                    "project_revision"
                };
                fields.push(format!(r#""{key}":"{}""#, self.revision()?));
            }
            if project.units.len() != 1 {
                fields.push(format!(
                    r#""file":{},"line":{line},"module":{}"#,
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
            let (dependencies, affected) = analysis::impact(program, map, symbol);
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
            return Ok(out);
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
            let (dependencies, affected) = analysis::impact(program, map, symbol);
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
                return Ok(out);
            }
        }
        Err(io::Error::other(
            "Budget cannot fit symbol and omission list",
        ))
    }
}
