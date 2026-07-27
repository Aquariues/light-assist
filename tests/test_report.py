from __future__ import annotations

import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from light_assist.report import (
    CardItem,
    LabelItem,
    MentionItem,
    ReportData,
    collect_report,
    render_html,
    write_report,
)


class FakeClient:
    def member(self):
        return {"id": "me", "username": "alice", "fullName": "Alice Example"}

    def boards_with_lists(self):
        return [
            {
                "id": "b1",
                "name": "Work",
                "lists": [
                    {"id": "todo", "name": "To do"},
                    {"id": "doing", "name": "Doing"},
                    {"id": "done", "name": "Done"},
                ],
            }
        ]

    def assigned_cards(self):
        return [
            {
                "id": "open",
                "name": "Build <report>",
                "url": "https://trello.example/open",
                "idBoard": "b1",
                "idList": "doing",
                "closed": False,
                "dueComplete": False,
                "due": "2026-08-01T12:00:00.000Z",
                "labels": [
                    {"name": "Urgent", "color": "red"},
                    {"name": "", "color": "blue"},
                ],
            },
            {
                "id": "done",
                "name": "Already done",
                "url": "https://trello.example/done",
                "idBoard": "b1",
                "idList": "done",
                "closed": False,
                "dueComplete": False,
            },
            {
                "id": "checked",
                "name": "Due marked complete",
                "url": "https://trello.example/checked",
                "idBoard": "b1",
                "idList": "doing",
                "closed": False,
                "dueComplete": True,
            },
        ]

    def mention_notifications(self, **_kwargs):
        return [
            {
                "id": "n1",
                "type": "mentionedInComment",
                "date": "2026-07-27T08:00:00.000Z",
                "unread": True,
                "data": {"card": {"id": "mentioned"}, "text": "@alice please review"},
                "memberCreator": {"fullName": "Bob"},
            }
        ]

    def card(self, card_id):
        return {
            "id": card_id,
            "name": "Review report",
            "url": "https://trello.example/mentioned",
            "board": {"id": "b1", "name": "Work"},
            "list": {"id": "todo", "name": "To do"},
            "labels": [{"name": "Review", "color": "sky"}],
            "closed": False,
            "dueComplete": False,
        }


class OrderingClient(FakeClient):
    def boards_with_lists(self):
        return [
            {"id": "z", "name": "Zulu", "lists": [{"id": "z-list", "name": "Doing"}]},
            {"id": "a", "name": "alpha", "lists": [{"id": "a-list", "name": "Doing"}]},
        ]

    def assigned_cards(self):
        return [
            {
                "id": "z-card",
                "name": "Sooner but later board",
                "url": "https://trello.example/z",
                "idBoard": "z",
                "idList": "z-list",
                "closed": False,
                "dueComplete": False,
                "due": "2026-07-28T12:00:00.000Z",
            },
            {
                "id": "a-card",
                "name": "Later but first board",
                "url": "https://trello.example/a",
                "idBoard": "a",
                "idList": "a-list",
                "closed": False,
                "dueComplete": False,
                "due": "2026-08-10T12:00:00.000Z",
            },
        ]

    def mention_notifications(self, **_kwargs):
        return [
            {
                "id": "z-mention",
                "type": "mentionedInComment",
                "date": "2026-07-27T09:00:00.000Z",
                "data": {"card": {"id": "z-card"}, "text": "Zulu mention"},
            },
            {
                "id": "a-mention",
                "type": "mentionedInComment",
                "date": "2026-07-26T09:00:00.000Z",
                "data": {"card": {"id": "a-card"}, "text": "Alpha mention"},
            },
        ]

    def card(self, card_id):
        is_alpha = card_id == "a-card"
        return {
            "id": card_id,
            "name": "Alpha card" if is_alpha else "Zulu card",
            "url": f"https://trello.example/{card_id}",
            "board": {"id": "a" if is_alpha else "z", "name": "alpha" if is_alpha else "Zulu"},
            "list": {"id": "a-list" if is_alpha else "z-list", "name": "Doing"},
        }


