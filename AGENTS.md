# Working on APL

Read README.md and docs/checklist.md for current scope and research goals. Use APL in prose and apl in paths. Keep the reference interpreter and Rust generation consistent. Add positive and negative fixtures when extending syntax. Preserve diagnostic codes and source locations.

Run python3 -m unittest discover -s tests -v from this directory. Report any skips. With rustc installed the native test compares both backends. Keep build products under build/. Mark research checklist items complete only with evidence.
