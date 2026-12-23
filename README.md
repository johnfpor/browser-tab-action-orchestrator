# Browser Tab Action Orchestrator

A config-driven **Agent Skill (`SKILL.md`) and Sub-Agent Reference Architecture** for end-of-session browser tab triage, downstream workflow execution, next-session state restoration, and human-in-the-loop episodic routing memory.

Instead of collapsing open browser tabs into a passive reading list or generic text summary, `browser-tab-action-orchestrator` classifies each captured tab against a declarative **Workspace Profile** (`YAML`), builds format-specific downstream action artifacts (`execution_brief`, `digest_snippet`, `backlog_spec`, `market_radar_note`), defers low-confidence tabs for human disambiguation, and records user overrides into a line-delimited episodic memory store (`episodic_memory.jsonl`) so routing precision compounds over time.

> **Reference Architecture Data Boundary:** Everything in this public repository runs offline against **100% synthetic profiles and synthetic tab snapshots** (`examples/`). Local or private production profiles (`*.local.yaml`, `profiles/private/`, `data/private/`) are excluded by `.gitignore` so personal workstreams, URLs, and runtime memory remain isolated in local storage or a separate private repository.

---

## 1. System Architecture

```mermaid
flowchart LR
    subgraph Capture["1. Browser Capture Layer"]
        Ext["Chrome MV3 Exporter<br/>(capture/chrome-extension-mv3)"]
        Snap["CapturedSession JSON<br/>(URLs, DOM Excerpts, Screenshots)"]
        Ext --> Snap
    end

    subgraph Config["2. Declarative Context & Memory"]
        Int["Onboarding Interviewer<br/>(agents/onboarding-interviewer.md)"]
        Prof["WorkspaceProfile YAML<br/>(Workstreams & Thresholds)"]
        Mem[("Episodic Memory Store<br/>(episodic_memory.jsonl)")]
        Int -. "elicits once" .-> Prof
    end

    subgraph Core["3. Orchestration Runtime (src/tab_orchestrator)"]
        Cls["Context Classifier<br/>(1-to-N Multi-Purpose Routing)"]
        Gate{"Confidence >=<br/>Threshold?"}
        Syn["Action Synthesizer<br/>(Format-Aware Templates)"]
        HIL["Disambiguation Queue<br/>(Keep Tab Open & Ask User)"]
    end

    subgraph Outputs["4. Action Sinks & Session State"]
        Art["Structured Markdown Sinks<br/>(Briefs, Digests, Backlog, Radar)"]
        Reopen["reopen_tomorrow.json<br/>(Deferred Deep-Work Tabs)"]
        Man["closeout_manifest.json<br/>(Full Audit Log)"]
    end

    Snap --> Cls
    Prof --> Cls
    Mem --> Cls
    Cls --> Gate
    Gate -- "Yes" --> Syn
    Gate -- "No" --> HIL
    HIL -- "tab-orchestrator teach" --> Mem
    Syn --> Art
    Syn --> Reopen
    Syn --> Man
```

---

## 2. Human-in-the-Loop & Self-Improving Memory Lifecycle

When a captured tab falls below `WorkspaceProfile.disambiguation_threshold`—or spans multiple workstreams on an unfamiliar domain—the orchestrator refuses to close or misroute the tab silently. Instead, it emits a structured `DisambiguationPrompt` and consolidates the user's resolution into `episodic_memory.jsonl`:

```mermaid
sequenceDiagram
    participant Chrome as Chrome Session JSON
    participant Orch as TabActionOrchestrator
    participant Mem as EpisodicMemoryStore
    participant User as Human Reviewer

    Chrome->>Orch: CapturedTab (unclassified-portal.example)
    Orch->>Mem: match(domain, url/title/excerpt)
    Mem-->>Orch: No prior rule found
    Orch-->>User: Queue DisambiguationPrompt (keep tab open, score=0.00)
    User->>Mem: tab-orchestrator teach --domain unclassified-portal.example --pattern "friday sync" --workstreams campaign-and-gtm-briefs
    Note over Mem: Idempotent upsert (mem-xxxxxxxx, confirmations=1)
    Chrome->>Orch: Next Session — matching tab appears
    Orch->>Mem: match(domain, pattern="friday sync")
    Mem-->>Orch: EpisodicMemoryRule (+0.55 boost -> campaign-and-gtm-briefs)
    Orch-->>User: Synthesize Execution Brief + Close Tab Automatically
```

---

## 3. Key Capabilities

- **Action-First Artifact Synthesis (Not Passive Summaries):** Each workstream binds to an explicit `TemplateType` (`execution_brief`, `digest_snippet`, `backlog_spec`, `market_radar_note`) and target sink path.
- **Multi-Purpose (`1 -> N`) Tab Fan-Out:** A single tab (for example, a vendor pricing update that impacts both competitive tracking and an active launch brief) automatically routes to multiple sinks when multiple workstreams clear the confidence threshold within `multi_route_delta` or match a multi-target episodic memory rule.
- **Ephemeral & Signed-In Feed Preservation:** Tabs from configured `ephemeral_domains` (such as authenticated social feeds) preserve local screenshot references (`screenshot_path`) inside downstream artifacts before tab closeout.
- **Tab Lifecycle Policies (`ClosePolicy`):** Enforces per-workstream and pinned-tab dispositions (`close_after_action`, `reopen_next_session` written to `reopen_tomorrow.json`, or `keep_open`).
- **Pluggable Classifier Protocol:** Ships with an offline, deterministic `HybridContextClassifier` (zero API keys required) alongside a `ClassifierProvider` protocol and structured LLM prompt builder (`build_llm_classification_prompt`) for drop-in model execution.

