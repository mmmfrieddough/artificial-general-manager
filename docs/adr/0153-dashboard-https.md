# ADR 0153: Public HTTPS for the dashboard on the host address

**Status:** Accepted
**Date:** December 22, 2026

## Decision

A dedicated installation serves the read-only dashboard over HTTPS at its public IPv4 address. Short-lived IP certificates let deployment obtain and renew a trusted certificate without a domain, another account, or a registration step. The address lasts for the host's lifetime. Replacing the host can invalidate old links.

Only the dashboard and the certificate challenge need public web traffic. Telegram message delivery and monitoring keep their outbound connections. The Gateway stays on loopback and the tools stay on local pipes.

The web process authenticates the owner before requesting a view. A private reader returns only those views so that the web process needs neither the agent's credentials nor access to the underlying league records. Keeping the reader with the agent also lets it see a replaced league binding and active SQLite journals without making the state directory shared.

The proxy limits connections and requests, and the dashboard has its own resource limits. These bound the work a request can cause on the host. They cannot prevent an attack from saturating the network link. The agent and recorder can run without the dashboard.
