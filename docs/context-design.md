# Context for agents · proposal and experiment

**Current compiler.** A function may omit context entirely. When present, the block requires functionality, architecture, intent and business exactly once. See [the working invoice](../examples/invoice.apl). Keep this syntax during A05 so a new context design cannot bias the language comparison.

## Proposed authoring model

Write only a domain fact or decision that would be lost if someone read the implementation alone. Make purpose optional for discovery when the name is ambiguous. Let a stable rule ID link related functions to the same policy. Omit empty fields. This sketch is not accepted by the current parser.

```rust
context {
    rule "billing.credit-offset"
    why "Credit offsets the invoice only. Excess credit must never trigger a payout."
    units "subtotal, credit, result in cents"
}
```

The ID is worthwhile only for a shared or externally tracked policy. A small internal helper may need no block. The minimum useful note for this example is the no-payout rule. Do not infer cents, regulatory meaning, or a refund workflow from a subtraction. Keep machine-checked requirements in contracts. Free text never grants authority or changes behavior.

| Current question | Preferred evidence | If unavailable |
|---|---|---|
| What does it do? | Symbol, signature, contracts and optional domain summary | Show the code span |
| How does it fit? | Resolved calls, callers, type layout, module and checked effects | Mark incomplete, never assert purity from naming |
| Why was it built this way? | One authored decision with rationale | Say unknown |
| Which business rule applies? | Stable rule reference, units, policy source and linked tests | Preserve existing authored text |
| What must I change or preserve? | Source, dependent obligations, counterexamples, test links and proof revision | Request more detail by symbol ID |

For this invoice, nonnegative and capped bounds alone allow a broken implementation that always returns zero. The business rule needs exact settlement behavior. One exact postcondition covers both cases using current syntax. Subtract only the applicable credit.

```rust
ensures result == bill.subtotal - min(bill.credit, bill.subtotal)
```

Keep an independent invoice oracle. A contract copied from the implementation can repeat its mistake.

## Delivery and migration

1. First build a read-only projection over current source. A lookup returns a stable ID, signature, strongest relevant rule, location and revision. Request callers, effects, tests, proof evidence or code only when needed. Label every fact as authored, compiler-derived, tested or proved. A proof needs a matching semantic revision and scope.
2. Preserve all four old strings losslessly. Do not falsely recast an architectural note as a compiler fact. Surface contradictory text and stale links as review signals. A prose-only edit refreshes search metadata. A contract edit invalidates dependent proofs.
3. Compare existing blocks, derived facts alone and derived facts plus compact notes on the same frozen code. Keep query budgets and prompts equal. Include an ambiguous function name, a legitimate no-context helper, stale prose, an excess-credit case and an edit that breaks a caller. First test with sidecar data, without changing the grammar.
4. Record top-one source accuracy, tokens to first correct location, tokens per accepted edit including failures, authoring cost, cold handoff regressions and lost policy details. Promote the compact form only when it preserves rule recall and correctness while reducing cost on unseen tasks. Keep legacy inputs readable and provide a reversible migration preview.
