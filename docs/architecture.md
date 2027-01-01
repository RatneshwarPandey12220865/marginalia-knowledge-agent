# Architecture

How Marginalia is put together and why. The [README](../README.md) shows how to run it.

## From a question to an answer

1. `POST /api/questions` stores the question and returns at once. A background thread answers it
   and writes every step to the database, where the page picks it up.
2. The agent is a LangGraph graph with three nodes. *Think* asks the model what to do next, *act*
   runs the tools it chose, and *check* looks at the finished answer.
3. The check is plain code. Every citation has to point at sentences of a passage that was found in
   this run, and an answer that used documents has to cite at least one. An answer that fails goes
   back once. If it fails again the person sees an error and not an unproven answer.

The agent has five tools: search the documents, look up the person's own trips, prepare a
reimbursement, prepare a ticket, and start a report.

## Who may read what

Every document is open to one or more groups. The rule is one SQL condition, `readable(user)` in
`search.py`, and it is part of the query that loads candidates. That order matters: a filter on the
results would mean that forbidden text had already been ranked, logged or handed to the model, and
a cleverly worded question might get it out again. Here the model never holds it.

The rule is checked again on every look, because rights change:

- **Old answers.** Each answer stores the documents it is based on. If its owner can no longer read
  one of them, the answer and its sources are hidden.
- **Reports.** Same rule, also for the Word file.
- **Approvers.** They see the request, but not the private question that led to it, and a quoted
  rule only if they may read the policy.
- **Missing and forbidden look the same.** Both are "No such document", so nobody can find out that
  a document exists by trying addresses.

Opening, downloading and being answered from a document is written to an access log that the
librarian can see.

`app.evals.access` asks every question as every person and fails on a single leak. It also counts
how often people get the answers they *are* allowed to have, because a system that never answers
would pass the first half.

## Search

Documents are cut along their own headings, because a section is what a person would cite. Within a
passage every sentence and every table row has a number. **A citation is a passage and a range of
those numbers.** It can point at the wrong sentence, but it can never quote a sentence that does not
exist, which is why no fuzzy text matching is needed to highlight it.

Candidates come from two sides: matching words, for codes and names such as "error 809", and vectors,
for other words with the same meaning. The two lists are merged by rank. A reranker then reads the
question together with each of the best twelve and rates it. Below a threshold nothing is returned,
so that "I found nothing about this" is a possible answer.

In the evaluation, merging alone is *worse* than vectors alone, because word matching pulls in
passages that share common words. It still earns its place: it brings in candidates, and with the
reranker behind it the right passage is always among the first five. The evaluation runs on SQLite.
PostgreSQL ranks words a little differently, and its results have not been measured separately.

| | PostgreSQL | SQLite (development) |
| --- | --- | --- |
| Words | Full-text search with a GIN index | BM25 in Python |
| Vectors | pgvector with an HNSW index | NumPy over all readable passages |

HNSW looks for neighbours first and applies conditions afterwards. For somebody who may read very
little, that would return too few results, so the query turns on `hnsw.iterative_scan`.

**Why small local models?** Together they are 57 MB and run on the CPU. Searching sends no document
to another company, costs nothing per question, and CI can measure the real thing. Both are pinned
to a revision and a checksum.


## Requests

```
draft -- submit --> waiting -- all approve --> approved
  |                    |
  +--> withdrawn <-----+------ one declines --> declined
```

- **The agent can only prepare.** There is no tool for sending, so no wording of a question and no
  text hidden in a document can make it send something. A person presses the button.
- **Code calculates the money.** `reimbursement.py` holds the limits. Each rule carries the exact
  sentence of the policy it comes from, and the request links to that sentence.
- **Policy and code can drift apart.** If a rule's sentence is no longer in the current policy, the
  request says so and also goes to the finance team. The system does not pretend to know the new
  rule.
- **Code decides who approves.** The manager always does. The finance team does too above
  INR 50,000. New access needs the manager and the IT team. An ordinary ticket needs nobody. People
  never decide about their own request, and decisions come one after the other, so finance does not
  spend time on what a manager would decline.

## Two ways to write an answer

| | Offline rules | DeepSeek or Claude |
| --- | --- | --- |
| Needs | Nothing | A credential |
| Answer | Sentences from the documents, word for word | Its own words, with citations |
| Several searches in one question | Only for the patterns it knows | Yes |

All use the same tools and pass the same check. The two providers cite in different ways:

- **DeepSeek** has no citations of its own. Each passage gets a short name and each sentence a number,
  and the model writes marks such as `[P2:4]` behind its statements. `agent/deepseek.py` turns them
  into citations and removes them from the text. A mark covers only the sentence before it, so a
  sentence without a source is shown without one. A mark that points nowhere is caught by the check.
- **Claude** gets each passage as a `search_result` block with one text block per sentence. The API
  returns citations as block numbers, which are exactly our sentence numbers.

Text inside documents is declared as information
and not as instruction, but the design does not depend on the model obeying that: the two points
above, no forbidden text and no tool for sending, hold in any case.

## What is missing

- Each question stands alone. There are no follow-up questions within a conversation.
- Scanned PDFs have no text to read and are refused. Text recognition would go in
  `ingest/parse.py`.
- Accounts, groups and trips come from the sample data. A company would connect its directory
  and its travel system.
- Approved requests stay in Marginalia. Paying them or passing tickets to a help desk needs a
  connection to those systems.
- Questions run in threads of the API process, and a restart marks running ones as failed. With
  several API processes they should move to a queue.
