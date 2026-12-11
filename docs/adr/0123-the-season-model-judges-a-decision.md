# ADR 0123: The season model judges a decision, and the agent explains it

**Status:** Accepted; amends ADR 0099, ADR 0107, and ADR 0111
**Date:** December 10, 2026

## Context

The agent decides by rules: a lineup by projected points and this week's win chance (ADR 0111), the bench by each player's gap to the starter line (ADR 0099), waiver claims compiled from both (ADR 0107), and a trade by lineup gains and points above the line. Each rule needs its own way of valuing a player at a given point in the season, and settling those methods and weighing them against each other is where the work bogged down.

The season model plays the rest of the season out for every team and gives each team's chance of the playoffs, a bye and the title. The agent can set a player's projection, whether he plays, who is on each roster and a matchup's result, and read every stage's output. The model's working notes already treat it like a chess engine's evaluation, in which a move is worth the change in odds it produces. That idea had not reached the agent: its reference shows the odds every turn, but its guidance mentions the model only in passing.

## Decision

**A decision made in season is judged by the season model.** A move is worth the change it makes to the title odds, comparing a run with the move fixed against a run without it, and a move that raises them is the default choice.

**The agent sets three things side by side:** what the model says, what a simple method says, and its own explanation and view. A simple method answers without the model, such as the best lineup by projected points. Where it can be, it is the same rule the model's managers follow, and it proposes the candidates the model compares. Where the model and a simple method disagree, the agent explains why.

**The model is never a black box to the agent, or through it to the owner.** The agent reads the model's stages to explain a result. A reason it gives comes from what the model takes into account and what it returned. Something the model leaves out can be part of an explanation, but it is not where an explanation starts.

**A result the agent cannot explain is still followed.** The agent tells the owner it cannot say why, and invents no reason. It departs from the model only where the result looks plainly wrong, and says that it did.

**The realistic setting is the main one,** for decisions and for predictions such as who wins the league. The optimal setting is read beside it, as the value of the position when every manager plays his best. Where the two disagree, the agent finds out why and weighs which is likelier in this league, with the owner where it matters.

**The agent is not limited to the model's valuation of players.** The model needs a mechanical valuation for its managers. The agent weighs whatever bears on the decision, within the projection boundary.

**The agent is told how the model works** in a short description it reads every turn beside the strategy: for each decision a manager makes and each thing nobody decides, what the model does and what it takes into account. It is kept by hand, changes in the same pull request as the model, and keeps to the length its guidelines set.

## Consequences

- ADR 0099's readings against the starter line, ADR 0107's rules for the week's targets, the bench and the claims, and ADR 0111's win-chance lineups become simple methods and sources of candidates rather than what a decision rests on. ADR 0107's filing procedure, and the claims pending at ESPN as its only persisted state, stand.
- The projection boundary (ADR 0011), the notification threshold (ADR 0056) and the default approval stance (ADR 0101) are unchanged. Following a result the agent cannot explain rests on the last of these: most consequential moves still reach the owner before they are made.
- ADR 0033 is unchanged too, though the model does not yet meet it: the model's odds allow nothing for injuries yet to happen, the bias ADR 0033 converts away in a multi-game figure. Until the model plays injuries out, a multi-game decision reads the converted figure as its simple method beside the model.
- The draft is outside this record, since the model does not reach it.
- This record changes nothing already built. The operating contract and the strategy are rewritten to it next. Where the tools and skills depart from it is tracked in #648, to change as each is reworked.
- No team in the model picks up, drops or trades on its own, projections never move, and there is one behavior setting. A run cannot yet be set to a lineup either, so the model has no figure for a choice between two. For many moves what the model leaves out is much of the explanation, and the stance does not wait for the model to improve.

## Alternatives rejected

- **Consulting the model only where a move's value runs through what it simulates.** The agent would start from what the model leaves out rather than from what it says. Setting the model beside a simple method shows the difference to explain either way.
- **Falling back to a simple method where the model's result cannot be explained.** Most consequential moves reach the owner first, so the owner settles them rather than a fixed rule.
- **Generating the description from the model's code.** A generator is a second system to maintain, for text one hand-kept file holds, and the repository's guide routes a coding agent changing the model to the rule that it updates that file.
- **Carrying the description in the model tool's description, in a skill, or in the reference.** The runtime cuts a tool's description at 1,200 characters (ADR 0116). A skill reaches the agent only when it is loaded, and a question about the odds in the reference loads none. A reference whose render fails is replaced whole by a notice, which would take the description with it just when the agent turns to running the model itself.
- **A check on the description's length.** Nothing truncates it, so a check would catch only growth that every diff already shows, the kind of test of text ADR 0084 rules out.
