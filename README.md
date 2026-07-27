# light-assist

`light-assist` exports a standalone HTML report containing:

- open Trello cards assigned to you that are not in a done-like list; and
- Trello notifications where somebody mentioned you on a card or in a comment.

Each section is an interactive data table. The exported file can search task
names, filter by one or more boards and lists, and sort by any column without a
server or internet connection. Trello labels appear as color-coded badges in
both tables. Board and list filters open as checkbox dropdowns, allowing
several values to remain selected at once. Each table also has recent-date
filters for the last 3, 7, or 30 days. Assigned tasks use their last-activity
date, while mentions use their notification date.

It uses only Python's standard library and does not send data anywhere except
to Trello's API.

## Setup

Python 3.10 or newer is required.

1. Follow [Local development setup](docs/setup.md) to create the virtual
   environment and local `.env`.
2. Follow the setup guide for every service you want to use:
   - [Trello integration](docs/integrations/trello.md)

Integration documentation lives under [`docs/integrations`](docs/integrations/README.md).
Each service owns its credentials, permissions, verification, troubleshooting,
and revocation instructions so future integrations do not share one large
setup section.

## Usage

```bash
light-assist --help
light-assist report --help
light-assist report --output report.html
```

The same command works without installing the console script:

```bash
python -m light_assist report --output report.html
```

Useful options:

```bash
# Include mention notifications from the last seven days.
light-assist report --mentions-days 7

# Treat lists named Shipped or Released as done.
light-assist report --done-list-pattern 'done|complete|shipped|released'

# Include read and unread mentions (default), or unread only.
light-assist report --mentions-read unread
```

By default, a card is considered unfinished when it is open, its due date is
not marked complete, and its list name does not match
`done|complete|completed|closed|archive|archived` (case-insensitive).

## Tests

```bash
python -m unittest discover -s tests -v
```
