# APL
Run `python3 tools/plan.py` for the next task or pass its ID. Read only relevant files.
Preserve diagnostic codes and interpreter/native parity. Add positive and negative tests.
Run `python3 -m unittest discover -s tests -v`. Report skips. Keep outputs in build/.
Link evidence before ticking checks in docs/checklist.md. Never weaken the evaluator.
At each completed milestone, run tests, commit the scoped changes, push to origin and verify the remote commit. Report pending pushes if access fails. Never force-push.
For feature lookup use python3 apl.py context "query". Check unresolved anchors against source.