---

## 4. Repository Structure

```text
browser-tab-action-orchestrator/
├── SKILL.md                                  # Portable root Agent Skill definition
├── agents/                                   # Sub-agent specifications & contracts
│   ├── onboarding-interviewer.md             # Elicits WorkspaceProfile YAML via 5-step interview
│   ├── context-classifier.md                 # Multi-label routing & confidence threshold rules
│   ├── action-synthesizer.md                 # Format-specific artifact generation contracts
│   └── memory-consolidator.md                # Human-in-the-loop feedback -> JSONL rule consolidation
├── capture/
│   └── chrome-extension-mv3/                 # Unpacked Chrome Manifest V3 window tab exporter
├── src/tab_orchestrator/                     # Typed Python 3.11+ orchestration runtime
│   ├── models.py                             # Pydantic v2 schemas & JSON Schema contracts
│   ├── memory.py                             # JSONL episodic routing memory store
│   ├── classifier.py                         # Hybrid lexical + memory scorer & LLM provider protocol
│   ├── synthesizer.py                        # Downstream Markdown & structured payload builders
│   ├── orchestrator.py                       # End-to-end session runner & manifest writer
│   └── cli.py                                # `tab-orchestrator` CLI (`run`, `teach`, `inspect-schema`)
├── examples/                                 # 100% synthetic fixtures & committed sample outputs
│   ├── profiles/synthetic_workspace.yaml
│   ├── sessions/synthetic_open_tabs.json
│   ├── memory/seed_episodic_memory.jsonl
│   └── sample_output/
├── tests/
│   └── test_orchestrator.py                  # Pytest unit & self-improving memory integration tests
└── .github/workflows/ci.yml                  # Automated Ruff lint, Pytest, and CLI smoke test
```

---

## 5. Quickstart (Run Synthetic Demo in 60 Seconds)

### Install

```bash
git clone https://github.com/johnfpor/browser-tab-action-orchestrator.git
cd browser-tab-action-orchestrator
python3 -m pip install -e ".[dev]"
```

### 1. Run a Closeout Session Against the Synthetic Dataset

```bash
tab-orchestrator run \
  --profile examples/profiles/synthetic_workspace.yaml \
  --session examples/sessions/synthetic_open_tabs.json \
  --memory examples/memory/seed_episodic_memory.jsonl \
  --output-dir runtime_output
```

This evaluates 6 synthetic browser tabs for a fictional persona (*Jordan Vance, Northstar Cloud Systems*):
- **`tab-101`** (Pinned launch doc) → Generates a GTM `execution_brief` and keeps the pinned tab open.
- **`tab-102`** (Ephemeral social thread with screenshot) → Slots a `digest_snippet` into `Signals & Field Notes` with archived screenshot metadata and closes the tab.
- **`tab-103`** (MCP SDK repo) → Writes a `backlog_spec` and schedules the URL in `reopen_tomorrow.json`.
- **`tab-104`** & **`tab-106`** (Multi-purpose vendor pricing & warehouse changelog) → Fan out to **two** downstream sinks simultaneously.
- **`tab-105`** (Unclassified scratchpad) → Blocked by the confidence gate (`0.00 < 0.42`), kept open, and added to `disambiguation_queue`.

### 2. Teach Episodic Memory to Resolve the Ambiguous Tab

```bash
cp examples/memory/seed_episodic_memory.jsonl runtime_output/memory.jsonl

tab-orchestrator teach \
  --memory runtime_output/memory.jsonl \
  --domain unclassified-portal.example \
  --pattern "friday sync" \
  --workstreams campaign-and-gtm-briefs \
  --note "Route Friday sync scratchpads to GTM execution briefs"
```

Re-run with `--memory runtime_output/memory.jsonl` and `tab-105` routes automatically with `0` pending disambiguations.

### 3. Inspect JSON Schemas & Run Tests

```bash
tab-orchestrator inspect-schema --model manifest
pytest -v
ruff check src tests
```

---

## 6. Capturing Real Browser Tabs & Private Configuration

1. **Load the Chrome Exporter (Optional):**
   Open `chrome://extensions`, enable **Developer mode**, click **Load unpacked**, and select `capture/chrome-extension-mv3/`. Clicking **Export Current Window** downloads a `session-YYYY-MM-DD-tabs.json` snapshot locally.
2. **Keep Personal Context Private:**
   Run the `agents/onboarding-interviewer.md` prompt with your preferred coding agent to generate `workspace.local.yaml` (ignored by Git in this repo), or store your personal profile, `episodic_memory.jsonl`, and output sinks inside a separate **private** repository that imports `browser-tab-action-orchestrator` as a package dependency.

---

## License

MIT — see [LICENSE](LICENSE).
