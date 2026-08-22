# Research records

Dated observations of external behaviour this project cannot run locally and
does not control: ESPN's wire surface, football data sources, draft protocol.
Observations of the OpenClaw release are in `docs/archive/` and are not
extended; see that directory's README for why. A record here says what was seen, on
what date, against what version or season. It authorizes no feature, and
turning an observation into behaviour is separate work.

This file holds the method. It is general because every rule below was learned
by getting something wrong, and the cost was paid once already.

## Evidence states

Every material claim carries one, named where the reader meets it:

| State | Meaning |
|---|---|
| **Observed** | Directly captured from live traffic or a direct API call |
| **Derived** | Computed from observed data |
| **Inferred** | Consistent with observation but not directly tested |
| **Untested** | Named so it is not mistaken for established |

Say what was not seen, too. "`type` carries format and mode: `SNAKE`,
`AUTOPICK` (others unobserved)" stops the next reader treating an enum as
closed, and costs one parenthesis.

## Record the payload, then what it means

A verbatim request and response first, then the property derived from it with
the derivation visible, then a distribution table where an enum is being
discovered. Both halves stay on the page.

The derived property is a guess about the raw values, and guesses get revised.
`espn-draft-api.md` §4.3 is why the arrangement matters: four runs agreed that
a view omitted every D/ST pick, and the cause was an analysis filter of
`playerId > 0` against ids that are negative. The conclusion was retracted and
the raw counts survived, because both had been written down. A record holding
only the conclusion has nothing left to re-read.

Transcribe rather than paraphrase. A transcription is also what a hand-written
fixture is built from, and `docs/testing-strategy.md` §3.1 covers that step.

## Four rules that cost claims to learn

**The web UI is not a reliable oracle.** It has shown a live countdown for a
schedule that was already reverted, rendered 1026 rows where storage held 10,
and reported failure for writes that succeeded. Take the claim from the API.

**Silence is not a finding.** Twice a "the server does not respond" claim had
its real cause in frames that were never parsed at all. A negative claim is
admissible only once the path was independently proved healthy on both sides,
and claims that cannot be re-established under that proof are withdrawn rather
than kept with a caveat.

**A probe that cannot distinguish the hypotheses is not evidence.** Several
wrong conclusions have survived because their confirming observations shared an
irrelevant property rather than testing the claim. Before recording a result,
state what the observation would have looked like had the opposite been true.
Where there is no difference, nothing was measured. `espn-draft-api.md` §1
lists the four that got through.

**Agreement between runs of one instrument is not replication.** Four runs
reproducing one bug is one result, not four.

## Design a battery, not a probe

The strongest records here came from driving a real system end to end against a
planned set of experiments, varying one thing at a time, rather than from
watching and writing down what happened. Where a setting can be changed, change
it and read it back. Where a disposable environment can be created, create one
per configuration.

## Credentials are the only redaction

`docs/testing-strategy.md` §3.1 states the rule and why identifiers stay raw.
Two things it does not carry:

The placeholder preserves the shape because the shape is sometimes the finding.
`espn-draft-api.md` §2.2 records the SWID braces as the difference between
working and not, which is why `{SWID}` keeps them. Where a value matters only by
being present, record the presence rather than inventing one:
`cookie: <SWID and espn_s2 present in the jar>`.

The owner's own league identifier appears nowhere, because nothing in
development connects to it.
