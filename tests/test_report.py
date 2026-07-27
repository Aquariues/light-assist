from __future__ import annotations

import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from light_assist.report import CardItem, ReportData, collect_report, render_html, write_report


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
        self.assertEqual(data.mentions[0].card.id, "mentioned")
        self.assertTrue(data.mentions[0].unread)

    def test_html_escapes_card_content(self) -> None:
        card = CardItem("1", "<script>", 'https://example.test/?x="', "Board", "List", None, None)
        data = ReportData("Alice", "alice", datetime(2026, 7, 27, tzinfo=timezone.utc), [card], [])
        html = render_html(data)
        self.assertNotIn("<script>", html)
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

        self.assertIn("--accent:#0284c7", html)
        self.assertIn("--accent-cyan:#06b6d4", html)
        self.assertIn("--accent:#38bdf8", html)
        self.assertIn("--accent-cyan:#22d3ee", html)
        self.assertIn("a:focus-visible", html)
        self.assertIn("prefers-reduced-motion:reduce", html)

    def test_html_groups_tasks_by_board_and_list(self) -> None:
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

        self.assertEqual(html.count('class="board-group"'), 2)
        self.assertEqual(html.count(">Alpha</h3>"), 1)
        self.assertEqual(html.count(">Zulu</h3>"), 1)
        self.assertLess(html.index(">Alpha</h3>"), html.index(">Backlog</h4>"))
        self.assertLess(html.index(">Backlog</h4>"), html.index(">Doing</h4>"))
        self.assertLess(html.index(">Doing</h4>"), html.index(">Zulu</h3>"))
        self.assertIn('<span class="group-count">2 cards</span>', html)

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
