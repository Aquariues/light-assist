"""Collect Trello data and render a self-contained HTML report."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timezone
from html import escape
from pathlib import Path
from typing import Any

from .trello import TrelloClient


@dataclass(frozen=True)
class LabelItem:
    name: str
    color: str


@dataclass(frozen=True)
class CardItem:
    id: str
    name: str
    url: str
    board: str
    list_name: str
    due: str | None
    last_activity: str | None
    labels: tuple[LabelItem, ...] = ()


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


def _card_item(
    card: dict[str, Any],
    boards: dict[str, str],
    lists: dict[str, str],
) -> CardItem:
    board = card.get("board") or {}
    card_list = card.get("list") or {}
    labels = tuple(
        LabelItem(
            name=str(label.get("name") or label.get("color") or "Label"),
            color=str(label.get("color") or ""),
        )
        for label in (card.get("labels") or [])
        if isinstance(label, dict)
    )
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
        labels=labels,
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


def _filter_values(values: list[str]) -> list[str]:
    unique: dict[str, str] = {}
    for value in values:
        unique.setdefault(value.casefold(), value)
    return sorted(unique.values(), key=str.casefold)


def _checkbox_options(values: list[str], prefix: str, kind: str) -> str:
    return "".join(
        f"""
            <label class="multi-option" for="{prefix}-{kind}-{index}">
              <input id="{prefix}-{kind}-{index}" type="checkbox"
                value="{escape(value, quote=True)}">
              <span>{escape(value)}</span>
            </label>"""
        for index, value in enumerate(_filter_values(values))
    )


def _filter_controls(
    prefix: str,
    boards: list[str],
    lists: list[str],
    total: int,
    item_label: str,
    date_label: str,
) -> str:
    return f"""
      <div class="filters" aria-label="{escape(item_label.title())} filters">
        <label class="search-field" for="{prefix}-search">Search task name
          <input id="{prefix}-search" data-role="search" type="search"
            placeholder="Type a task name…" autocomplete="off">
        </label>
        <div class="filter-field">
          <span class="filter-label" id="{prefix}-board-label">Board</span>
          <div class="multi-filter" data-role="board" data-all-label="All boards"
            data-singular="board" data-plural="boards">
            <button class="multi-trigger" data-role="multi-trigger" type="button"
              aria-expanded="false" aria-controls="{prefix}-board-menu"
              aria-labelledby="{prefix}-board-label {prefix}-board-text">
              <span id="{prefix}-board-text" data-role="multi-text">All boards</span>
              <span class="chevron" aria-hidden="true">▾</span>
            </button>
            <div class="multi-menu" id="{prefix}-board-menu" data-role="multi-menu"
              role="group" aria-labelledby="{prefix}-board-label" hidden>
              {_checkbox_options(boards, prefix, "board")}
            </div>
          </div>
        </div>
        <div class="filter-field">
          <span class="filter-label" id="{prefix}-list-label">List</span>
          <div class="multi-filter" data-role="list" data-all-label="All lists"
            data-singular="list" data-plural="lists">
            <button class="multi-trigger" data-role="multi-trigger" type="button"
              aria-expanded="false" aria-controls="{prefix}-list-menu"
              aria-labelledby="{prefix}-list-label {prefix}-list-text">
              <span id="{prefix}-list-text" data-role="multi-text">All lists</span>
              <span class="chevron" aria-hidden="true">▾</span>
            </button>
            <div class="multi-menu" id="{prefix}-list-menu" data-role="multi-menu"
              role="group" aria-labelledby="{prefix}-list-label" hidden>
              {_checkbox_options(lists, prefix, "list")}
            </div>
          </div>
        </div>
        <label class="date-field" for="{prefix}-date-range">{escape(date_label)}
          <select id="{prefix}-date-range" data-role="date-range">
            <option value="">All dates</option>
            <option value="3">Last 3 days</option>
            <option value="7">Last 7 days</option>
            <option value="30">Last 30 days</option>
          </select>
        </label>
        <button class="reset" data-role="reset" type="button">Reset</button>
        <output data-role="count">{total} of {total} {escape(item_label)}</output>
      </div>"""


LABEL_COLORS = {
    "black",
    "blue",
    "green",
    "lime",
    "orange",
    "pink",
    "purple",
    "red",
    "sky",
    "yellow",
}


def _labels_html(labels: tuple[LabelItem, ...]) -> str:
    if not labels:
        return '<span class="no-label">—</span>'
    rendered = []
    for label in labels:
        base_color = label.color.casefold().partition("_")[0]
        color_class = base_color if base_color in LABEL_COLORS else "default"
        rendered.append(
            f'<span class="trello-label label-{color_class}">{escape(label.name)}</span>'
        )
    return f'<div class="labels">{"".join(rendered)}</div>'


def _labels_sort_value(labels: tuple[LabelItem, ...]) -> str:
    return ", ".join(label.name for label in labels)


def _assigned_table(items: list[CardItem]) -> str:
    if not items:
        return '<div class="empty">No unfinished assigned cards found.</div>'

    rows = []
    previous_group: tuple[str, str] | None = None
    for item in items:
        group = (item.board.casefold(), item.list_name.casefold())
        row_class = ' class="group-start"' if group != previous_group else ""
        previous_group = group
        rows.append(
            f"""
            <tr{row_class} data-board="{escape(item.board, quote=True)}"
              data-list="{escape(item.list_name, quote=True)}"
              data-task="{escape(item.name, quote=True)}"
              data-date="{escape(item.last_activity or '', quote=True)}">
              <td data-sort-value="{escape(item.board, quote=True)}">{escape(item.board)}</td>
              <td data-sort-value="{escape(item.list_name, quote=True)}">{escape(item.list_name)}</td>
              <td class="task" data-sort-value="{escape(item.name, quote=True)}">
                <a href="{escape(item.url, quote=True)}" target="_blank"
                  rel="noopener noreferrer">{escape(item.name)}</a>
              </td>
              <td data-sort-value="{escape(_labels_sort_value(item.labels), quote=True)}">
                {_labels_html(item.labels)}
              </td>
              <td data-sort-value="{escape(item.due or '', quote=True)}">{_date(item.due)}</td>
              <td data-sort-value="{escape(item.last_activity or '', quote=True)}">
                {_date(item.last_activity)}
              </td>
            </tr>"""
        )
    controls = _filter_controls(
        "assigned",
        [item.board for item in items],
        [item.list_name for item in items],
        len(items),
        "tasks",
        "Last activity",
    )
    return f"""
    <div class="table-card" data-table="assigned" data-item-label="tasks">
      {controls}
      <div class="table-scroll">
        <table>
          <thead><tr>
            <th scope="col"><button data-sort-column="0" type="button">Board</button></th>
            <th scope="col"><button data-sort-column="1" type="button">List</button></th>
            <th scope="col"><button data-sort-column="2" type="button">Task</button></th>
            <th scope="col"><button data-sort-column="3" type="button">Labels</button></th>
            <th scope="col"><button data-sort-column="4" type="button">Due</button></th>
            <th scope="col"><button data-sort-column="5" type="button">Last activity</button></th>
          </tr></thead>
          <tbody>{''.join(rows)}</tbody>
        </table>
      </div>
    </div>"""


def _mention_table(items: list[MentionItem]) -> str:
    if not items:
        return '<div class="empty">No mentions found in this period.</div>'

    rows = []
    previous_group: tuple[str, str] | None = None
    for item in items:
        card = item.card
        group = (card.board.casefold(), card.list_name.casefold())
        row_class = ' class="group-start"' if group != previous_group else ""
        previous_group = group
        status = (
            '<span class="badge badge-unread">Unread</span>'
            if item.unread
            else '<span class="badge badge-read">Read</span>'
        )
        rows.append(
            f"""
            <tr{row_class} data-board="{escape(card.board, quote=True)}"
              data-list="{escape(card.list_name, quote=True)}"
              data-task="{escape(card.name, quote=True)}"
              data-date="{escape(item.date or '', quote=True)}">
              <td data-sort-value="{escape(card.board, quote=True)}">{escape(card.board)}</td>
              <td data-sort-value="{escape(card.list_name, quote=True)}">{escape(card.list_name)}</td>
              <td class="task" data-sort-value="{escape(card.name, quote=True)}">
                <a href="{escape(card.url, quote=True)}" target="_blank"
                  rel="noopener noreferrer">{escape(card.name)}</a>
              </td>
              <td data-sort-value="{escape(_labels_sort_value(card.labels), quote=True)}">
                {_labels_html(card.labels)}
              </td>
              <td class="mention">{escape(item.text) if item.text else '<em>Mentioned on this card</em>'}</td>
              <td data-sort-value="{escape(item.author, quote=True)}">{escape(item.author)}</td>
              <td data-sort-value="{escape(item.date or '', quote=True)}">{_date(item.date)}</td>
              <td data-sort-value="{'Unread' if item.unread else 'Read'}">{status}</td>
            </tr>"""
        )
    controls = _filter_controls(
        "mentions",
        [item.card.board for item in items],
        [item.card.list_name for item in items],
        len(items),
        "mentions",
        "Mention date",
    )
    return f"""
    <div class="table-card" data-table="mentions" data-item-label="mentions">
      {controls}
      <div class="table-scroll">
        <table>
          <thead><tr>
            <th scope="col"><button data-sort-column="0" type="button">Board</button></th>
            <th scope="col"><button data-sort-column="1" type="button">List</button></th>
            <th scope="col"><button data-sort-column="2" type="button">Task</button></th>
            <th scope="col"><button data-sort-column="3" type="button">Labels</button></th>
            <th scope="col"><button data-sort-column="4" type="button">Mention</button></th>
            <th scope="col"><button data-sort-column="5" type="button">By</button></th>
            <th scope="col"><button data-sort-column="6" type="button">Date</button></th>
            <th scope="col"><button data-sort-column="7" type="button">Status</button></th>
          </tr></thead>
          <tbody>{''.join(rows)}</tbody>
        </table>
      </div>
    </div>"""


REPORT_STYLES = """
    :root {
      color-scheme:light dark; --bg:#e8f4fc; --card:#ffffff; --text:#0c2340;
      --muted:#4a6fa5; --border:#b8d4f0; --accent:#0077b6;
      --accent-light:#00b4d8; --thead:#0077b6; --zebra:#f0f8ff;
      --callout:#caf0f8; --hover:#e3f2fd; --shadow:0 2px 8px rgba(0,119,182,.08);
    }
    @media (prefers-color-scheme:dark) {
      :root {
        --bg:#071a2b; --card:#0c263d; --text:#e7f6ff; --muted:#9fc5e8;
        --border:#234d70; --accent:#48cae4; --accent-light:#00b4d8;
        --thead:#075985; --zebra:#102f49; --callout:#0c3b55;
        --hover:#164563; --shadow:0 4px 16px rgba(0,0,0,.25);
      }
    }
    * { box-sizing:border-box }
    body {
      margin:0; padding:2rem 1.5rem 3rem; color:var(--text);
      background:linear-gradient(160deg,var(--bg) 0%,var(--card) 45%,var(--callout) 100%);
      font:15px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Helvetica,Arial,sans-serif;
    }
    main { max-width:1400px; margin:0 auto }
    h1 { margin:0 0 .5rem; color:var(--accent); font-size:1.75rem }
    h2 { margin:2rem 0 .75rem; color:var(--accent); font-size:1.2rem }
    a { color:var(--accent); text-decoration:none }
    a:hover { text-decoration:underline }
    a:focus-visible,button:focus-visible,input:focus-visible,select:focus-visible {
      outline:3px solid var(--accent-light); outline-offset:2px;
    }
    .meta { margin-bottom:1rem; color:var(--muted) }
    .meta strong { color:var(--text) }
    .callout {
      margin:1rem 0; padding:.75rem 1rem; border:1px solid var(--border);
      border-left:4px solid var(--accent-light); border-radius:8px;
      background:var(--callout);
    }
    .summary-grid {
      display:grid; grid-template-columns:repeat(auto-fit,minmax(180px,1fr));
      gap:.75rem; margin-top:1rem;
    }
    .stat {
      padding:.75rem 1rem; border:1px solid var(--border); border-radius:8px;
      background:var(--zebra);
    }
    .stat-label { margin-bottom:.2rem; color:var(--muted); font-size:.8rem }
    .stat-value { color:var(--accent); font-size:1.35rem; font-weight:700 }
    .table-card,.empty {
      margin:1rem 0; padding:1rem; border:1px solid var(--border);
      border-radius:10px; background:var(--card); box-shadow:var(--shadow);
    }
    .filters {
      display:grid; grid-template-columns:minmax(240px,2fr) minmax(150px,1fr)
        minmax(150px,1fr) minmax(145px,1fr) auto auto;
      align-items:end; gap:.75rem; margin-bottom:1rem;
    }
    .filters>.search-field,.filters>.date-field,.filter-label {
      color:var(--muted); font-size:.8rem; font-weight:600;
    }
    .filters input[type="search"],.filters select,.filters button {
      width:100%; min-height:40px; margin-top:.25rem; padding:.5rem .65rem;
      border:1px solid var(--border); border-radius:7px; color:var(--text);
      background:var(--card); font:inherit;
    }
    .multi-filter { position:relative; margin-top:.25rem }
    .filters .multi-trigger {
      display:flex; align-items:center; justify-content:space-between; gap:.5rem;
      margin-top:0; text-align:left; cursor:pointer;
    }
    .multi-trigger[aria-expanded="true"] { border-color:var(--accent) }
    .chevron { color:var(--muted); transition:transform .15s ease }
    .multi-trigger[aria-expanded="true"] .chevron { transform:rotate(180deg) }
    .multi-menu {
      position:absolute; z-index:20; top:calc(100% + .3rem); left:0;
      width:max(100%,230px); max-height:260px; padding:.35rem;
      overflow-y:auto; border:1px solid var(--border); border-radius:8px;
      background:var(--card); box-shadow:0 10px 28px rgba(12,35,64,.18);
    }
    .multi-menu[hidden] { display:none }
    .multi-option {
      display:flex; align-items:center; gap:.55rem; padding:.45rem .5rem;
      border-radius:5px; color:var(--text); font-size:.86rem; font-weight:400;
      cursor:pointer;
    }
    .multi-option:hover { background:var(--hover) }
    .multi-option input { width:1rem; height:1rem; margin:0; accent-color:var(--accent) }
    .filters .reset {
      width:auto; color:#fff; border-color:var(--accent); background:var(--accent);
      cursor:pointer;
    }
    .filters output { align-self:center; color:var(--muted); font-size:.85rem; white-space:nowrap }
    .table-scroll { overflow-x:auto }
    table { width:100%; min-width:820px; border-collapse:collapse; font-size:.92rem }
    thead th {
      position:sticky; top:0; padding:0; color:#fff; background:var(--thead);
      text-align:left; white-space:nowrap;
    }
    thead button {
      width:100%; padding:.65rem .75rem; border:0; color:inherit; background:transparent;
      font:inherit; font-weight:600; text-align:left; cursor:pointer;
    }
    thead button:hover { background:rgba(255,255,255,.12) }
    thead th[aria-sort="ascending"] button::after { content:" ▲"; font-size:.7rem }
    thead th[aria-sort="descending"] button::after { content:" ▼"; font-size:.7rem }
    tbody td {
      padding:.55rem .75rem; border-bottom:1px solid var(--border); vertical-align:top;
    }
    tbody tr:nth-child(even) { background:var(--zebra) }
    tbody tr:hover { background:var(--hover) }
    tbody tr.group-start td { border-top:2px solid var(--accent-light) }
    tbody tr[hidden] { display:none }
    td.task { min-width:240px; font-weight:600 }
    td.mention { min-width:260px; max-width:480px; overflow-wrap:anywhere }
    .badge {
      display:inline-block; padding:.15rem .55rem; border-radius:999px;
      color:#fff; font-size:.78rem; font-weight:600;
    }
    .badge-unread { background:var(--accent) }
    .badge-read { color:var(--text); background:var(--border) }
    .labels { display:flex; flex-wrap:wrap; gap:.3rem; min-width:130px }
    .trello-label {
      display:inline-block; max-width:180px; padding:.16rem .5rem; border-radius:4px;
      color:#fff; font-size:.76rem; font-weight:700; line-height:1.35;
      overflow:hidden; text-overflow:ellipsis; white-space:nowrap;
    }
    .label-yellow { color:#172b4d; background:#f5cd47 }
    .label-purple { background:#9f8fef }
    .label-blue { background:#579dff }
    .label-red { background:#f87168 }
    .label-green { color:#172b4d; background:#4bce97 }
    .label-orange { color:#172b4d; background:#fea362 }
    .label-black,.label-default { background:#626f86 }
    .label-sky { color:#172b4d; background:#6cc3e0 }
    .label-pink { background:#e774bb }
    .label-lime { color:#172b4d; background:#94c748 }
    .no-label { color:var(--muted) }
    @media (max-width:900px) {
      .filters { grid-template-columns:1fr 1fr }
      .search-field,.filters output { grid-column:1/-1 }
    }
    @media (max-width:560px) {
      body { padding:1.25rem .75rem 2rem }
      .filters { grid-template-columns:1fr }
      .search-field,.filters output { grid-column:auto }
      .filters .reset { width:100% }
    }
    @media (prefers-reduced-motion:reduce) { * { scroll-behavior:auto!important } }
"""


TABLE_SCRIPT = """
<script>
document.querySelectorAll("[data-table]").forEach((panel) => {
  const table = panel.querySelector("table");
  const tbody = table.querySelector("tbody");
  const rows = Array.from(tbody.querySelectorAll("tr"));
  const search = panel.querySelector('[data-role="search"]');
  const board = panel.querySelector('[data-role="board"]');
  const list = panel.querySelector('[data-role="list"]');
  const dateRange = panel.querySelector('[data-role="date-range"]');
  const reset = panel.querySelector('[data-role="reset"]');
  const count = panel.querySelector('[data-role="count"]');
  const label = panel.dataset.itemLabel;

  const selectedValues = (control) =>
    new Set(
      Array.from(
        control.querySelectorAll('input[type="checkbox"]:checked'),
        (input) => input.value,
      ),
    );

  const setupMultiFilter = (control) => {
    const trigger = control.querySelector('[data-role="multi-trigger"]');
    const menu = control.querySelector('[data-role="multi-menu"]');
    const text = control.querySelector('[data-role="multi-text"]');
    const checkboxes = Array.from(control.querySelectorAll('input[type="checkbox"]'));

    const updateText = () => {
      const checked = checkboxes.filter((checkbox) => checkbox.checked);
      if (!checked.length) text.textContent = control.dataset.allLabel;
      else if (checked.length === 1) text.textContent = checked[0].value;
      else text.textContent = `${checked.length} ${control.dataset.plural} selected`;
    };
    const close = () => {
      menu.hidden = true;
      trigger.setAttribute("aria-expanded", "false");
    };
    const clear = () => {
      checkboxes.forEach((checkbox) => (checkbox.checked = false));
      updateText();
      close();
    };

    trigger.addEventListener("click", () => {
      const opening = menu.hidden;
      menu.hidden = !opening;
      trigger.setAttribute("aria-expanded", String(opening));
    });
    control.addEventListener("keydown", (event) => {
      if (event.key === "Escape" && !menu.hidden) {
        close();
        trigger.focus();
      }
    });
    document.addEventListener("click", (event) => {
      if (!control.contains(event.target)) close();
    });

    updateText();
    return { clear, updateText };
  };

  const boardDropdown = setupMultiFilter(board);
  const listDropdown = setupMultiFilter(list);

  const applyFilters = () => {
    const query = search.value.trim().toLocaleLowerCase();
    const selectedBoards = selectedValues(board);
    const selectedLists = selectedValues(list);
    const recentDays = Number(dateRange.value);
    const cutoff = recentDays
      ? Date.now() - recentDays * 24 * 60 * 60 * 1000
      : 0;
    let shown = 0;
    let previousGroup = "";
    rows.forEach((row) => {
      const rowDate = Date.parse(row.dataset.date);
      const matches =
        (!query || row.dataset.task.toLocaleLowerCase().includes(query)) &&
        (!selectedBoards.size || selectedBoards.has(row.dataset.board)) &&
        (!selectedLists.size || selectedLists.has(row.dataset.list)) &&
        (!recentDays || (Number.isFinite(rowDate) && rowDate >= cutoff));
      row.hidden = !matches;
      row.classList.remove("group-start");
      if (matches) {
        const group = `${row.dataset.board}\\u0000${row.dataset.list}`;
        if (group !== previousGroup) row.classList.add("group-start");
        previousGroup = group;
        shown += 1;
      }
    });
    count.textContent = `${shown} of ${rows.length} ${label}`;
  };

  search.addEventListener("input", applyFilters);
  board.addEventListener("change", () => {
    boardDropdown.updateText();
    applyFilters();
  });
  list.addEventListener("change", () => {
    listDropdown.updateText();
    applyFilters();
  });
  dateRange.addEventListener("change", applyFilters);
  reset.addEventListener("click", () => {
    search.value = "";
    boardDropdown.clear();
    listDropdown.clear();
    dateRange.value = "";
    applyFilters();
    search.focus();
  });

  panel.querySelectorAll("[data-sort-column]").forEach((button) => {
    button.addEventListener("click", () => {
      const column = Number(button.dataset.sortColumn);
      const header = button.closest("th");
      const ascending = header.getAttribute("aria-sort") !== "ascending";
      panel.querySelectorAll("thead th").forEach((item) => item.removeAttribute("aria-sort"));
      header.setAttribute("aria-sort", ascending ? "ascending" : "descending");
      rows.sort((left, right) => {
        const leftCell = left.children[column];
        const rightCell = right.children[column];
        const leftValue = leftCell?.dataset.sortValue ?? leftCell?.textContent ?? "";
        const rightValue = rightCell?.dataset.sortValue ?? rightCell?.textContent ?? "";
        const result = String(leftValue).localeCompare(String(rightValue), undefined, {
          numeric: true,
          sensitivity: "base",
        });
        return ascending ? result : -result;
      });
      rows.forEach((row) => tbody.appendChild(row));
      applyFilters();
    });
  });

  applyFilters();
});
</script>
"""


def render_html(data: ReportData) -> str:
    generated = data.generated_at.strftime("%Y-%m-%d %H:%M UTC")
    identity = f"@{data.username}" if data.username else data.member_name
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>Trello report for {escape(identity)}</title>
  <style>{REPORT_STYLES}</style>
</head>
<body><main>
  <header>
    <h1>Trello personal report</h1>
    <p class="meta">Member: <strong>{escape(data.member_name)}</strong>
      ({escape(identity)}) · Generated: <strong>{generated}</strong></p>
  </header>
  <div class="callout">
    Search by task name, filter by board, list, and recent date, or click a column
    header to sort. The report is standalone and works offline.
  </div>
  <div class="summary-grid">
    <div class="stat"><div class="stat-label">Assigned · not done</div>
      <div class="stat-value">{len(data.assigned)}</div></div>
    <div class="stat"><div class="stat-label">Mentions</div>
      <div class="stat-value">{len(data.mentions)}</div></div>
    <div class="stat"><div class="stat-label">Boards with assigned tasks</div>
      <div class="stat-value">{len({item.board.casefold() for item in data.assigned})}</div></div>
    <div class="stat"><div class="stat-label">Lists with assigned tasks</div>
      <div class="stat-value">{len({(item.board.casefold(), item.list_name.casefold()) for item in data.assigned})}</div></div>
  </div>
  <section><h2>Assigned to me · not done</h2>
    {_assigned_table(data.assigned)}
  </section>
  <section><h2>Mentioned me</h2>
    {_mention_table(data.mentions)}
  </section>
</main>
{TABLE_SCRIPT}
</body></html>
"""


def write_report(data: ReportData, output: Path) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(render_html(data), encoding="utf-8")
