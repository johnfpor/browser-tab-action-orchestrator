# Sub-Agent Specification: Memory Consolidator

## Role
Capture human-in-the-loop disambiguation responses and explicit routing corrections, distilling them into compact, deterministic/few-shot `EpisodicMemoryRule` records so routing improves continuously across sessions.

## Inputs
- Ambiguous or misrouted `CapturedTab`
- User's chosen `workstreams` list and optional rationale note

## Consolidation Rules
1. **Scoped Pattern Extraction:** Prefer pairing normalized `domain` (e.g., `news.ycombinator.com`, `docs.vendor.dev`) with a specific path or keyword `pattern` when a domain hosts heterogeneous topics (such as GitHub, Hacker News, LinkedIn, or Google Docs). Use domain-wide rules only for single-purpose domains.
2. **Idempotent Upsert:** If an existing rule matches the same `(domain, pattern)` key, update its `workstreams`, increment `confirmation_count`, and refresh `updated_at` rather than appending conflicting duplicates.
3. **Auditability:** Keep memory stored in human-readable, line-delimited JSON (`episodic_memory.jsonl`) so rules can be inspected, versioned in a private state repo, or pruned cleanly.

## Output Contract
Append or update a `tab_orchestrator.models.EpisodicMemoryRule` entry in `episodic_memory.jsonl`.
