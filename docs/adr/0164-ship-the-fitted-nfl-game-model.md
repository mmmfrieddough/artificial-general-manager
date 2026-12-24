# ADR 0164: A release ships the NFL game model already fitted

**Status:** Accepted. Amends ADR 0159. Amended by ADR 0167
**Date:** December 24, 2026

## Context

The joint NFL model fits itself from four seasons of projections and play by play each time it starts. An installation has neither those files nor a reason to fetch them, and live matchups need to draw from the model there. The fitted parameters alone are not enough, because a draw replays the rest of a historical game.

## Decision

Keep the prediction code in the engine, with one implementation for evaluation and installations. Fit offline, and ship the result inside the engine package as one data-only file holding the fitted parameters and the historical plays. An installation never fits, and reads nothing from the network to forecast. This moves forecast preparation into the engine, where ADR 0159 kept it outside. Reading the training files stays outside.

The file states its format, and the code refuses any other. The game model's version covers the code and the file's contents, so a new fit cannot be mistaken for the old one.

The file holds no player ids and no individual projections. ESPN's figures survive only in fitted averages and slopes. The plays come from nflverse, whose license allows redistribution with credit.

## Consequences

Each new fit adds the whole file to the repository's history, which is acceptable at well under a megabyte. Every process that loads the model holds its own copy. Nothing installed uses the model until a later change does.
