"""Command-line entry point."""

from __future__ import annotations

import argparse
import os
import re
import sys
from datetime import datetime
from pathlib import Path

from . import __version__
from .report import collect_report, write_report
from .trello import TrelloClient, TrelloError

DEFAULT_DONE_PATTERN = r"\b(done|complete|completed|closed|archive|archived)\b"
DEFAULT_REPORT_DIR = Path("reports")


def _default_report_output(generated_at: datetime) -> Path:
    return DEFAULT_REPORT_DIR / f"{generated_at:%Y-%m-%d}.html"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="light-assist",
        description="Small personal assistant commands.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    subparsers = parser.add_subparsers(dest="command")
    report = subparsers.add_parser(
        "report",
        help="export assigned Trello cards and mentions to HTML",
        description=(
            "Export an HTML report of unfinished cards assigned to you and recent "
            "Trello mention notifications."
        ),
    )
    report.add_argument(
        "-o",
        "--output",
        type=Path,
        default=None,
        help="HTML output path (default: reports/YYYY-MM-DD.html)",
    )
    report.add_argument(
        "--mentions-days",
        type=int,
        default=30,
        metavar="DAYS",
        help="include mentions from the last DAYS days (default: %(default)s)",
    )
    report.add_argument(
        "--mentions-read",
        choices=("all", "read", "unread"),
        default="all",
        help="filter mention notifications by read state (default: %(default)s)",
    )
    report.add_argument(
        "--mention-limit",
        type=int,
        default=100,
        metavar="N",
        help="maximum mention notifications to request (default: %(default)s)",
    )
    report.add_argument(
        "--done-list-pattern",
        default=DEFAULT_DONE_PATTERN,
        metavar="REGEX",
        help="case-insensitive regex identifying done lists",
    )
    report.add_argument(
        "--api-key",
        default=os.environ.get("TRELLO_API_KEY"),
        help="Trello API key (prefer TRELLO_API_KEY)",
    )
    report.add_argument(
        "--token",
        default=os.environ.get("TRELLO_TOKEN"),
        help="Trello token (prefer TRELLO_TOKEN)",
    )
    report.set_defaults(handler=_report)
    return parser


def _report(args: argparse.Namespace) -> int:
    if not args.api_key or not args.token:
        print(
            "error: set TRELLO_API_KEY and TRELLO_TOKEN (or pass --api-key and --token)",
            file=sys.stderr,
        )
        return 2
    if args.mentions_days < 1:
        print("error: --mentions-days must be at least 1", file=sys.stderr)
        return 2
    if not 1 <= args.mention_limit <= 1000:
        print("error: --mention-limit must be between 1 and 1000", file=sys.stderr)
        return 2
    try:
        re.compile(args.done_list_pattern)
    except re.error as exc:
        print(f"error: invalid --done-list-pattern: {exc}", file=sys.stderr)
        return 2

    client = TrelloClient(args.api_key, args.token)
    try:
        data = collect_report(
            client,
            done_list_pattern=args.done_list_pattern,
            mentions_days=args.mentions_days,
            mentions_read=args.mentions_read,
            mention_limit=args.mention_limit,
        )
        output = args.output or _default_report_output(data.generated_at)
        write_report(data, output)
    except (TrelloError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(
        f"Wrote {output} ({len(data.assigned)} unfinished assigned, "
        f"{len(data.mentions)} mentions)"
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not hasattr(args, "handler"):
        parser.print_help()
        return 0
    return args.handler(args)
