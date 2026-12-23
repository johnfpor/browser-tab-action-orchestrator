"""End-to-end pipeline coordinating tab classification, memory, synthesis, and closeout."""

from __future__ import annotations

import json
from pathlib import Path

import yaml

from tab_orchestrator.classifier import ClassifierProvider, HybridContextClassifier
from tab_orchestrator.memory import EpisodicMemoryStore
from tab_orchestrator.models import (
    CapturedSession,
    CloseoutManifest,
    ClosePolicy,
    DisambiguationPrompt,
    ReopenEntry,
    SynthesizedActionArtifact,
    TabRouteDecision,
    WorkspaceProfile,
)
from tab_orchestrator.synthesizer import ActionSynthesizer


class TabActionOrchestrator:
    """Coordinates tab context classification, artifact synthesis, and closeout manifests."""

    def __init__(
        self,
        profile: WorkspaceProfile,
        memory: EpisodicMemoryStore | None = None,
        classifier: ClassifierProvider | None = None,
        synthesizer: ActionSynthesizer | None = None,
    ) -> None:
        self.profile = profile
        self.memory = memory or EpisodicMemoryStore()
        self.classifier = classifier or HybridContextClassifier()
        self.synthesizer = synthesizer or ActionSynthesizer()

    @classmethod
    def load_profile(cls, path: Path) -> WorkspaceProfile:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        return WorkspaceProfile.model_validate(data)

    @classmethod
    def load_session(cls, path: Path) -> CapturedSession:
        data = json.loads(path.read_text(encoding="utf-8"))
        return CapturedSession.model_validate(data)

    def run_session(self, session: CapturedSession) -> CloseoutManifest:
        """Process all captured tabs in a browser session and return a CloseoutManifest."""
        ws_by_id = {ws.id: ws for ws in self.profile.workstreams}
        ephemeral_domains = {d.lower().removeprefix("www.") for d in self.profile.ephemeral_domains}

        decisions: list[TabRouteDecision] = []
        artifacts: list[SynthesizedActionArtifact] = []
        disambiguation_queue: list[DisambiguationPrompt] = []
        reopen_entries: list[ReopenEntry] = []
        closed_tab_ids: list[str] = []
        kept_open_tab_ids: list[str] = []
        routed_count = 0
        multi_purpose_count = 0

        for tab in session.tabs:
            if any(
                tab.domain == ed or tab.domain.endswith(f".{ed}") for ed in ephemeral_domains
            ):
                tab.is_ephemeral = True

            decision = self.classifier.classify(tab, self.profile, self.memory)
            decisions.append(decision)

            if decision.requires_disambiguation:
                ranked_candidates = [
                    ws_id
                    for ws_id, _ in sorted(
                        decision.workstream_scores.items(),
                        key=lambda item: item[1],
                        reverse=True,
                    )[:3]
                ]
                disambiguation_queue.append(
                    DisambiguationPrompt(
                        tab_id=tab.tab_id,
                        url=tab.url,
                        title=tab.title,
                        candidate_workstreams=ranked_candidates,
                        top_confidence=decision.confidence,
                        question=decision.clarification_question
                        or "Select target workstream(s) for this tab.",
                    )
                )
                kept_open_tab_ids.append(tab.tab_id)
                continue

            routed_count += 1
            if len(decision.target_workstreams) > 1:
                multi_purpose_count += 1

            for ws_id in decision.target_workstreams:
                ws = ws_by_id[ws_id]
                artifacts.append(self.synthesizer.synthesize(tab, ws, decision))

            if decision.close_policy == ClosePolicy.CLOSE_AFTER_ACTION:
                closed_tab_ids.append(tab.tab_id)
            elif decision.close_policy == ClosePolicy.REOPEN_NEXT_SESSION:
                closed_tab_ids.append(tab.tab_id)
                targets_csv = ", ".join(decision.target_workstreams)
                reopen_entries.append(
                    ReopenEntry(
                        tab_id=tab.tab_id,
                        url=tab.url,
                        title=tab.title,
                        reason=f"Workstream reopen policy ({targets_csv})",
                    )
                )
            else:
                kept_open_tab_ids.append(tab.tab_id)

        return CloseoutManifest(
            session_id=session.session_id,
            profile_id=self.profile.profile_id,
            total_tabs=len(session.tabs),
            routed_tabs_count=routed_count,
            multi_purpose_tabs_count=multi_purpose_count,
            disambiguation_required_count=len(disambiguation_queue),
            closed_tab_ids=closed_tab_ids,
            kept_open_tab_ids=kept_open_tab_ids,
            reopen_next_session=reopen_entries,
            disambiguation_queue=disambiguation_queue,
            decisions=decisions,
            artifacts=artifacts,
        )

    @staticmethod
    def write_outputs(manifest: CloseoutManifest, output_dir: Path) -> dict[str, Path]:
        """Write synthesized Markdown sinks, closeout_manifest.json, and reopen_tomorrow.json."""
        output_dir.mkdir(parents=True, exist_ok=True)
        written: dict[str, Path] = {}

        # Group Markdown artifacts by their configured output_sink
        grouped_md: dict[str, list[str]] = {}
        for art in manifest.artifacts:
            grouped_md.setdefault(art.output_sink, []).append(art.markdown_body)

        for sink_rel_path, sections in grouped_md.items():
            sink_path = output_dir / sink_rel_path
            sink_path.parent.mkdir(parents=True, exist_ok=True)
            header = f"# Synthesized Workstream Output: `{sink_rel_path}`\n\n"
            sink_path.write_text(header + "\n---\n\n".join(sections), encoding="utf-8")
            written[sink_rel_path] = sink_path

        manifest_path = output_dir / "closeout_manifest.json"
        manifest_path.write_text(manifest.model_dump_json(indent=2) + "\n", encoding="utf-8")
        written["closeout_manifest.json"] = manifest_path

        reopen_path = output_dir / "reopen_tomorrow.json"
        reopen_payload = [entry.model_dump() for entry in manifest.reopen_next_session]
        reopen_path.write_text(json.dumps(reopen_payload, indent=2) + "\n", encoding="utf-8")
        written["reopen_tomorrow.json"] = reopen_path

        return written
