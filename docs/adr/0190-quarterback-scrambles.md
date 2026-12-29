# ADR 0190: Give the active quarterback his scrambles and separate designed runs

**Status:** Accepted
**Date:** December 29, 2026

## Context

The simulator gave starting quarterbacks about one scramble too few and one designed carry too many per game. Those errors mostly canceled out in total carries. Reassigning the scrambles alone made the rushing forecasts worse. Even after correcting designed runs, a common scramble rate gave pocket passers too much rushing work and mobile quarterbacks too little.

## Decision

The quarterback taking the snap gets the entire scramble. Use his projected carries and yards per carry to adjust the chance of scrambling on a dropback. Quarterbacks projected to run more also gained more yards per scramble, so apply a smaller adjustment in the same direction to the gain. In relief, use the identified passer's most recent earlier projection of at least 15 attempts. Without that information, keep the situation's usual scramble rate. A return restores the starter's rate.

Reduce the starter's share of designed runs on first and second down with at least four yards to go, with a smaller reduction for quarterbacks projected to run often. This is where most of the excess appeared. Keep the short-yardage decisions, specialist shares, and designed share in relief separate.
