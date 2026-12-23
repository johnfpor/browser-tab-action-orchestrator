"""Unit and integration tests for Browser Tab Action Orchestrator."""

from __future__ import annotations

from pathlib import Path

from tab_orchestrator.cli import main as cli_main
from tab_orchestrator.memory import EpisodicMemoryStore
from tab_orchestrator.models import CapturedSession, CapturedTab, ClosePolicy
from tab_orchestrator.orchestrator import TabActionOrchestrator

REPO_ROOT = Path(__file__).resolve().parents[1]
SYNTHETIC_PROFILE = REPO_ROOT / "examples" / "profiles" / "synthetic_workspace.yaml"
SYNTHETIC_SESSION = REPO_ROOT / "examples" / "sessions" / "synthetic_open_tabs.json"
SEED_MEMORY = REPO_ROOT / "examples" / "memory" / "seed_episodic_memory.jsonl"


def test_domain_normalization() -> None:
    tab = CapturedTab(
        tab_id="t-1",
        url="https://www.Docs.Northstar.Example/spec",
        title="Launch Spec",
    )
    assert tab.domain == "docs.northstar.example"


def test_synthetic_end_to_end_orchestration(tmp_path: Path) -> None:
    profile = TabActionOrchestrator.load_profile(SYNTHETIC_PROFILE)
    session = TabActionOrchestrator.load_session(SYNTHETIC_SESSION)
    memory = EpisodicMemoryStore(SEED_MEMORY)

    orchestrator = TabActionOrchestrator(profile=profile, memory=memory)
    manifest = orchestrator.run_session(session)

    assert manifest.total_tabs == 6
    # tab-105 has zero matching signals and must enter the human-in-the-loop disambiguation queue
    assert manifest.disambiguation_required_count == 1
    assert manifest.disambiguation_queue[0].tab_id == "tab-105"
    assert "tab-105" in manifest.kept_open_tab_ids

    # tab-101 is pinned so it must remain open even after artifact synthesis
    assert "tab-101" in manifest.kept_open_tab_ids

    # tab-103 routes to prototype-and-experiment-backlog which uses reopen_next_session policy
    reopen_ids = {entry.tab_id for entry in manifest.reopen_next_session}
    assert "tab-103" in reopen_ids

    # tab-104 (lexical overlap) and tab-106 (episodic memory rule) fan out to 2 sinks each
    assert manifest.multi_purpose_tabs_count >= 2

    # Ephemeral social tab preserves screenshot reference in synthesized artifact
    tab_102_artifacts = [a for a in manifest.artifacts if a.tab_id == "tab-102"]
    assert tab_102_artifacts
    assert tab_102_artifacts[0].screenshot_ref == "screenshots/tab-102-social-thread.png"

    written = orchestrator.write_outputs(manifest, tmp_path)
    assert "closeout_manifest.json" in written
    assert "reopen_tomorrow.json" in written
    assert (tmp_path / "closeout_manifest.json").exists()


def test_self_improving_episodic_memory_resolves_disambiguation(tmp_path: Path) -> None:
    profile = TabActionOrchestrator.load_profile(SYNTHETIC_PROFILE)
    mem_file = tmp_path / "learned_memory.jsonl"
    memory = EpisodicMemoryStore(mem_file)

    ambiguous_session = CapturedSession(
        session_id="learn-test",
        tabs=[
            CapturedTab(
                tab_id="tab-ambig",
                url="https://unclassified-portal.example/notes/misc-772",
                title="Untitled Working Scratchpad — Friday Sync",
                dom_excerpt="General logistics notes.",
            )
        ],
    )

    orchestrator = TabActionOrchestrator(profile=profile, memory=memory)

    # Pass 1: Before human feedback -> requires disambiguation
    first_manifest = orchestrator.run_session(ambiguous_session)
    assert first_manifest.disambiguation_required_count == 1
    assert first_manifest.routed_tabs_count == 0

    # Human-in-the-loop teaches the memory consolidator via CLI
    exit_code = cli_main(
        [
            "teach",
            "--memory",
            str(mem_file),
            "--domain",
            "unclassified-portal.example",
            "--pattern",
            "friday sync",
            "--workstreams",
            "campaign-and-gtm-briefs",
            "--note",
            "Friday sync scratchpads belong to GTM execution briefs",
        ]
    )
    assert exit_code == 0

    # Pass 2: Reload memory store -> automatically routes without disambiguation
    reloaded_orchestrator = TabActionOrchestrator(
        profile=profile,
        memory=EpisodicMemoryStore(mem_file),
    )
    second_manifest = reloaded_orchestrator.run_session(ambiguous_session)
    assert second_manifest.disambiguation_required_count == 0
    assert second_manifest.routed_tabs_count == 1
    decision = second_manifest.decisions[0]
    assert decision.target_workstreams == ["campaign-and-gtm-briefs"]
    assert decision.close_policy == ClosePolicy.CLOSE_AFTER_ACTION
    assert decision.matched_memory_rule_id is not None
