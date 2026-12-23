"""Context Classifier sub-agent engine with pluggable provider protocol and deterministic scorer."""

from __future__ import annotations

import re
from typing import Protocol

from tab_orchestrator.memory import EpisodicMemoryStore
from tab_orchestrator.models import (
    CapturedTab,
    ClosePolicy,
    TabRouteDecision,
    WorkspaceProfile,
    WorkstreamDefinition,
)


class ClassifierProvider(Protocol):
    """Protocol allowing drop-in replacement with an LLM structured-output provider."""

    def classify(
        self,
        tab: CapturedTab,
        profile: WorkspaceProfile,
        memory: EpisodicMemoryStore,
    ) -> TabRouteDecision: ...


class HybridContextClassifier:
    """Reference classifier combining domain/keyword signals with learned episodic memory rules."""

    def classify(
        self,
        tab: CapturedTab,
        profile: WorkspaceProfile,
        memory: EpisodicMemoryStore,
    ) -> TabRouteDecision:
        matched_rules = memory.match(tab)
        top_rule = matched_rules[0] if matched_rules else None

        scores: dict[str, float] = {}
        reasons: dict[str, list[str]] = {}

        for ws in profile.workstreams:
            score, ws_reasons = self._score_workstream(tab, ws)
            if top_rule and ws.id in top_rule.workstreams:
                score = min(1.0, score + top_rule.score_boost)
                ws_reasons.append(f"episodic memory {top_rule.rule_id}")
            scores[ws.id] = round(score, 3)
            reasons[ws.id] = ws_reasons

        ranked = sorted(scores.items(), key=lambda item: item[1], reverse=True)
        if not ranked:
            return TabRouteDecision(
                tab_id=tab.tab_id,
                url=tab.url,
                title=tab.title,
                confidence=0.0,
                requires_disambiguation=True,
                clarification_question="No workstreams configured in WorkspaceProfile.",
                close_policy=ClosePolicy.KEEP_OPEN,
            )

        best_ws_id, best_score = ranked[0]
        threshold = profile.disambiguation_threshold

        # Determine if human-in-the-loop disambiguation is needed
        if best_score < threshold:
            top_candidates = [ws_id for ws_id, _ in ranked[:3]]
            question = (
                f"Low routing confidence ({best_score:.2f}) for '{tab.title}' ({tab.domain}). "
                f"Which workstream(s) should handle this tab: {', '.join(top_candidates)}?"
            )
            return TabRouteDecision(
                tab_id=tab.tab_id,
                url=tab.url,
                title=tab.title,
                target_workstreams=[],
                confidence=best_score,
                workstream_scores=scores,
                requires_disambiguation=True,
                clarification_question=question,
                matched_memory_rule_id=top_rule.rule_id if top_rule else None,
                close_policy=ClosePolicy.KEEP_OPEN,
                rationale="Confidence below profile disambiguation_threshold; deferred to human.",
            )

        # Support multi-purpose tabs: include secondary workstreams within multi_route_delta
        # or explicitly paired in a learned episodic memory rule
        selected: list[str] = [best_ws_id]
        for ws_id, score in ranked[1:]:
            explicitly_memorized = top_rule is not None and ws_id in top_rule.workstreams
            within_delta = score >= threshold and (best_score - score) <= profile.multi_route_delta
            if explicitly_memorized or within_delta:
                selected.append(ws_id)

        close_policy = self._resolve_close_policy(tab, selected, profile)
        rationale_parts = [
            f"{ws_id} ({scores[ws_id]:.2f}: {', '.join(reasons[ws_id]) or 'lexical match'})"
            for ws_id in selected
        ]

        return TabRouteDecision(
            tab_id=tab.tab_id,
            url=tab.url,
            title=tab.title,
            target_workstreams=selected,
            confidence=best_score,
            workstream_scores=scores,
            requires_disambiguation=False,
            matched_memory_rule_id=top_rule.rule_id if top_rule else None,
            close_policy=close_policy,
            rationale="; ".join(rationale_parts),
        )

    @staticmethod
    def _score_workstream(tab: CapturedTab, ws: WorkstreamDefinition) -> tuple[float, list[str]]:
        score = 0.0
        matched_signals: list[str] = []
        tab_domain = tab.domain.lower()

        for hint_domain in ws.domain_hints:
            norm_hint = hint_domain.lower().removeprefix("www.")
            if tab_domain == norm_hint or tab_domain.endswith(f".{norm_hint}"):
                score += 0.42
                matched_signals.append(f"domain:{norm_hint}")
                break

        text = f"{tab.title} {tab.dom_excerpt} {tab.url}".lower()
        keyword_hits = 0
        for kw in ws.keyword_hints:
            pattern = r"\b" + re.escape(kw.lower()) + r"\b"
            if re.search(pattern, text) or kw.lower() in text:
                keyword_hits += 1
                if keyword_hits <= 3:
                    matched_signals.append(f"kw:{kw.lower()}")

        if keyword_hits:
            # Diminishing returns cap on keyword density
            score += min(0.58, 0.22 * keyword_hits)

        return min(1.0, score), matched_signals

    @staticmethod
    def _resolve_close_policy(
        tab: CapturedTab,
        selected_workstream_ids: list[str],
        profile: WorkspaceProfile,
    ) -> ClosePolicy:
        if tab.is_pinned:
            return ClosePolicy.KEEP_OPEN

        ws_by_id = {ws.id: ws for ws in profile.workstreams}
        policies = [
            ws_by_id[ws_id].default_close_policy
            for ws_id in selected_workstream_ids
            if ws_id in ws_by_id
        ]
        if ClosePolicy.KEEP_OPEN in policies:
            return ClosePolicy.KEEP_OPEN
        if ClosePolicy.REOPEN_NEXT_SESSION in policies:
            return ClosePolicy.REOPEN_NEXT_SESSION
        return ClosePolicy.CLOSE_AFTER_ACTION


def build_llm_classification_prompt(tab: CapturedTab, profile: WorkspaceProfile) -> str:
    """Build a structured prompt for live LLM providers targeting TabRouteDecision."""
    ws_descriptions = "\n".join(
        f"- {ws.id} ({ws.name}): {ws.description} [template={ws.template_type}]"
        for ws in profile.workstreams
    )
    return (
        f"Classify browser tab '{tab.title}' ({tab.url}) for persona {profile.persona_name}.\n"
        f"DOM Excerpt: {tab.dom_excerpt[:600]}\n"
        f"Available Workstreams:\n{ws_descriptions}\n"
        f"Disambiguation Threshold: {profile.disambiguation_threshold}\n"
        "Return JSON conforming strictly to TabRouteDecision."
    )
