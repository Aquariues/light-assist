"""Collect Trello data and render a self-contained HTML report."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from html import escape
from itertools import groupby
from pathlib import Path
from typing import Any, TypeVar

from .trello import TrelloClient


@dataclass(frozen=True)
class CardItem:
    id: str
    name: str
    url: str
    board: str
    list_name: str
    due: str | None
    last_activity: str | None


@dataclass(frozen=True)
class MentionItem:
    id: str
    card: CardItem
    date: str | None
    author: str
    text: str
    unread: bool
    kind: str


@dataclass(frozen=True)
class ReportData:
    member_name: str
    username: str
    generated_at: datetime
    assigned: list[CardItem]
    mentions: list[MentionItem]


ReportItem = TypeVar("ReportItem")


def _card_item(
    card: dict[str, Any],
    boards: dict[str, str],
    lists: dict[str, str],
) -> CardItem:
    board = card.get("board") or {}
    card_list = card.get("list") or {}
    return CardItem(
        id=str(card.get("id", "")),
        name=str(card.get("name", "Untitled card")),
        url=str(card.get("url") or card.get("shortUrl") or "#"),
        board=str(board.get("name") or boards.get(card.get("idBoard"), "Unknown board")),
        list_name=str(
            card_list.get("name") or lists.get(card.get("idList"), "Unknown list")
        ),
        due=card.get("due"),
        last_activity=card.get("dateLastActivity"),
    )


def collect_report(
    client: TrelloClient,
    *,
    done_list_pattern: str,
    mentions_days: int,
    mentions_read: str,
    mention_limit: int,
) -> ReportData:
    member = client.member()
    board_rows = client.boards_with_lists()
    boards = {board["id"]: board.get("name", "Unknown board") for board in board_rows}
    lists = {
        item["id"]: item.get("name", "Unknown list")
        for board in board_rows
        for item in board.get("lists", [])
    }
    done_re = re.compile(done_list_pattern, re.IGNORECASE)

    assigned = []
    for card in client.assigned_cards():
        list_name = lists.get(card.get("idList"), "")
        if card.get("closed") or card.get("dueComplete") or done_re.search(list_name):
            continue
        assigned.append(_card_item(card, boards, lists))
    assigned.sort(
        key=lambda item: (
            item.board.casefold(),
            item.list_name.casefold(),
            item.due is None,
            item.due or "",
            item.name.casefold(),
        )
    )

    notifications = client.mention_notifications(
        days=mentions_days, read_filter=mentions_read, limit=mention_limit
    )
    card_cache: dict[str, dict[str, Any]] = {}
    mentions = []
    for notification in notifications:
        data = notification.get("data") or {}
        card_stub = data.get("card") or {}
        card_id = str(card_stub.get("id", ""))
        if not card_id:
            continue
        if card_id not in card_cache:
            card_cache[card_id] = client.card(card_id)
        creator = notification.get("memberCreator") or {}
        mentions.append(
            MentionItem(
                id=str(notification.get("id", "")),
                card=_card_item(card_cache[card_id], boards, lists),
                date=notification.get("date"),
                author=str(
                    creator.get("fullName")
                    or creator.get("username")
                    or "Unknown member"
                ),
                text=str(data.get("text") or ""),
                unread=bool(notification.get("unread")),
                kind=str(notification.get("type", "mention")),
            )
        )
    # Python's sort is stable: sort newest-first, then group alphabetically by
    # board and list while retaining date order within each group.
    mentions.sort(key=lambda item: item.date or "", reverse=True)
    mentions.sort(
        key=lambda item: (item.card.board.casefold(), item.card.list_name.casefold())
    )

    return ReportData(
        member_name=str(member.get("fullName") or member.get("username") or "Trello member"),
        username=str(member.get("username") or ""),
        generated_at=datetime.now(timezone.utc),
        assigned=assigned,
        mentions=mentions,
    )


def _date(value: str | None) -> str:
    if not value:
        return "—"
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed.strftime("%Y-%m-%d %H:%M UTC")
    except ValueError:
        return value


def _assigned_card(item: CardItem) -> str:
    return (
        f"""
        <article class="card">
          <h5><a href="{escape(item.url, quote=True)}">{escape(item.name)}</a></h5>
          <div class="facts"><span>Due: {_date(item.due)}</span>
          <span>Activity: {_date(item.last_activity)}</span></div>
        </article>"""
    )


def _mention_card(item: MentionItem) -> str:
    return (
        f"""
        <article class="card{' unread' if item.unread else ''}">
          {'<span class="badge">Unread</span>' if item.unread else ''}
          <h5><a href="{escape(item.card.url, quote=True)}">{escape(item.card.name)}</a></h5>
          <p>{escape(item.text) if item.text else '<em>Mentioned on this card</em>'}</p>
          <div class="facts"><span>By: {escape(item.author)}</span>
          <span>{_date(item.date)}</span></div>
        </article>"""
    )


def _grouped_cards(
    items: list[ReportItem],
    *,
    card_for: Callable[[ReportItem], CardItem],
    render_item: Callable[[ReportItem], str],
    prefix: str,
    empty_message: str,
    item_labels: tuple[str, str],
) -> str:
    if not items:
        return f'<div class="empty">{escape(empty_message)}</div>'

    board_groups = []
    grouped_boards = groupby(items, key=lambda item: card_for(item).board.casefold())
    for board_index, (_, board_iterator) in enumerate(grouped_boards):
        board_items = list(board_iterator)
        board_name = card_for(board_items[0]).board
        board_id = f"{prefix}-board-{board_index}"
        list_groups = []
        grouped_lists = groupby(
            board_items, key=lambda item: card_for(item).list_name.casefold()
        )
        for list_index, (_, list_iterator) in enumerate(grouped_lists):
            list_items = list(list_iterator)
            list_name = card_for(list_items[0]).list_name
            list_id = f"{board_id}-list-{list_index}"
            list_groups.append(
                f"""
          <div class="list-group" aria-labelledby="{list_id}">
            <div class="list-title">
              <h4 id="{list_id}">{escape(list_name)}</h4>
              <span class="group-count">{len(list_items)}</span>
            </div>
            <div class="grid">{''.join(render_item(item) for item in list_items)}</div>
          </div>"""
            )
        item_label = item_labels[0] if len(board_items) == 1 else item_labels[1]
        board_groups.append(
            f"""
        <section class="board-group" aria-labelledby="{board_id}">
          <div class="board-title">
            <h3 id="{board_id}">{escape(board_name)}</h3>
            <span class="group-count">{len(board_items)} {item_label}</span>
          </div>
          {''.join(list_groups)}
        </section>"""
        )
    return f'<div class="groups">{"".join(board_groups)}</div>'


def _assigned_cards(items: list[CardItem]) -> str:
    return _grouped_cards(
        items,
        card_for=lambda item: item,
        render_item=_assigned_card,
        prefix="assigned",
        empty_message="No unfinished assigned cards found.",
        item_labels=("card", "cards"),
    )


def _mention_cards(items: list[MentionItem]) -> str:
    return _grouped_cards(
        items,
        card_for=lambda item: item.card,
        render_item=_mention_card,
        prefix="mentions",
        empty_message="No mentions found in this period.",
        item_labels=("mention", "mentions"),
    )


def render_html(data: ReportData) -> str:
    generated = data.generated_at.strftime("%Y-%m-%d %H:%M UTC")
    identity = f"@{data.username}" if data.username else data.member_name
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>Trello report for {escape(identity)}</title>
  <style>
    :root {{ color-scheme:light dark; --bg:#effaff; --panel:#ffffff;
      --text:#082f49; --muted:#4a6778; --accent:#0284c7; --accent-cyan:#06b6d4;
      --accent-strong:#0369a1; --border:#bae6fd; --unread:#e0f2fe; --wash:#cffafe;
      --shadow:0 12px 32px rgba(2,132,199,.1); }}
    @media (prefers-color-scheme:dark) {{ :root {{ --bg:#061722; --panel:#0b2533;
      --text:#e0f2fe; --muted:#93b7ca; --accent:#38bdf8; --accent-cyan:#22d3ee;
      --accent-strong:#7dd3fc; --border:#164e63; --unread:#0c3548; --wash:#083344;
      --shadow:0 16px 38px rgba(0,0,0,.25); }} }}
    * {{ box-sizing:border-box }} body {{ margin:0; color:var(--text);
      background:radial-gradient(circle at 10% 0,var(--wash),transparent 34rem),var(--bg);
      font:15px/1.5 system-ui,-apple-system,sans-serif }} main {{ max-width:1100px;
      margin:auto; padding:48px 20px 80px }} header {{ position:relative; overflow:hidden;
      margin-bottom:36px; padding:28px; border:1px solid var(--border); border-radius:20px;
      background:linear-gradient(135deg,var(--panel),var(--unread)); box-shadow:var(--shadow) }}
    header::after {{ content:""; position:absolute; width:180px; height:180px; right:-60px;
      top:-90px; border:28px solid var(--accent-cyan); border-radius:50%; opacity:.14 }}
    h1 {{ position:relative; margin:0 0 6px; font-size:clamp(30px,5vw,46px);
      letter-spacing:-.035em }} h2 {{ margin:0 0 16px; font-size:21px }}
    h3,h4,h5 {{ line-height:1.35 }} h3 {{ margin:0; font-size:20px }}
    h4 {{ margin:0; color:var(--accent-strong); font-size:13px; text-transform:uppercase;
      letter-spacing:.055em }} h5 {{ margin:2px 0 12px; font-size:17px }}
    a {{ color:var(--accent); text-decoration:none }} a:hover {{ color:var(--accent-strong);
      text-decoration:underline }} a:focus-visible {{ outline:3px solid var(--accent);
      outline-offset:3px; border-radius:3px }} .sub,.meta,.facts {{ color:var(--muted) }}
    .summary {{ position:relative; display:flex; flex-wrap:wrap; gap:12px; margin-top:24px }}
    .count {{ min-width:128px; padding:13px 17px; border:1px solid var(--border);
      border-top:3px solid var(--accent); border-radius:12px; background:var(--panel) }}
    .count strong {{ display:block; color:var(--accent-strong); font-size:24px;
      line-height:1.15 }} main>section {{ margin-top:38px }} .groups {{ display:grid;
      gap:22px }} .board-group {{ margin:0; padding:20px; border:1px solid var(--border);
      border-left:4px solid var(--accent); border-radius:16px;
      background:linear-gradient(135deg,var(--panel),var(--unread)) }}
    .board-title,.list-title {{ display:flex; align-items:center;
      justify-content:space-between; gap:12px }} .board-title {{ margin-bottom:17px }}
    .list-title {{ margin-bottom:10px }} .list-group+.list-group {{ margin-top:20px;
      padding-top:18px; border-top:1px solid var(--border) }} .group-count {{
      flex:none; padding:2px 9px; border:1px solid var(--border); border-radius:999px;
      color:var(--muted); background:var(--panel); font-size:11px; font-weight:700 }}
    .grid {{ display:grid;
      grid-template-columns:repeat(auto-fit,minmax(min(100%,320px),1fr)); gap:14px }}
    .card,.empty {{ background:var(--panel); border:1px solid var(--border);
      border-radius:14px; padding:17px; overflow-wrap:anywhere; box-shadow:var(--shadow) }}
    .card {{ transition:transform .16s ease,border-color .16s ease }}
    .card:hover {{ transform:translateY(-2px); border-color:var(--accent) }}
    .card.unread {{ background:var(--unread); border-color:var(--accent) }}
    .facts {{ display:flex; flex-wrap:wrap; justify-content:space-between; gap:8px;
      color:var(--muted); font-size:13px }}
    .badge {{ float:right; border:1px solid var(--accent); border-radius:999px;
      padding:1px 8px; color:var(--accent-strong); background:var(--panel); font-size:10px }}
    p {{ margin:6px 0 12px }} @media (prefers-reduced-motion:reduce) {{
      .card {{ transition:none }} .card:hover {{ transform:none }} }}
  </style>
</head>
<body><main>
  <header>
    <div class="sub">Personal Trello overview</div>
    <h1>{escape(data.member_name)}</h1>
    <div class="sub">{escape(identity)} · Generated {generated}</div>
    <div class="summary">
      <div class="count"><strong>{len(data.assigned)}</strong>Not done</div>
      <div class="count"><strong>{len(data.mentions)}</strong>Mentions</div>
    </div>
  </header>
  <section><h2>Assigned to me · not done</h2>
    <div class="grid">{_assigned_cards(data.assigned)}</div>
  </section>
  <section><h2>Mentioned me</h2>
    <div class="grid">{_mention_cards(data.mentions)}</div>
  </section>
</main></body></html>
"""


def write_report(data: ReportData, output: Path) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(render_html(data), encoding="utf-8")
