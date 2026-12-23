"""CLI for running tab closeout sessions, teaching episodic memory, and exporting schemas."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from rich.console import Console
from rich.table import Table

from tab_orchestrator.memory import EpisodicMemoryStore
from tab_orchestrator.models import CloseoutManifest, TabRouteDecision, WorkspaceProfile
from tab_orchestrator.orchestrator import TabActionOrchestrator


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="tab-orchestrator",
        description="Route open browser tabs into workflow actions with episodic memory.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    run_cmd = sub.add_parser("run", help="Execute a browser tab closeout orchestration run.")
    run_cmd.add_argument(
        "--profile", type=Path, required=True, help="Path to WorkspaceProfile YAML."
    )
    run_cmd.add_argument(
        "--session", type=Path, required=True, help="Path to CapturedSession JSON."
    )
    run_cmd.add_argument(
        "--memory",
        type=Path,
        default=None,
        help="Optional path to episodic_memory.jsonl.",
    )
    run_cmd.add_argument(
        "--output-dir",
        type=Path,
        required=True,
        help="Directory where synthesized artifacts and manifests will be written.",
    )

    teach_cmd = sub.add_parser(
        "teach",
        help="Record a human-in-the-loop routing rule into episodic memory.",
    )
    teach_cmd.add_argument(
        "--memory", type=Path, required=True, help="Path to episodic_memory.jsonl."
    )
    teach_cmd.add_argument("--domain", required=True, help="Domain to match (e.g., github.com).")
    teach_cmd.add_argument(
        "--pattern",
        default=None,
        help="Optional substring pattern to match against URL, title, or DOM excerpt.",
    )
    teach_cmd.add_argument(
        "--workstreams",
        required=True,
        help="Comma-separated workstream ID(s) to route matching tabs into.",
    )
    teach_cmd.add_argument("--note", default="", help="Optional rationale for the learned rule.")

    schema_cmd = sub.add_parser("inspect-schema", help="Print JSON Schema for core contracts.")
    schema_cmd.add_argument(
        "--model",
        choices=["profile", "decision", "manifest"],
        default="manifest",
    )

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    console = Console()

    if args.command == "run":
        profile = TabActionOrchestrator.load_profile(args.profile)
        session = TabActionOrchestrator.load_session(args.session)
        memory = EpisodicMemoryStore(args.memory)
        orchestrator = TabActionOrchestrator(profile=profile, memory=memory)

        manifest = orchestrator.run_session(session)
        written = orchestrator.write_outputs(manifest, args.output_dir)

        table = Table(title=f"Closeout Session: {manifest.session_id} ({profile.persona_name})")
        table.add_column("Tab ID", style="cyan", no_wrap=True)
        table.add_column("Domain", style="magenta")
        table.add_column("Workstream(s)", style="green")
        table.add_column("Conf", justify="right")
        table.add_column("Disposition", style="yellow")

        for dec in manifest.decisions:
            domain = next((t.domain for t in session.tabs if t.tab_id == dec.tab_id), "")
            ws_label = (
                ", ".join(dec.target_workstreams)
                if not dec.requires_disambiguation
                else "[bold red]DISAMBIGUATE[/bold red]"
            )
            table.add_row(
                dec.tab_id,
                domain,
                ws_label,
                f"{dec.confidence:.2f}",
                dec.close_policy.value,
            )

        console.print(table)
        console.print(
            f"[bold]Summary:[/bold] {manifest.routed_tabs_count}/{manifest.total_tabs} routed "
            f"({manifest.multi_purpose_tabs_count} multi-purpose), "
            f"{manifest.disambiguation_required_count} queued for human disambiguation, "
            f"{len(manifest.artifacts)} artifacts written to [cyan]{args.output_dir}[/cyan]."
        )
        for rel_name in sorted(written):
            console.print(f"  • {rel_name}")
        return 0

    if args.command == "teach":
        memory = EpisodicMemoryStore(args.memory)
        ws_list = [w.strip() for w in args.workstreams.split(",") if w.strip()]
        rule = memory.record_feedback(
            domain=args.domain,
            pattern=args.pattern,
            workstreams=ws_list,
            note=args.note,
        )
        console.print(
            f"[green]Recorded episodic rule[/green] [bold]{rule.rule_id}[/bold] "
            f"({rule.domain}, pattern={rule.pattern!r}) -> {rule.workstreams} "
            f"(confirmations={rule.confirmation_count})"
        )
        return 0

    model_map = {
        "profile": WorkspaceProfile,
        "decision": TabRouteDecision,
        "manifest": CloseoutManifest,
    }
    schema = model_map[args.model].model_json_schema()
    print(json.dumps(schema, indent=2))
    return 0
