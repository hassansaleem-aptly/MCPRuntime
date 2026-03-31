# Security Policy

## Supported Versions

| Version | Supported |
|---|---|
| 1.x | ✅ |

## Reporting a Vulnerability

If you discover a security vulnerability in MCPRuntime, please **do not** open
a public GitHub issue.

Instead, report it privately:

- **GitHub**: Use the [Security Advisories](https://github.com/hassansaleem-aptly/mcpruntime/security/advisories) feature
- **Email**: hassansaleem@users.noreply.github.com

Please include:
- A description of the vulnerability
- Steps to reproduce
- Potential impact
- Any suggested fix (optional)

We will acknowledge your report within 48 hours and aim to release a fix within 14 days.

## Security Features

MCPRuntime includes several security features:

- **OAuth 2.0** authentication with Bearer token validation
- **Rate limiting** middleware to prevent abuse
- **Transport security** settings for HTTP transports
- **Input validation** via Pydantic on all tool arguments
