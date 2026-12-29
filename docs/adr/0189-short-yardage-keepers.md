# ADR 0189: Adjust quarterback carries with two or three yards to go

**Status:** Accepted
**Date:** December 29, 2026

## Context

With two or three yards to go, the model gave starting quarterbacks too many designed runs on first and second down. The excess was smaller on goal-to-go plays. On third and fourth down the model gave them too few. The pattern held at both distances in the 2018 through 2021 seasons and again in the later replay.

## Decision

Use the same league adjustment at both distances. Reduce the starter's odds against ordinary runners on early downs, less so near the goal line, and raise them modestly on later downs where the evidence is weaker. Keep the club's one-yard history separate. Extending that signal to two yards made the early-down predictions worse.

Judge the choice of runner on actual designed runs. Total carries alone hide much of the error because the model also credits the starter with too few scrambles.
