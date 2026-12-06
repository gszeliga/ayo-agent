# Manual evaluation scripts

Conversations to hold by hand with the copilot in the test chat (`/chat`), each turn with
what to check. They complement `ayo-llm-check` (small, automatic samples on tool-calling
discipline): a script follows one whole case through the phases and looks at what the
check cannot, such as the reply's tone, the reference block and the case record.

| Script | What it checks |
|---|---|
| [cards-and-catalog.md](cards-and-catalog.md) | the catalog and document cards in analyse (search before explaining a method, the card before the chunks), plus the earlier misses of manual conversations |
| [novice-operator.md](novice-operator.md) | a night-shift operator on a phone: typos, vague words, impatience, blame; plain language, safe first steps, no hypotheses about people |
| [novice-supervisor.md](novice-supervisor.md) | a new shift lead asked to "hacer un 8D": two problems at once, opinions as evidence, loose dates, some English; the catalog from a naive question |

## Running one

Every turn makes **real, billed model calls** (and Voyage query embeddings when the phase
retrieves): ask before running one, with a rough call count and cost. Use the Neon dev
branch, never production.

```sh
uv run ayo-copilot            # the API
cd ui && pnpm dev             # the UI: http://localhost:5173/chat
uv run ayo-transcript <SESSION_ID>   # afterwards: the transcript in eval/conversations/ (git-ignored)
```

Mark each check, note the turn, and look at the case inspector's Trace tab for the tool
calls, the search queries and the reference block. Findings go in the active milestone's
progress file; a new model mistake may deserve an `ayo-llm-check` scenario.

## Writing one

- The case is invented, in Spanish, like the users; never customer content.
- Vary the persona: expertise (an expert, a novice), tone (formal, casual, impatient),
  the device (a phone means short messages and typos). Type a novice's messages as
  written, typos included.
- Mark a check that no prompt rule states yet as **(new)**: a miss there is a product
  question, not a regression.
- No document titles or source keys from a tenant's knowledge base (they are customer
  data): describe a document by kind ("an 8D report from the catalog") and compare with
  the catalog in the Trace tab.
- Relative dates: give the example run's date and the dates it expects, so a later run
  can shift them.
- Say what the script needs in `.env` (model, `RETRIEVAL_*`) and the prompts version it
  was written for.
