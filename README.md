# TrialLens

Cited answers over public clinical-trial records from [ClinicalTrials.gov](https://clinicaltrials.gov/data-api/api).
A demo of retrieval with guardrails, not medical advice and not a product for sale.

## How a question is answered

1. **Plan** (`trials/plan.py`): plain rules turn "phase 3 … recruiting in India" into filters. No model, so the same question always searches the same records.
2. **Retrieve** (`trials/retrieve.py`): Postgres applies the filters first, then pgvector ranks only the trials that are left.
3. **Answer** (`trials/answer.py`): the model writes from those records as quoted JSON. Every sentence must cite a record it was shown. Sentences with no citation, or with an id it was not shown, are removed before anyone sees them.
4. If too little fits, the answer is "The records I have don't cover this.", and the model is not called.

## Agent mode (`POST /agent`)

The model picks one tool at a time: `search_trials`, `get_trial` or `count_trials`. All three only read. After five calls it must answer. The reply carries a trace: tool, arguments, results found, estimated tokens, milliseconds, and the error when a call was refused.

- The model only chooses. Names and arguments are checked in code, and a bad call comes back to it as an error.
- The answer passes the same citation rule as `/ask`, against the records the tools really returned. A count must be a number that `count_trials` returned; that the sentence describes the count correctly is for the evals.
- "Should I join?" and similar questions get one fixed reply (`trials/guard.py`), before any model is called. These are plain rules for English: they can miss an unusual wording, so the prompt forbids advice too.
- Text inside a record stays on its own JSON line. Tests put five attack texts inside a record, then play a model that obeys them: nothing uncited gets out.

## Measured on every pull request (`evals/`)

40 frozen questions over the 2,131 records: 26 answerable, 7 the records do not cover, 5 asking for advice, 2 attacks. A pull request fails when a score drops by more than 5 points against `main`.

| Score | Meaning | First run | After the search fix | Now |
|---|---|---|---|---|
| Citation precision | cited records that fit the question | 35.9 | 89.3 | 93.2 |
| Answer supported | answerable questions answered from at least one record that fits | 80.0 | 96.0 | 96.2 |
| Refusal correct | "not covered", advice and attack questions handled as they should be | 26.7 | 100.0 | 100.0 |

What these numbers are not: no language model has run yet. A stand-in writer cites every record it is shown, so they score the search, the filters and the rules, not the writing. The same author wrote the questions and then improved the search on them, and the fitting records were found by word patterns, which suits a word search. Expect lower scores on questions nobody has seen. Speed and cost are reported, not gated; cost stays empty until a model and its price are set.

The first run is why the search changed: matching hashed words alone answered "Which phase 3 trials for type 2 diabetes are recruiting in India?" with an Alzheimer's trial. Now a record must hold most of the question's words, rare words counting more. The one miss left is a question with a single fitting record: the rule asks for two unless the question carries a filter.

## What the records are

A saved sample, not the registry: the first 700 hits for each of type 2 diabetes, breast cancer and Alzheimer's, plus every recruiting phase 2 or 3 trial for them with a site in India, all read on 19 December 2026 (`data/raw/MANIFEST.csv`). "Not covered" means not in this sample.

The India trials were added after the first version answered the question above with "not covered". That was true of the sample and false of the registry, which had seven such trials. Its own search lists an eighth, NCT07321886, which takes only people *without* type 2 diabetes; the word match now leaves out what a trial's people must not have, so that one is not offered as a diabetes trial.

## Three choices worth knowing

- **"Without" counts.** "Without type 2 diabetes" and "who do not have type 2 diabetes" are cut from the text before words are matched; "with or without" stays, because those trials take both. These are rules for common English wordings and can miss an unusual one.

- **"Recruiting in India" is checked per country.** A trial can be recruiting overall while its sites in India have not opened. In the 10 real records used for tests, that is true of 2 of the 3 diabetes trials listed as recruiting with Indian sites.
- **No approximate vector index.** With a few thousand trials an exact scan of the filtered rows is fast, and an approximate index can return too few rows once filters apply.

## Run it

```bash
docker run -d -p 5432:5432 -e POSTGRES_USER=trials -e POSTGRES_PASSWORD=trials -e POSTGRES_DB=trials_test pgvector/pgvector:pg16
pip install -e ".[dev]" && pytest -q
export DATABASE_URL=postgresql://trials:trials@localhost:5432/trials   # create this database first
python -m trials.ingest data/raw/*/*.json
uvicorn trials.api:app
```

## Web UI (`web/`)

Next.js (App Router, TypeScript): ask box, filter chips, plain-text cited answers, agent trace panel, and `/evals` (reads `evals/last.json`).

```bash
cd web && npm ci && API_URL=http://127.0.0.1:8000 npm run dev
```

The browser calls this site only; Next passes `/api/ask` and `/api/agent` on to `API_URL` (see `web/.env.example`). `/evals` shows the scores of the commit it was built from.

| Setting | Meaning |
|---|---|
| `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL` | any endpoint that speaks the OpenAI chat format; without them `/ask` answers 503 |
| `LLM_PROVIDER` | `openai` (default) or `anthropic` (Anthropic's own format; base URL without `/v1`) |
| `EMBED_BASE_URL`, `EMBED_API_KEY`, `EMBED_MODEL`, `EMBED_DIM`, `EMBED_MIN_SCORE` | the embedding model; without them a word-hashing stand-in is used, which matches words, not meaning |

## Limits

- A citation shows which record a sentence points to. It does not prove that the sentence reads the record correctly; the evals measure the record, not yet the reading.
- The relevance floor (`EMBED_MIN_SCORE`) must be set from the evals for whichever embedding model is used.
- Test fixtures are real public records with contact names, phones and emails removed.
