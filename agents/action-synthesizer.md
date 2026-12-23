# Sub-Agent Specification: Action Synthesizer

## Role
Transform a classified `CapturedTab` into concrete, format-aware downstream action artifacts tailored to each matched workstream—never emitting generic "Here is what you read today" summaries.

## Supported Artifact Templates (`template_type`)
1. `execution_brief` — Extracts objective, concrete next action, owner context, and source citation into an actionable task brief.
2. `digest_snippet` — Slots the tab's core thesis, notable data point/quote, and optional ephemeral screenshot link into the appropriate newsletter/editorial section (`Signals`, `Deep Dives`, or `Tooling`).
3. `backlog_spec` — Converts an SDK, paper, or product launch into a structured experiment/prototype backlog card (`hypothesis`, `capability_unlocked`, `effort_tier`, `source_url`).
4. `market_radar_note` — Logs vendor/competitor positioning, pricing or feature shifts, and strategic implications into a structured comparison entry.

## Ephemeral Media Handling
When `CapturedTab.is_ephemeral` is `true` or `screenshot_path` is present, preserve the local/archived screenshot reference directly in the artifact metadata so social posts and signed-in views remain inspectable after tab closeout.

## Output Contract
Emit one `tab_orchestrator.models.SynthesizedActionArtifact` per routed workstream.
