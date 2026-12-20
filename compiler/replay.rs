//! Cross-solver replay for the ordinary exact path, including induction.
use super::{fail, ir::Program, quote, verification};
use std::{
    cell::RefCell,
    io::Write,
    process::{Command, Stdio},
};

#[derive(Default)]
struct Session {
    script: String,
    expected: Vec<String>,
}

thread_local! {
    static LOG: RefCell<Option<Vec<Session>>> = const { RefCell::new(None) };
}

pub(super) fn record(query: &str, answer: &str) {
    LOG.with(|log| {
        let mut slot = log.borrow_mut();
        let Some(sessions) = slot.as_mut() else {
            return;
        };
        // A new Z3 context always starts with this solver-specific setting.
        let text = if let Some(rest) = query.strip_prefix("(set-option :timeout 3000)") {
            sessions.push(Session {
                script: "(set-logic ALL)\n".into(),
                ..Session::default()
            });
            rest
        } else {
            query
        };
        let session = sessions.last_mut().expect("missing SMT preamble");
        session.script.push_str(
            &text
                .replace("(push)", "(push 1)")
                .replace("(pop)", "(pop 1)"),
        );
        session.script.push('\n');
        session.expected.push(answer.to_owned());
    });
}

fn replay(src: &str, session: &Session) {
    let mut child = Command::new("cvc5")
        .args([
            "--lang=smt2",
            "--incremental",
            "--check-proofs",
            "--tlimit=10000",
        ])
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .unwrap_or_else(|_| fail(src, 0, "E038", "Cannot start cvc5"));
    let mut input = child.stdin.take().unwrap();
    let (written, output) = std::thread::scope(|scope| {
        let writer = scope.spawn(move || input.write_all(session.script.as_bytes()));
        let output = child.wait_with_output();
        (writer.join().unwrap(), output)
    });
    let out = output.unwrap_or_else(|_| fail(src, 0, "E038", "Cannot read cvc5 result"));
    if written.is_err()
        || !out.status.success()
        || !String::from_utf8_lossy(&out.stdout)
            .lines()
            .eq(session.expected.iter().map(String::as_str))
    {
        fail(src, 0, "E038", "cvc5 replay failed or disagreed with Z3");
    }
}

pub(super) fn run(src: &str, p: &Program, export: bool) {
    LOG.with(|log| log.replace(Some(Vec::new())));
    let result = verification::attempt(|| verification::prove(src, p));
    let sessions = LOG.with(|log| log.take().unwrap());
    if let Err(d) = result {
        super::reject(d);
    }
    if export {
        let rows: Vec<_> = sessions
            .iter()
            .map(|s| {
                format!(
                    r#"{{"smt2":{},"expected":{}}}"#,
                    quote(&s.script),
                    super::analysis::strings(&s.expected)
                )
            })
            .collect();
        println!(r#"{{"status":"proved","sessions":[{}]}}"#, rows.join(","));
        return;
    }
    if sessions.is_empty() {
        fail(src, 0, "E038", "No symbolic queries to cross-check");
    }
    for s in &sessions {
        replay(src, s);
    }
    let count: usize = sessions.iter().map(|s| s.expected.len()).sum();
    println!(
        r#"{{"status":"proved","solvers":["z3","cvc5"],"sessions":{},"queries":{count}}}"#,
        sessions.len()
    );
}
