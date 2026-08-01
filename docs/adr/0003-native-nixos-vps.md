# ADR 0003: Deploy natively on one NixOS VPS provisioned with OpenTofu

**Status:** Superseded by ADR 0030  
**Date:** July 21, 2026

> Superseded July 31, 2026. The native NixOS VPS and the rejection of Docker,
> Kubernetes, and ephemeral runners survive. The provider narrowing, the
> OpenTofu provisioning choice, the sizing target, and the backup posture do
> not. See ADR 0030.

## Context

The product needs an always-on, stateful, inexpensive host for OpenClaw,
agent-facing MCP adapters, event monitoring, and SQLite state. ADR 0024 later
set the target at three MCP domains, with only released capabilities enabled.
The operator is familiar with Terraform-style provisioning and wants the host
to be reproducible and disposable without operating a platform.

## Decision

Use one small stateful NixOS VPS, provisioned by OpenTofu and configured declaratively with NixOS, systemd, and a pinned OpenClaw Nix integration.

Initial sizing target is 2 vCPU, 2–4 GB RAM, 20–40 GB persistent disk, and no GPU, subject to measurement. Run OpenClaw and custom services natively, not in Docker.

OpenTofu owns provider infrastructure, storage, firewall/networking, optional static IP/DNS, backups/object storage, and provider IAM. NixOS owns packages/runtimes, application deployment, configuration, services, secret paths, restarts, backup timers, and logs.

## Consequences

- Infrastructure and host configuration are reviewable and reproducible.
- Mutable OpenClaw/auth/event state must be backed up or recreated separately.
- A fresh rebuild can function without prior conversation memory.
- The provider is narrowed to AWS or Azure based on operator familiarity; the final provider, region, encrypted-secret mechanism, backup medium, and Home Manager's role remain open.
- Resource sufficiency must be measured.

## Alternatives rejected

- Dedicated physical host.
- Ephemeral runner.
- Docker for the initial OpenClaw deployment.
- Kubernetes, Temporal, or a microservice platform.
