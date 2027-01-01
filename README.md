# Marginalia

An assistant that answers from a company's own documents, shows the sentence behind every statement,
and prepares the paperwork that follows. Ask "Find our travel reimbursement policy and prepare a
request for my latest trip", and you get the rule with its source in the margin, plus a filled-in
request that is waiting for *you* to send it.

![An answer with the cited sentences marked and their sources in the margin](docs/answer.png)

It searches only what the person asking may read. Somebody without access to the salary bands does
not get a shortened answer about salaries. For them, the document does not exist.

## Run it

With Docker:

```bash
docker compose up --build
```

Open http://localhost:3300. The sample company, Fernhill Instruments, has 13 documents in force (PDF,
Word and Markdown), six people and a few business trips. The login page has a button for each
person.

1. Sign in as **Meera** and choose the first example. The policy and a draft request appear.
2. Open the draft. The hotel was above the limit and a receipt is missing, so the refund is
   lower than what she paid. Every cut links to the sentence in the policy. Send it.
3. Sign in as **Arjun**, her manager, and approve it.
4. Ask "What does a senior engineer earn?" as Meera, and then as **Sunita** from HR.
5. Still as Sunita, open a document, change who may read it, and see who has read it.

Without Docker you need [uv](https://docs.astral.sh/uv/) and Node 22. This uses SQLite. The first
start downloads two small search models, 57 MB together.

```bash
cd backend && uv sync
uv run python -m app.prestart    # create the schema
uv run python -m app.seed        # sample company
uv run uvicorn app.main:app --port 8400
```

```bash
cd frontend && npm install && npm run dev -- --port 3300
```

## How well does it work?

Both parts are measured by code in the repository, and CI fails when they get worse. The questions
were written for the sample documents, which are short and tidy, so expect lower numbers on a real
company's files.

**Does search find the right passage?** 50 questions with a known answer, 30 of them in other words
than the document:

| Method | Right passage first | Among the first five |
| --- | --- | --- |
| Matching words (BM25) | 58% | 84% |
| Similar meaning (vectors) | 82% | 96% |
| Both, merged by rank | 66% | 92% |
| **Both, then the reranker** | **88%** | **100%** |

The reranker gives a score, and below a cut-off the answer is "I found nothing about this". That
cut-off keeps the right passage for 86% of the questions and stays silent for 7 of 8 that have no
answer. It was chosen on these same questions, so it is a little flattering.

**Does anybody see what they may not read?** Every question, asked as each of the six people, through
the whole agent: 348 runs, **0 leaks**. Of the 259 runs whose answer the person may read, 211
(81%) cite the right passage.

```bash
cd backend
uv run python -m app.evals.retrieval
uv run python -m app.evals.access
```

## Choosing the model

With no credential, **built-in rules** answer with sentences taken word for word from the documents.
They recognise reimbursements, tickets and reports by their wording. A language model writes its own
answers, can combine several searches and understands freer requests.

To use DeepSeek, create a key at [platform.deepseek.com](https://platform.deepseek.com/api_keys),
copy `.env.example` to `.env` and put the key in `DEEPSEEK_API_KEY`. Docker Compose and a local start
both read that file, and it is ignored by Git. The model is `deepseek-flash`; set
`MARGINALIA_DEEPSEEK_MODEL=deepseek-v4-pro` for the larger one.

Claude Opus 5.6 is the alternative: leave the DeepSeek key empty and set `ANTHROPIC_API_KEY` in the
environment. It needs 30-day data retention on the account, and a request that a safety classifier
declines is retried on a fallback model.

Costs are counted at DeepSeek's peak prices, so the real bill is the same or lower. Both paths are covered by tests that replace the server. Neither has been run against the live API in this repository. The numbers above are those of the built-in rules.

Search always runs on your machine. With a language model turned on, the question, the passages found
for it and any trips or requests the agent looks up are sent to that provider. Decide whether your
own documents may go there before you upload them.

## How it works

```mermaid
flowchart LR
    person([Person]) -- question --> agent[LangGraph agent]
    agent -- search --> rule{May this person<br/>read it?}
    rule --> words[Words]
    rule --> meaning[Meaning]
    words --> rerank[Merge and rerank]
    meaning --> rerank
    rerank -- passages --> agent
    agent --> check{Every citation<br/>exists?}
    check -- no, once --> agent
    check -- yes --> answer[Answer with sources]
    agent -- prepare --> draft[Draft request]
    draft -- person sends it --> approve[Approvals]
```

Worth a look, with the reasons in [docs/architecture.md](docs/architecture.md):

- **Access is checked before search, in the database query.** Forbidden text is never ranked,
  never logged and never handed to the model, so no clever question can get it out.
- **A citation is a position, not a quote.** Every sentence has a number. An answer can point at the
  wrong sentence, but it cannot make one up.
- **The agent cannot send anything.** It has no tool for that. Code calculates the money and decides
  who has to approve.
- **Rights that are taken away also apply to the past.** Old answers and reports are hidden when
  their owner can no longer read a source.

![A reimbursement request: each cut in the refund links to the rule it follows](docs/request.png)

## Tests

```bash
cd backend  && uv run pytest
cd frontend && npm test && npm run lint && npm run typecheck
python scripts/smoke.py          # against a running stack, a few seconds
```

CI runs the backend tests on SQLite and on PostgreSQL with pgvector, fails when search gets worse or
when a single passage reaches the wrong person, and then starts the full stack in Docker to take a
reimbursement from the question to the approval.

## Layout

| Folder | Content |
| --- | --- |
| `backend/app/search.py` | The access rule, both searches, merging and reranking |
| `backend/app/ingest` | Reading PDF, Word and Markdown, and cutting them into passages |
| `backend/app/agent` | LangGraph graph, tools, offline rules, DeepSeek, Claude |
| `backend/app/reimbursement.py` | The refund rules, each tied to a sentence of the policy |
| `backend/app/requests.py` | Drafts, approvals and who decides |
| `backend/app/evals` | The two measurements above and their questions |
| `backend/samples` | The sample company's documents and their sources |
| `frontend` | Next.js interface |

## Before using it for real

Set `MARGINALIA_ENVIRONMENT=production` and `MARGINALIA_JWT_SECRET`. Load your own documents and
people instead of `app.seed`, and replace the rules in `reimbursement.py` with yours.
[What is missing](docs/architecture.md#what-is-missing) lists what else to expect: no follow-up
questions, no scanned documents, and no connection to a directory, payroll or help desk yet.
