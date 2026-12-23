"""Pydantic v2 data contracts for tab capture, routing, episodic memory, and closeout manifests."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any
from urllib.parse import urlparse

from pydantic import BaseModel, Field, model_validator


class TemplateType(StrEnum):
    """Supported downstream action artifact formats."""

    EXECUTION_BRIEF = "execution_brief"
    DIGEST_SNIPPET = "digest_snippet"
    BACKLOG_SPEC = "backlog_spec"
    MARKET_RADAR_NOTE = "market_radar_note"


class ClosePolicy(StrEnum):
    """Tab lifecycle disposition at session closeout."""

    CLOSE_AFTER_ACTION = "close_after_action"
    REOPEN_NEXT_SESSION = "reopen_next_session"
    KEEP_OPEN = "keep_open"


class CapturedTab(BaseModel):
    """Single browser tab snapshot exported by the capture layer."""

    tab_id: str = Field(..., description="Unique tab identifier within the captured session.")
    window_id: int = Field(default=1, description="Browser window identifier.")
    url: str = Field(..., description="Full URL of the open browser tab.")
    domain: str = Field(default="", description="Normalized hostname extracted from URL.")
    title: str = Field(..., description="Document title of the open tab.")
    dom_excerpt: str = Field(
        default="",
        description="Readable text excerpt or selected passage extracted from the page DOM.",
    )
    is_pinned: bool = Field(default=False, description="Whether the tab is pinned in the browser.")
    is_ephemeral: bool = Field(
        default=False,
        description="True for authenticated feeds or expiring views requiring screenshot archival.",
    )
    screenshot_path: str | None = Field(
        default=None,
        description="Optional relative path to an archived visible-tab screenshot.",
    )
    captured_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    @model_validator(mode="after")
    def populate_domain(self) -> CapturedTab:
        if not self.domain:
            parsed = urlparse(self.url)
            host = (parsed.hostname or "").lower()
            self.domain = host.removeprefix("www.")
        return self


class CapturedSession(BaseModel):
    """Batch of open browser tabs captured during a closeout run."""

    session_id: str
    browser: str = "chrome"
    captured_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    tabs: list[CapturedTab]


class WorkstreamDefinition(BaseModel):
    """User-defined project or operational context and its downstream action contract."""

    id: str = Field(..., description="Kebab-case workstream slug.")
    name: str = Field(..., description="Human-readable workstream label.")
    description: str = Field(..., description="Intent criteria used by the classifier.")
    template_type: TemplateType
    output_sink: str = Field(
        ...,
        description="Relative target path or sink identifier for synthesized artifacts.",
    )
    default_section: str | None = Field(
        default=None,
        description="Optional section bucket (e.g., Signals, Deep Dives, Tooling).",
    )
    domain_hints: list[str] = Field(default_factory=list)
    keyword_hints: list[str] = Field(default_factory=list)
    default_close_policy: ClosePolicy = ClosePolicy.CLOSE_AFTER_ACTION


class WorkspaceProfile(BaseModel):
    """Top-level configuration elicited by the Onboarding Interviewer sub-agent."""

    profile_id: str
    persona_name: str
    organization: str
    disambiguation_threshold: float = Field(default=0.45, ge=0.0, le=1.0)
    multi_route_delta: float = Field(
        default=0.12,
        ge=0.0,
        le=1.0,
        description="Max score gap between top workstreams to trigger multi-purpose fan-out.",
    )
    ephemeral_domains: list[str] = Field(default_factory=list)
    workstreams: list[WorkstreamDefinition]


class EpisodicMemoryRule(BaseModel):
    """Learned routing rule distilled from human-in-the-loop disambiguation."""

    rule_id: str
    domain: str = Field(..., description="Normalized domain matched against CapturedTab.domain.")
    pattern: str | None = Field(
        default=None,
        description="Optional case-insensitive substring matched against URL, title, or excerpt.",
    )
    workstreams: list[str] = Field(
        ...,
        min_length=1,
        description="Target workstream ID(s) confirmed by the user.",
    )
    score_boost: float = Field(default=0.55, ge=0.1, le=1.0)
    confirmation_count: int = Field(default=1, ge=1)
    note: str = Field(default="")
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class TabRouteDecision(BaseModel):
    """Routing verdict produced by the Context Classifier sub-agent."""

    tab_id: str
    url: str
    title: str
    target_workstreams: list[str] = Field(default_factory=list)
    confidence: float = Field(..., ge=0.0, le=1.0)
    workstream_scores: dict[str, float] = Field(default_factory=dict)
    requires_disambiguation: bool = False
    clarification_question: str | None = None
    matched_memory_rule_id: str | None = None
    close_policy: ClosePolicy = ClosePolicy.CLOSE_AFTER_ACTION
    rationale: str = ""


class SynthesizedActionArtifact(BaseModel):
    """Concrete downstream output built by the Action Synthesizer sub-agent."""

    artifact_id: str
    tab_id: str
    workstream_id: str
    template_type: TemplateType
    output_sink: str
    headline: str
    markdown_body: str
    structured_payload: dict[str, Any] = Field(default_factory=dict)
    screenshot_ref: str | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class DisambiguationPrompt(BaseModel):
    """Pending human-in-the-loop clarification item for low-confidence tabs."""

    tab_id: str
    url: str
    title: str
    candidate_workstreams: list[str]
    top_confidence: float
    question: str


class ReopenEntry(BaseModel):
    """Tab scheduled for automatic restoration on the next work session."""

    tab_id: str
    url: str
    title: str
    reason: str


class CloseoutManifest(BaseModel):
    """Complete audit and state manifest emitted at the end of an orchestration run."""

    session_id: str
    profile_id: str
    processed_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    total_tabs: int
    routed_tabs_count: int
    multi_purpose_tabs_count: int
    disambiguation_required_count: int
    closed_tab_ids: list[str]
    kept_open_tab_ids: list[str]
    reopen_next_session: list[ReopenEntry]
    disambiguation_queue: list[DisambiguationPrompt]
    decisions: list[TabRouteDecision]
    artifacts: list[SynthesizedActionArtifact]