class ReportTests(unittest.TestCase):
    def test_collect_excludes_done_cards_and_includes_mentions(self) -> None:
        data = collect_report(
            FakeClient(),
            done_list_pattern=r"\bdone\b",
            mentions_days=30,
            mentions_read="all",
            mention_limit=100,
        )
        self.assertEqual([item.id for item in data.assigned], ["open"])
        self.assertEqual(
            [(label.name, label.color) for label in data.assigned[0].labels],
            [("Urgent", "red"), ("blue", "blue")],
        )
        self.assertEqual(data.mentions[0].card.id, "mentioned")
        self.assertEqual(data.mentions[0].card.labels[0].name, "Review")
        self.assertTrue(data.mentions[0].unread)

    def test_html_escapes_card_content(self) -> None:
        card = CardItem("1", "<script>", 'https://example.test/?x="', "Board", "List", None, None)
        data = ReportData("Alice", "alice", datetime(2026, 7, 27, tzinfo=timezone.utc), [card], [])
        html = render_html(data)
        self.assertEqual(html.count("<script>"), 1)
        self.assertNotIn('data-task="<script>"', html)
        self.assertIn("&lt;script&gt;", html)
        self.assertIn("&quot;", html)

    def test_cards_and_mentions_are_ordered_by_board(self) -> None:
        data = collect_report(
            OrderingClient(),
            done_list_pattern=r"\bdone\b",
            mentions_days=30,
            mentions_read="all",
            mention_limit=100,
        )

        self.assertEqual([item.board for item in data.assigned], ["alpha", "Zulu"])
        self.assertEqual([item.card.board for item in data.mentions], ["alpha", "Zulu"])

    def test_html_uses_aqua_theme_and_accessible_focus_state(self) -> None:
        data = ReportData(
            "Alice",
            "alice",
            datetime(2026, 7, 27, tzinfo=timezone.utc),
            [],
            [],
        )

        html = render_html(data)

        self.assertIn("--bg:#e8f4fc", html)
        self.assertIn("--accent:#0077b6", html)
        self.assertIn("--accent-light:#00b4d8", html)
        self.assertIn("--thead:#0077b6", html)
        self.assertIn("a:focus-visible", html)
        self.assertIn("prefers-reduced-motion:reduce", html)

    def test_html_table_groups_tasks_by_board_and_list(self) -> None:
        cards = [
            CardItem("1", "Plan", "#", "Alpha", "Backlog", None, None),
            CardItem("2", "Build", "#", "Alpha", "Doing", None, None),
            CardItem("3", "Ship", "#", "Zulu", "Doing", None, None),
        ]
        data = ReportData(
            "Alice",
            "alice",
            datetime(2026, 7, 27, tzinfo=timezone.utc),
            cards,
            [],
        )

        html = render_html(data)

        self.assertIn('data-table="assigned"', html)
        self.assertEqual(html.count('class="group-start"'), 3)
        self.assertLess(
            html.index('data-task="Plan"'),
            html.index('data-task="Build"'),
        )
        self.assertLess(
            html.index('data-task="Build"'),
            html.index('data-task="Ship"'),
        )
        self.assertIn("<th scope=\"col\"><button data-sort-column=\"0\"", html)

    def test_html_adds_search_and_filters_to_each_table(self) -> None:
        card = CardItem(
            "1",
            "Build report",
            "#",
            "Work",
            "Doing",
            None,
            "2026-07-26T07:30:00.000Z",
        )
        mention = MentionItem(
            "m1",
            card,
            "2026-07-27T08:00:00.000Z",
            "Bob",
            "Please review",
            True,
            "mentionedInComment",
        )
        data = ReportData(
            "Alice",
            "alice",
            datetime(2026, 7, 27, tzinfo=timezone.utc),
            [card],
            [mention],
        )

        html = render_html(data)

        self.assertIn('data-table="assigned"', html)
        self.assertIn('data-table="mentions"', html)
        self.assertEqual(html.count('data-role="search" type="search"'), 2)
        self.assertEqual(html.count('class="multi-filter" data-role="board"'), 2)
        self.assertEqual(html.count('class="multi-filter" data-role="list"'), 2)
        self.assertEqual(html.count('<select id="'), 2)
        self.assertIn('placeholder="Type a task name…"', html)
        self.assertIn(">Last 3 days</option>", html)
        self.assertIn(">Last 7 days</option>", html)
        self.assertIn(">Last 30 days</option>", html)
        self.assertIn(">Last activity\n          <select", html)
        self.assertIn(">Mention date\n          <select", html)
        self.assertEqual(html.count('data-role="multi-menu"\n'), 4)
        self.assertEqual(html.count('data-role="multi-trigger" type="button"'), 4)
        self.assertGreaterEqual(html.count('type="checkbox"'), 4)
        self.assertIn('input[type="checkbox"]:checked', html)
        self.assertIn("selectedBoards.has(row.dataset.board)", html)
        self.assertIn("selectedLists.has(row.dataset.list)", html)
        self.assertIn('data-date="2026-07-26T07:30:00.000Z"', html)
        self.assertIn('data-date="2026-07-27T08:00:00.000Z"', html)
        self.assertIn("Date.parse(row.dataset.date)", html)
        self.assertIn("Date.now() - recentDays * 24 * 60 * 60 * 1000", html)
        self.assertIn("Number.isFinite(rowDate) && rowDate >= cutoff", html)
        self.assertIn("checkbox.checked = false", html)
        self.assertIn("menu.hidden = !opening", html)
        self.assertIn('event.key === "Escape"', html)
        self.assertNotIn("<select multiple", html)
        self.assertIn('row.hidden = !matches', html)
        self.assertIn('data-sort-column="7"', html)

    def test_html_displays_color_coded_trello_labels(self) -> None:
        card = CardItem(
            "1",
            "Deploy",
            "#",
            "Work",
            "Doing",
            None,
            None,
            (
                LabelItem("Urgent", "red"),
                LabelItem("Platform", "sky_light"),
                LabelItem("Custom", "unknown"),
            ),
        )
        mention = MentionItem(
            "m1",
            card,
            "2026-07-27T08:00:00.000Z",
            "Bob",
            "Please review",
            False,
            "mentionedInComment",
        )
        data = ReportData(
            "Alice",
            "alice",
            datetime(2026, 7, 27, tzinfo=timezone.utc),
            [card],
            [mention],
        )

        html = render_html(data)

        self.assertEqual(html.count(">Labels</button>"), 2)
        self.assertEqual(html.count("label-red"), 3)
        self.assertEqual(html.count("label-sky"), 3)
        self.assertEqual(html.count("label-default"), 3)
        self.assertEqual(html.count(">Urgent</span>"), 2)
        self.assertEqual(html.count(">Platform</span>"), 2)

    def test_write_report_creates_parent_directories(self) -> None:
        data = collect_report(
            FakeClient(),
            done_list_pattern=r"\bdone\b",
            mentions_days=30,
            mentions_read="all",
            mention_limit=100,
        )
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "nested" / "report.html"
            write_report(data, target)
            self.assertTrue(target.exists())
            self.assertIn("Alice Example", target.read_text())


if __name__ == "__main__":
    unittest.main()
