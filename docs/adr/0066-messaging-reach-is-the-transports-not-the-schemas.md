# ADR 0066: The messaging tool's reach is the transport's, and the addressing parameters advertise a capability the bot does not have

**Status:** Superseded by ADR 0078, which removes the messaging tool  
**Date:** September 6, 2026

## Context

`NFR-SEC-014` allowlists the host messaging tool so a suppressed-delivery turn
can speak, and requires its targeting be confined to the owner's conversation.
`NFR-SEC-013` requires a prohibited capability to be absent from the
model-visible catalog rather than refused at invocation, and ADR 0049 spent the
one exception to that rule on workspace-scoped `edit`, writing the carve-out so
that "a second instance is a decision to reopen rather than a precedent to
follow".

The capability catalog record measured the schema and found the addressing
surface intact: with a channel configured the tool carries `target`, `targets`,
and `channel`, and the parameter description advertises a "Telegram chat
id/@username" among other providers' address forms. It read that as the second
instance. Three things were untested, and each of them moves the answer.

**The advertised address forms are mostly not real.** Against the pinned
release's own bot, `getChat` refuses the owner's own `@username` even though the
bot has an active private chat with that account, and refuses a numeric id the
bot has never met. A public channel's username does resolve. So the `@username`
form does not address users at all, which is most of what the description
appears to offer.

**A send to an unmet chat is refused by Telegram, not by configuration.** A
`sendMessage` to the owner's numeric id delivers; the same call to a
syntactically valid id no conversation exists for comes back
`400 chat not found` and delivers nothing. There is no setting of this
deployment that makes such a chat reachable. The bot's reach is the set of chats
it has been placed in, and nothing the model can name widens that set.

**The one setting that does confine is narrower than it looks, and in the wrong
direction.** `tools.message.crossContext.allowWithinProvider: false` was
recorded as changing nothing. That is true of the schema and false of
enforcement: exercised directly against the release, it refuses a send
addressed away from the bound conversation and accepts one addressed to it. But
the guard returns early when no inbound message established a conversation, and
a scheduled or heartbeat wake is exactly that turn. So it protects the
conversational turns, which were never the concern, and does nothing on the
suppressed-delivery turns the tool is allowlisted for.

The release offers no per-tool schema override. The whole of the message tool's
configuration is `allowCrossContextSend`, `crossContext`, `actions`, and
`broadcast`, and none of them removes an addressing parameter.
`actions.allow: ["send"]` is a real reduction and removes the per-provider id
parameters, but the canonical `target` and `targets` survive it.

## Decision

**`NFR-SEC-014`'s confinement is met, and the prohibited capability is absent in
the sense `NFR-SEC-013` asks for.** What is present in the schema is a
parameter. What would be prohibited is reaching someone other than the owner,
and the bot does not hold it: Telegram refuses every chat it has not been placed
in, and the third paragraph below is what leaves the rest unaddressable. This
does not spend ADR 0049's carve-out, because there is no capability here being
refused at invocation. There is a schema describing address forms that a Telegram bot
cannot use.

**The reduction stays configured anyway.** `actions.allow: ["send"]` keeps its
place, and `crossContext.allowWithinProvider: false` joins it. The second closes
the conversational half at no cost, and neither is load-bearing for the
paragraph above.

**What holds the set at the owner's conversation is that no other chat's
identifier reaches the model.** Telegram refuses every chat the bot has not been
placed in, which bounds the set. Within it, a send has to name a chat, and
nothing hands the model a second one: a group message is refused before it
becomes a turn under `groupPolicy: "disabled"`, a direct message from anyone but
the owner is refused under `dmPolicy: "allowlist"`, and no allowlisted tool lists
chats. A bot that has been added to a group is therefore reachable by Telegram
and unaddressable by the agent, because the id would have to be guessed. So this
rests on two settings the shipped configuration carries rather than on a property
of the bot that nothing here can verify.

## Consequences

- `OQ-OPENCLAW-03`'s remaining gap is answered. The row is not edited, because
  ADR 0060 froze that document and this record is the current statement.
- The settings become assertions in the capability-surface check, which
  previously held nothing about the messaging tool at all. The deprecated
  `allowCrossContextSend` is asserted alongside them, because the guard reads it
  first and returns, so it turns the other off from one key away. The check's
  README says what each one does and does not do, so a later reader does not
  mistake any of them for the confinement, which the two channel policies carry
  instead.
- A public channel's username resolves for a bot that is not a member. Posting
  to a channel requires administrator rights the bot does not hold, so the
  resolution does not carry a send. That last step is reasoned rather than
  exercised, because exercising it means attempting to post into somebody's
  channel.
- `dmPolicy` and `groupPolicy` become load-bearing for more than what the agent
  reads. Opening either admits a turn carrying a second chat's identifier, which
  is the step this argument turns on, so neither is a conversational convenience
  to widen later. The capability-surface check holds both, which is where that
  survives a session that reads them as inbound settings and nothing more.
- The addressing parameters stay in every request's schema, and their
  description keeps advertising forms that do not work. That is a context cost
  and a source of confusion for the model, not a capability.

## Reconsideration triggers

Revisit this decision if:

- the deployment stops being single-owner, which is the assumption that makes
  "the chats the bot is in" equal to "the owner's conversation";
- `groupPolicy` or `dmPolicy` is opened, which is what would carry a second
  chat's identifier into a turn;
- a pinned release adds a per-tool schema override, which would let the
  parameters be removed rather than argued about; or
- the model is observed naming a target at all, which would say the description
  is doing more than occupying context.

## Alternatives rejected

- **Accepting the invocation-time confinement as a second narrow exception,**
  which is how the question was framed before the guard was measured. Rejected
  because the confinement does not exist on the turns that matter: on a
  scheduled or heartbeat wake nothing is enforced, so the exception would have
  been granted for a control that does not run.
- **A typed messaging tool over the existing MCP boundary,** taking no target at
  all. This is the only shape that removes the parameters. Rejected for the
  reason ADR 0049 rejected the same shape for memory writes: it is a new service
  surface standing in for a boundary that the transport already enforces, and
  here the transport enforces it without being asked.
- **A channel arrangement where the bot can only reach one chat.** Telegram has
  no such binding. The nearest thing is BotFather's `/setjoingroups`, which stops
  the bot being added to a group and does narrow the set. It is not required
  here: it is a manual step at bot creation that nothing can maintain
  afterwards, and it defends the case where the model would have to guess a
  chat id it was never given. An installation that wants it loses nothing.
- **Leaving `crossContext` at its default,** on the grounds that it protects
  only the case that was never at risk. Rejected because it costs nothing and
  the check has to assert something for the tool.
