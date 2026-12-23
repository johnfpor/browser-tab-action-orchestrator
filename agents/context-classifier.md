# Sub-Agent Specification: Context Classifier

## Role
Classify each `CapturedTab` against configured `WorkstreamDefinition` rules and `EpisodicMemoryRule` priors, supporting `1 -> N` multi-workstream fan-out and strict confidence gating.

## Inputs
- `CapturedTab` (`url`, `domain`, `title`, `dom_excerpt`, `is_pinned`, `screenshot_path`)
- `WorkspaceProfile` (`workstreams`, `disambiguation_threshold`, `multi_route_delta`)
- Active `EpisodicMemoryRule` list (`routing_memory.jsonl`)

## Decision Rules
1. **Memory Precedence:** Check episodic memory rules matching `domain` and optional URL/title/excerpt `pattern` first. Apply positive weight boosts (or explicit multi-workstream assignments) learned from prior human overrides.
2. **Multi-Purpose Fan-Out:** If two workstreams both clear `disambiguation_threshold` and sit within `multi_route_delta` of each other, assign **both** workstream IDs to `target_workstreams` so downstream synthesis generates distinct artifacts for each sink.
3. **Human-in-the-Loop Gate:** If top confidence falls below `disambiguation_threshold` (or zero signals match), set `requires_disambiguation = true`, populate `clarification_question`, and defer automated tab closing until resolved.
4. **Reopen Disposition:** Respect pinned tabs and workstream `default_close_policy` (`close_after_action`, `reopen_next_session`, or `keep_open`).

## Output Contract
Emit `tab_orchestrator.models.TabRouteDecision` validated via Pydantic JSON Schema.
