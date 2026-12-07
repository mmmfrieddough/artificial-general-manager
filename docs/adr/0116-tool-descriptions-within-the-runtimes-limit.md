# ADR 0116: A tool's description fits what the runtime passes to the model

**Status:** Accepted
**Date:** December 6, 2026

## Context

Every OpenClaw release this project has pinned, from 2026.7.1 to 2026.9.6, and
every later one through 2026.12.4, passes the model the first 1,200 characters
of an MCP tool's description and appends "...". The limit is a constant in the
runtime, not a setting, and nothing reports the cut. By December 2026, 40 of the
58 tools had longer descriptions, and the model saw about 63,000 of their
108,000 characters. The descriptions explained their arguments first and their
results after, so most of what was cut was how to read a result, and the agent
was seen misreading a field whose explanation it never received.

The input schema reaches the model whole, a description on each parameter
included.

## Decision

**A tool's description is at most 1,200 characters**, and a test holds every
tool to it, because the failure is silent and costs the agent guidance its
author believed it had. It says first what the tool is for and when another
tool answers instead.

**Guidance about one argument is that parameter's description**, in the input
schema.

**What the agent reads every turn is not repeated per tool.** The four outcomes
every ESPN write answers with move into the operating contract, once, and a
write tool keeps only what its outcomes add. Concepts the common strategy
already explains, such as projection freshness and the starter line, and what a
skill already says about a field it uses, are named rather than re-explained.

What remains of a result's explanation is what changes a decision when misread.

## Consequences

- Moving text into parameter descriptions keeps it, at the same cost per turn;
  only what was cut or deduplicated is saved.
- A tool whose essential guidance cannot fit is a sign that it does too much,
  and is split rather than given a longer description.
- A release that raises or removes the limit is a reason to revisit the number,
  not the structure.
