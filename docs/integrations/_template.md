# SERVICE_NAME integration

Use this template when adding a new external service. Replace or remove every
instructional placeholder before linking the guide from the integration index.

## What it provides

Explain which `light-assist` commands and report sections use this integration.

## Required permissions

List the minimum scopes or roles and explain why each is needed. Prefer
read-only access whenever possible.

## 1. Create credentials

Provide numbered steps using the service's official developer portal. Link to
the official documentation and note any account or administrator requirements.

## 2. Configure light-assist

List the exact `.env` variable names with placeholder values:

```dotenv
SERVICE_API_KEY=your-api-key
SERVICE_TOKEN=your-token
```

Never include working credentials in documentation.

## 3. Verify the connection

Provide a safe, read-only command that confirms authentication and permissions.

## Troubleshooting

Cover common authorization, scope, expiration, and administrator-policy errors.
Never recommend weakening account security controls.

## Rotate or revoke access

Link to the service's official credential-management page. Explain which local
variables must be updated after rotation and how to revoke a compromised token.

## Security notes

State which values are secret, their access level, expiration behavior, and
whether they may be committed. Tokens and secrets must never be committed.
