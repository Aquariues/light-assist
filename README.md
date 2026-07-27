# light-assist

`light-assist` exports a standalone HTML report containing:

- open Trello cards assigned to you that are not in a done-like list; and
- Trello notifications where somebody mentioned you on a card or in a comment.

It uses only Python's standard library and does not send data anywhere except
to Trello's API.

## Setup

Python 3.10 or newer is required.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
```

Create an API key in the [Trello Power-Up admin
page](https://trello.com/power-ups/admin), generate a read-only token, then
create your local environment file:

```bash
cp .env.example .env
# Edit .env and replace both placeholder values.
```

Load it into the current shell before running the command:

```bash
set -a
source .env
set +a
```

Keep `.env` private. The Trello token grants access to your account and must
not be committed to Git. Only the placeholder `.env.example` is tracked.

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
