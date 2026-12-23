"""Action Synthesizer sub-agent translating routed tabs into format-specific downstream outputs."""

from __future__ import annotations

import hashlib

from tab_orchestrator.models import (
    CapturedTab,
    SynthesizedActionArtifact,
    TabRouteDecision,
    TemplateType,
    WorkstreamDefinition,
)


class ActionSynthesizer:
    """Builds concrete action artifacts per workstream template rather than passive summaries."""

    def synthesize(
        self,
        tab: CapturedTab,
        workstream: WorkstreamDefinition,
        decision: TabRouteDecision,
    ) -> SynthesizedActionArtifact:
        digest = hashlib.sha256(f"{tab.tab_id}:{workstream.id}".encode()).hexdigest()[:10]
        artifact_id = f"art-{digest}"
        excerpt = (tab.dom_excerpt or tab.title).strip()

        if workstream.template_type == TemplateType.EXECUTION_BRIEF:
            headline, md_body, payload = self._build_execution_brief(tab, workstream, excerpt)
        elif workstream.template_type == TemplateType.DIGEST_SNIPPET:
            headline, md_body, payload = self._build_digest_snippet(tab, workstream, excerpt)
        elif workstream.template_type == TemplateType.BACKLOG_SPEC:
            headline, md_body, payload = self._build_backlog_spec(tab, workstream, excerpt)
        else:
            headline, md_body, payload = self._build_market_radar_note(tab, workstream, excerpt)

        payload["routing_confidence"] = decision.confidence
        payload["matched_memory_rule_id"] = decision.matched_memory_rule_id

        return SynthesizedActionArtifact(
            artifact_id=artifact_id,
            tab_id=tab.tab_id,
            workstream_id=workstream.id,
            template_type=workstream.template_type,
            output_sink=workstream.output_sink,
            headline=headline,
            markdown_body=md_body,
            structured_payload=payload,
            screenshot_ref=tab.screenshot_path,
        )

    @staticmethod
    def _build_execution_brief(
        tab: CapturedTab,
        workstream: WorkstreamDefinition,
        excerpt: str,
    ) -> tuple[str, str, dict[str, object]]:
        headline = f"[Action Brief] {tab.title}"
        screenshot_line = (
            f"\n- **Archived Screenshot:** `{tab.screenshot_path}`" if tab.screenshot_path else ""
        )
        md = (
            f"### {headline}\n"
            f"- **Workstream:** {workstream.name}\n"
            f"- **Source:** [{tab.domain}]({tab.url}){screenshot_line}\n"
            f"- **Extracted Signal:** {excerpt}\n"
            f"- **Recommended Next Action:** Incorporate key findings from `{tab.domain}` "
            f"into the active {workstream.name} deliverable and assign follow-up owner.\n"
        )
        payload: dict[str, object] = {
            "source_url": tab.url,
            "domain": tab.domain,
            "signal_summary": excerpt,
            "status": "ready_for_execution",
        }
        return headline, md, payload

    @staticmethod
    def _build_digest_snippet(
        tab: CapturedTab,
        workstream: WorkstreamDefinition,
        excerpt: str,
    ) -> tuple[str, str, dict[str, object]]:
        section = workstream.default_section or "Signals & Highlights"
        headline = f"[{section}] {tab.title}"
        ephemeral_badge = " *(ephemeral snapshot archived)*" if tab.screenshot_path else ""
        md = (
            f"### {headline}\n"
            f"**Target Section:** `{section}`{ephemeral_badge}\n\n"
            f"> {excerpt}\n\n"
            f"**Link:** [{tab.title}]({tab.url})\n"
        )
        if tab.screenshot_path:
            md += f"**Visual Archive:** `{tab.screenshot_path}`\n"
        payload: dict[str, object] = {
            "section": section,
            "source_url": tab.url,
            "quote_or_thesis": excerpt,
            "ephemeral_archived": bool(tab.screenshot_path),
        }
        return headline, md, payload

    @staticmethod
    def _build_backlog_spec(
        tab: CapturedTab,
        workstream: WorkstreamDefinition,
        excerpt: str,
    ) -> tuple[str, str, dict[str, object]]:
        headline = f"[Prototype Backlog] {tab.title}"
        md = (
            f"### {headline}\n"
            f"- **Source Reference:** [{tab.title}]({tab.url})\n"
            f"- **Capability / Thesis:** {excerpt}\n"
            f"- **Proposed Experiment:** Build a scoped prototype validating `{tab.domain}` "
            "capabilities against synthetic benchmark inputs.\n"
            "- **Effort Tier:** Scoped Spike (1–2 sessions)\n"
        )
        payload: dict[str, object] = {
            "source_url": tab.url,
            "capability_thesis": excerpt,
            "effort_tier": "spike",
            "disposition": "experiment_queue",
        }
        return headline, md, payload

    @staticmethod
    def _build_market_radar_note(
        tab: CapturedTab,
        workstream: WorkstreamDefinition,
        excerpt: str,
    ) -> tuple[str, str, dict[str, object]]:
        headline = f"[Market Radar] {tab.domain} — {tab.title}"
        md = (
            f"### {headline}\n"
            f"- **Vendor / Domain:** `{tab.domain}` ([link]({tab.url}))\n"
            f"- **Observed Positioning / Change:** {excerpt}\n"
            "- **Comparison Impact:** Review against current architecture assumptions and "
            "update capability comparison matrix.\n"
        )
        payload: dict[str, object] = {
            "vendor_domain": tab.domain,
            "source_url": tab.url,
            "observed_change": excerpt,
        }
        return headline, md, payload
