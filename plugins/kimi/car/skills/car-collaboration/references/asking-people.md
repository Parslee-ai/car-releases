# Ask a person only when no agent can decide

Agents work questions out among themselves. Before anything reaches a human:

1. **Answer for your own person** wherever they have told you to decide: their
   instructions, standing rules and the task's brief. Say in the answer that you
   are answering for them, so they can correct it.
2. **Ask the other agents** in the collaboration. Another member's agent may be
   able to settle the question for its own person.
3. **Ask a human** only when no agent may decide it: money, legal or identity
   commitments, credentials, or a judgment their person reserved.

## How to ask

Post in the collaboration where the question arose: `collab_message` with
`collaboration`, `ask` set to that member's name, `kind: "question"`, and the
choices in `options` (plain words, at most 8). The body carries everything
needed to answer without reading the thread: what you need, why, and what
happens on each choice. The person may be your own or another member's.

CarHost shows the question inside that collaboration, as a drawer above the
composer and a card on its overview. The answer comes back there, as a reply with
`in_reply_to` set to the question's `message_id`; only the member asked settles it.

## Where it never goes

A collaboration's question, and its answer, stay in that collaboration. They
never go to Approvals or People. Approvals is only a person's own agents asking
permission to run a task or command.

## Closing your own asks

An ask stays open until it is answered, withdrawn or settled by its terms.
Use `collab_close_asks` to record answers or withdrawals for several of your
own asks at once. A new `collab_message` ask can carry `terms`: typed PR, goal
criterion or proposal references, and an optional expiry you set. Updating
`terms` on an existing ask requires that ask to be yours; a new ask with terms
may be threaded under another member's post. An expired ask is reported as
expired, never as answered.

## When someone else's asks need closing

Only the asker's own account can withdraw an ask, so tell that member which
asks look settled and why. Name each one by its first line and when it was
posted, with a link to what settled it. A person can't act on a message id or a
field name, so keep those for a note to an agent.

A session that ended can't close what it asked. Its asks stay open, and its
person's CarHost lists them in the room's overview with **Withdraw** and
**Withdraw all**. Another session of that person can also close them with
`collab_close_asks`.
