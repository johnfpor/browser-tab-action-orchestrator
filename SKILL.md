---
name: browser-tab-action-orchestrator
description: End-of-session browser tab triage skill and sub-agent orchestrator. Evaluates exported Chrome tab snapshots against user-defined workstream profiles, executes structured downstream artifact builders, prompts for human-in-the-loop disambiguation on uncertain tabs, generates next-day reopen manifests, and updates episodic routing memory.
---

# Browser Tab Action Orchestrator (`SKILL.md`)

Use this skill when running an end-of-day or end-of-sprint browser tab closeout session, onboarding a new workspace profile, or recording routing feedback into episodic memory.

## Sub-Agent Topology

This skill coordinates four specialized sub-agent contracts located in `agents/`:

1. **Onboarding Interviewer (`agents/onboarding-interviewer.md`):** Runs once (or on profile refresh) to elicit active workstreams, output formats, confidence thresholds, and reopen rules into a local or private `workspace_profile.yaml`.
2. **Context Classifier (`agents/context-classifier.md`):** Evaluates each `CapturedTab` against the active `WorkspaceProfile` and `EpisodicMemoryRule` store. Supports `1 -> N` multi-action routing for tabs spanning multiple workstreams and flags tabs below the confidence threshold for disambiguation.
3. **Action Synthesizer (`agents/action-synthesizer.md`):** Generates format-specific downstream artifacts (structured action briefs, section-slotted digest entries, prototype backlog specs, market radar notes) rather than generic tab summaries.
4. **Memory Consolidator (`agents/memory-consolidator.md`):** Converts human-in-the-loop disambiguation choices and manual overrides into durable `EpisodicMemoryRule` entries (`routing_memory.jsonl`) so classification accuracy improves across sessions.

## Execution Workflow

1. **Capture Active Session:**
   Export active Chrome tabs (including readable DOM excerpts and screenshot paths for ephemeral/authenticated feeds) via the Manifest V3 companion extension in `capture/chrome-extension-mv3/` or run against the synthetic fixture in `examples/sessions/synthetic_open_tabs.json`.
2. **Run Orchestration Pipeline:**
   ```bash
   python -m tab_orchestrator run \
     --profile examples/profiles/synthetic_workspace.yaml \
     --session examples/sessions/synthetic_open_tabs.json \
     --memory examples/sample_output/episodic_memory.jsonl \
     --output-dir runtime_output
   ```
3. **Resolve Disambiguation Queue (Human-in-the-Loop):**
   When `closeout_manifest.json` lists tabs with `requires_disambiguation: true`, ask the user which workstream(s) apply and persist the learned rule:
   ```bash
   python -m tab_orchestrator teach \
     --memory examples/sample_output/episodic_memory.jsonl \
     --domain example.com \
     --pattern "pricing" \
     --workstreams vendor-and-market-radar,campaign-and-gtm-briefs \
     --note "Route competitor pricing updates to both Market Radar and GTM Briefs"
   ```
4. **Close & Restore:**
   Close processed tabs in Chrome and load `reopen_tomorrow.json` at the start of the next work session for deferred deep-work tabs.
