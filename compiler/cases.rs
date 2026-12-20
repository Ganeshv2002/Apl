//! Independently supplied examples for proof-backed mutation testing.
use super::{fail, proof::Proof, verification::attempt};
use std::{fs, io};

pub(super) struct Case {
    args: Vec<i64>,
    expected: i64,
    line: usize,
}

pub(super) fn read(path: &str) -> io::Result<Vec<Case>> {
    let text = fs::read_to_string(path)?;
    let mut cases = vec![];
    for (i, line) in text.split_inclusive('\n').enumerate() {
        let line = line.split('#').next().unwrap().trim();
        if line.is_empty() {
            continue;
        }
        let invalid = || -> ! {
            super::reject(format!(
                r#"{{"code":"E040","case_line":{},"message":"Expected inputs => output, up to 256 cases"}}"#,
                i + 1
            ))
        };
        if cases.len() >= 256 {
            invalid();
        }
        let Some((left, right)) = line.split_once("=>") else {
            invalid()
        };
        let args = left
            .split_whitespace()
            .map(|s| s.parse::<i64>().unwrap_or_else(|_| invalid()))
            .collect();
        let expected = right.trim().parse().unwrap_or_else(|_| invalid());
        cases.push(Case {
            args,
            expected,
            line: i + 1,
        });
    }
    if cases.is_empty() {
        fail("", 0, "E040", "No examples supplied");
    }
    Ok(cases)
}

pub(super) fn check(src: &str, name: &str, proof: &Proof, cases: &[Case]) -> Option<usize> {
    for c in cases {
        if c.args.len() != proof.input_count() {
            fail(src, 0, "E040", "Wrong example arity");
        }
        match attempt(|| proof.concrete(src, name, Some(&c.args))) {
            Ok(n) if n == c.expected => {}
            Ok(_) => return Some(c.line),
            Err(d) => super::reject(format!(
                r#"{{"code":"E040","case_line":{},"diagnostic":{d}}}"#,
                c.line
            )),
        }
    }
    None
}

pub(super) fn baseline(src: &str, name: &str, proof: &Proof, cases: &[Case]) {
    if let Some(line) = check(src, name, proof, cases) {
        super::reject(format!(
            r#"{{"code":"E040","case_line":{line},"message":"Unexpected original result"}}"#
        ));
    }
}

struct Scratch(std::path::PathBuf);
impl Drop for Scratch {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}

pub(super) fn binary(args: &[String], src: &str, p: &super::ir::Program) -> io::Result<()> {
    let cases = read(&args[3])?;
    let proofs = super::verification::prove(src, p);
    baseline(src, "main", &proofs["main"], &cases);
    let mut builder = fs::DirBuilder::new();
    #[cfg(unix)]
    {
        use std::os::unix::fs::DirBuilderExt;
        builder.mode(0o700);
    }
    // Exclusive creation, never reuse another run's output.
    let path = std::env::temp_dir().join(format!("apl-test-{}", std::process::id()));
    builder.create(&path)?;
    let temp = Scratch(path);
    let exe = temp.0.join("program");
    let mut command = args.to_vec();
    command.push(exe.to_str().ok_or(io::ErrorKind::InvalidInput)?.to_string());
    let rust: String = p
        .order
        .iter()
        .map(|n| super::backend::emit(n, &p.functions[n], false))
        .collect();
    super::compile(&command, src, &rust)?;
    for c in &cases {
        let output = std::process::Command::new(&exe)
            .args(c.args.iter().map(i64::to_string))
            .output()?;
        if !output.status.success()
            || output.stdout != format!("{}\n", c.expected).as_bytes()
            || !output.stderr.is_empty()
        {
            super::reject(format!(
                r#"{{"code":"E041","case_line":{},"message":"Compiled output disagrees with expected result"}}"#,
                c.line
            ));
        }
    }
    println!(
        r#"{{"status":"passed","symbol":"main","cases":{},"binary":true}}"#,
        cases.len()
    );
    Ok(())
}
