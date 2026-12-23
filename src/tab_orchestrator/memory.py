"""Episodic routing memory store (JSONL-backed) for human-in-the-loop self-improvement."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from pathlib import Path

from tab_orchestrator.models import CapturedTab, EpisodicMemoryRule


class EpisodicMemoryStore:
    """Manages line-delimited JSON episodic routing rules learned from user feedback."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path
        self._rules: list[EpisodicMemoryRule] = []
        if self.path and self.path.exists():
            self.load()

    @property
    def rules(self) -> list[EpisodicMemoryRule]:
        return list(self._rules)

    def load(self) -> None:
        """Load rules from JSONL file if present."""
        self._rules.clear()
        if not self.path or not self.path.exists():
            return
        for raw_line in self.path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line:
                continue
            self._rules.append(EpisodicMemoryRule.model_validate_json(line))

    def save(self) -> None:
        """Persist rules deterministically to JSONL file."""
        if not self.path:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = "\n".join(rule.model_dump_json() for rule in self._rules)
        if payload:
            payload += "\n"
        self.path.write_text(payload, encoding="utf-8")

    def match(self, tab: CapturedTab) -> list[EpisodicMemoryRule]:
        """Return all episodic rules matching a tab's normalized domain and optional pattern."""
        haystack = f"{tab.url} {tab.title} {tab.dom_excerpt}".lower()
        tab_domain = tab.domain.lower()
        matched: list[EpisodicMemoryRule] = []
        for rule in self._rules:
            rule_domain = rule.domain.lower().removeprefix("www.")
            domain_ok = tab_domain == rule_domain or tab_domain.endswith(f".{rule_domain}")
            if not domain_ok:
                continue
            if rule.pattern and rule.pattern.lower() not in haystack:
                continue
            matched.append(rule)
        # Prefer pattern-specific rules over domain-only rules
        matched.sort(key=lambda r: (r.pattern is not None, r.confirmation_count), reverse=True)
        return matched

    def record_feedback(
        self,
        *,
        domain: str,
        workstreams: list[str],
        pattern: str | None = None,
        note: str = "",
        score_boost: float = 0.55,
    ) -> EpisodicMemoryRule:
        """Idempotently upsert a learned routing rule from user disambiguation feedback."""
        norm_domain = domain.lower().strip().removeprefix("www.")
        norm_pattern = pattern.strip() if pattern and pattern.strip() else None

        for existing in self._rules:
            same_domain = existing.domain.lower() == norm_domain
            same_pattern = (existing.pattern or "").lower() == (norm_pattern or "").lower()
            if same_domain and same_pattern:
                existing.workstreams = workstreams
                existing.confirmation_count += 1
                existing.score_boost = max(existing.score_boost, score_boost)
                if note:
                    existing.note = note
                existing.updated_at = datetime.now(UTC)
                self.save()
                return existing

        digest_key = f"{norm_domain}::{norm_pattern or '*'}"
        short_hash = hashlib.sha256(digest_key.encode("utf-8")).hexdigest()[:8]
        new_rule = EpisodicMemoryRule(
            rule_id=f"mem-{short_hash}",
            domain=norm_domain,
            pattern=norm_pattern,
            workstreams=workstreams,
            score_boost=score_boost,
            note=note,
        )
        self._rules.append(new_rule)
        self.save()
        return new_rule
