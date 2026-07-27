# Trello integration

The Trello integration supplies unfinished cards assigned to you and recent
notifications where another member mentioned you. `light-assist` only performs
read requests, so a read-only Trello token is sufficient.

## Required permissions

| Permission | Required | Reason |
| --- | --- | --- |
| `read` | Yes | Read your member profile, boards, lists, cards, and notifications |
| `write` | No | `light-assist` does not modify Trello |
| `account` | No | Email access and notification updates are not used |

Trello tokens apply to the authorizing user's account, not to one individual
board. Use the smallest scope and a suitable expiration.

## 1. Create a Trello app and API key

1. Sign in to Trello and open the
   [Trello App Admin Portal](https://trello.com/apps/admin).
2. Accept the Joint Development Agreement if Trello displays it.
3. Select **New**.
4. Name the app `light-assist`.
5. Select the Workspace that will own the app.
6. Open the created app and select **API Key**.
7. Select **Generate a new API Key**.
8. Copy the API key.

Trello requires an app, also called a Power-Up, before it can issue an API key.
The key identifies the app but does not grant account access by itself. See
Trello's [Managing Apps](https://developer.atlassian.com/cloud/trello/guides/power-ups/managing-apps/)
guide.

## 2. Create a read-only token

Build the authorization URL below by replacing `YOUR_API_KEY` with the key from
the previous step:

```text
https://trello.com/1/authorize?expiration=never&scope=read&response_type=token&key=YOUR_API_KEY
```

Open the completed URL in the browser:

1. Confirm that the authorization screen requests read access.
2. Select **Allow**.
3. Copy the token displayed by Trello.

For shorter-lived access, replace `expiration=never` with `expiration=30days`,
`1day`, or `1hour`. The CLI cannot refresh an expired token automatically; you
must authorize a new token and update `.env`. Trello documents these parameters
in its [authorization guide](https://developer.atlassian.com/cloud/trello/guides/rest-api/authorization/).

## 3. Configure light-assist

If you have not already created `.env`, follow the
[local development setup](../setup.md). Then set:

```dotenv
TRELLO_API_KEY=your-actual-api-key
TRELLO_TOKEN=your-actual-read-only-token
```

Activate the Python environment and load the variables:

```bash
source .venv/bin/activate
set -a
source .env
set +a
```

## 4. Verify the connection

Generate the report:

```bash
light-assist report
```

A successful result looks similar to:

```text
Wrote reports/2026-07-27.html (4 unfinished assigned, 2 mentions)
```

Open the dated HTML file in `reports/` in a browser. The directory is created
automatically and ignored by Git because reports can contain private Trello
data. Use `--output PATH` if you need a different destination. The actual
counts depend on your Trello data.

To test authentication without writing a report, make this read-only request:

```bash
curl --fail --silent --show-error \
  "https://api.trello.com/1/members/me?key=${TRELLO_API_KEY}&token=${TRELLO_TOKEN}"
```

It should return your Trello member data as JSON.

## Troubleshooting

### Missing credentials

If the command says to set `TRELLO_API_KEY` and `TRELLO_TOKEN`, load `.env` in
the current terminal:

```bash
set -a
source .env
set +a
```

### HTTP 401

The key or token is missing, expired, revoked, or copied incorrectly. Create a
new read-only token and update `.env`.

### HTTP 400 while authorizing

An Enterprise administrator may prevent managed members from creating API
tokens. Ask the administrator to allow authorization for the app; do not work
around the organization policy.

### Empty mentions

Mentions are based on Trello's mention notifications. Increase the search
period or include read notifications:

```bash
light-assist report --mentions-days 90 --mentions-read all
```

## Rotate or revoke access

To revoke the token:

1. Open [Trello account settings](https://trello.com/u/my/account).
2. Find **Applications**.
3. Locate the app authorization and select **Revoke**.
4. Remove the old value from `.env`.

After revocation, authorize a new token and update `TRELLO_TOKEN`. Atlassian's
[token revocation guide](https://support.atlassian.com/trello/docs/revoking-a-trello-token/)
describes the account interface.

## Security notes

- `TRELLO_TOKEN` is secret and grants access to Trello data visible to you.
- Never paste a token into an issue, chat, log, screenshot, or commit.
- `.env` is ignored by Git; confirm that it remains untracked.
- `TRELLO_API_KEY` is not sufficient to access an account, but keeping all
  local configuration in `.env` avoids accidental mixing with source code.
- Revoke the token immediately if it is exposed.
