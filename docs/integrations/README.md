# Integration setup guides

Every external service has an independent setup guide. Complete the
[local development setup](../setup.md) first, then configure only the services
you intend to use.

## Available integrations

| Service | Environment variables | Guide |
| --- | --- | --- |
| Trello | `TRELLO_API_KEY`, `TRELLO_TOKEN` | [Set up Trello](trello.md) |

## Adding an integration

When a new service is added:

1. Copy [`_template.md`](_template.md) to a service-named file.
2. Document the official credential-creation flow and minimum permissions.
3. Add placeholder variables to `.env.example` under a service heading.
4. Add the service to the table above.
5. Link the guide from the root `README.md`.
6. Never add a real key, token, organization ID, or account identifier.

Keeping one guide per service makes permissions, verification, token rotation,
and troubleshooting explicit. A user should not need credentials for an
unrelated integration.
