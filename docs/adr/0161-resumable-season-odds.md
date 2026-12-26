# ADR 0161: The reference and manual season runs share resumable work

**Status:** Accepted. Amends ADR 0138 and ADR 0158. Amended by ADR 0163 and ADR 0173
**Date:** December 23, 2026

## Context

A simulation during rendering holds up everything else the reference shows. A comparison can outlast one tool call, and starting it over repeats the same draws without improving precision.

## Decision

The reference service runs the season model in the background. Manual requests join the same work and can advance it. A deadline affects scheduling and a wait limit affects the reply. Neither changes which draws answer a question. A larger target extends the saved counts for the same question, effective inputs, model version, and sampling settings. The two sides of a comparison advance together.

Rendering shows the latest available estimate with its input and calculation times. While new inputs are being prepared or sampled, a previous completed result is labelled separately. A result finishing late belongs to the inputs it used.

The permanent series keeps only the completed reference estimate at its usual count on coherent reads. Partial results, additional draws, and hypothetical comparisons live separately so a change in sampling effort cannot masquerade as a change in the league.
