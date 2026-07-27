from __future__ import annotations

import re
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from light_assist.trello import TrelloClient, _object_id_for_datetime


class ObjectIdTests(unittest.TestCase):
    def test_datetime_is_encoded_in_object_id_prefix(self) -> None:
        value = datetime(2026, 7, 27, 8, 30, tzinfo=timezone.utc)

        object_id = _object_id_for_datetime(value)

        self.assertEqual(len(object_id), 24)
        self.assertEqual(object_id[:8], f"{int(value.timestamp()):08x}")
        self.assertEqual(object_id[8:], "0" * 16)

    def test_datetime_outside_object_id_range_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            _object_id_for_datetime(datetime(2200, 1, 1, tzinfo=timezone.utc))


class MentionNotificationTests(unittest.TestCase):
    def test_since_uses_object_id_instead_of_iso_timestamp(self) -> None:
        client = TrelloClient("key", "token")
        with patch.object(client, "_get", return_value=[]) as request:
            before = datetime.now(timezone.utc) - timedelta(days=30, seconds=1)

            client.mention_notifications(days=30, read_filter="all", limit=100)

            after = datetime.now(timezone.utc) - timedelta(days=30) + timedelta(seconds=1)
        path = request.call_args.args[0]
        params = request.call_args.kwargs
        since = params["since"]
        cutoff = datetime.fromtimestamp(int(since[:8], 16), timezone.utc)

        self.assertEqual(path, "members/me/notifications")
        self.assertRegex(since, re.compile(r"^[0-9a-f]{24}$"))
        self.assertNotIn("T", since)
        self.assertGreaterEqual(cutoff, before)
        self.assertLessEqual(cutoff, after)
        self.assertEqual(params["filter"], "mentionedOnCard,mentionedInComment")


if __name__ == "__main__":
    unittest.main()
