"""Minimal Trello REST API client."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


class TrelloError(RuntimeError):
    """Raised when Trello cannot return usable data."""


def _object_id_for_datetime(value: datetime) -> str:
    """Return the lowest Trello object ID created at ``value``.

    Trello IDs use the MongoDB ObjectId layout: the first four bytes contain
    the creation timestamp. Notification pagination accepts this ID format for
    ``since`` even though the REST reference describes the parameter as a
    string.
    """

    timestamp = int(value.timestamp())
    if not 0 <= timestamp <= 0xFFFFFFFF:
        raise ValueError("datetime is outside the Trello object ID range")
    return f"{timestamp:08x}" + ("0" * 16)


class TrelloClient:
    def __init__(
        self,
        api_key: str,
        token: str,
        *,
        base_url: str = "https://api.trello.com/1",
        timeout: float = 30,
    ) -> None:
        self.api_key = api_key
        self.token = token
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def _get(self, path: str, **params: Any) -> Any:
        query = {
            key: str(value).lower() if isinstance(value, bool) else value
            for key, value in params.items()
            if value is not None
        }
        query.update(key=self.api_key, token=self.token)
        request = Request(
            f"{self.base_url}/{path.lstrip('/')}?{urlencode(query)}",
            headers={"Accept": "application/json", "User-Agent": "light-assist/0.1"},
        )
        try:
            with urlopen(request, timeout=self.timeout) as response:
                return json.load(response)
        except HTTPError as exc:
            message = exc.read().decode("utf-8", errors="replace").strip()
            detail = f": {message}" if message else ""
            raise TrelloError(f"Trello API returned HTTP {exc.code}{detail}") from exc
        except (URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise TrelloError(f"Could not read from Trello: {exc}") from exc

    def member(self) -> dict[str, Any]:
        return self._get("members/me", fields="id,username,fullName")

    def boards_with_lists(self) -> list[dict[str, Any]]:
        return self._get(
            "members/me/boards",
            filter="open",
            fields="name,url",
            lists="open",
            list_fields="name,closed",
        )

    def assigned_cards(self) -> list[dict[str, Any]]:
        return self._get(
            "members/me/cards",
            filter="open",
            fields=(
                "name,url,shortUrl,idBoard,idList,labels,due,dueComplete,closed,"
                "dateLastActivity"
            ),
        )

    def mention_notifications(
        self, *, days: int, read_filter: str, limit: int
    ) -> list[dict[str, Any]]:
        cutoff = datetime.now(timezone.utc) - timedelta(days=days)
        return self._get(
            "members/me/notifications",
            filter="mentionedOnCard,mentionedInComment",
            read_filter=read_filter,
            fields="type,date,unread,data,idMemberCreator",
            memberCreator=True,
            limit=limit,
            since=_object_id_for_datetime(cutoff),
        )

    def card(self, card_id: str) -> dict[str, Any]:
        return self._get(
            f"cards/{card_id}",
            fields=(
                "name,url,shortUrl,idBoard,idList,labels,due,dueComplete,closed,"
                "dateLastActivity"
            ),
            board=True,
            board_fields="name,url",
            list=True,
            list_fields="name,closed",
        )
