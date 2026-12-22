# TrialLens

Cited answers over public clinical-trial records from [ClinicalTrials.gov](https://clinicaltrials.gov/data-api/api).
A demo of retrieval with guardrails, not medical advice and not a product for sale.

## How a question is answered

1. **Plan** (`trials/plan.py`): plain rules turn "phase 3 … recruiting in India" into filters. No model, so the same question always searches the same records.
2. **Retrieve** (`trials/retrieve.py`): Postgres applies the filters first, then pgvector ranks only the trials that are left.
3. **Answer** (`trials/answer.py`): the model writes from those records as quoted JSON. Every sentence must cite a record it was shown. Sentences with no citation, or with an id it was not shown, are removed before anyone sees them. A sentence that starts with a record's id ("NCT… tests …") cites that record; the brackets are added.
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

**With a real model, once, on 20 December 2026** (K2-Horizon 375B, same 40 questions, same word search): citation precision 99.2, answer supported 96.2, refusal correct 100.0; 19 of 20 answers within 24 seconds. That is one run of one model, not a gate.

What the table is not: it is the gate in CI, where no language model runs. A stand-in writer cites every record it is shown, so they score the search, the filters and the rules, not the writing. The same author wrote the questions and then improved the search on them, and the fitting records were found by word patterns, which suits a word search. Expect lower scores on questions nobody has seen. Speed and cost are reported, not gated; cost stays empty until a model and its price are set.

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

## The live demo (`deploy/`)

Docker Compose behind Traefik: Postgres, the API and the pages; only the pages are reachable from outside. The saved records are loaded at the first start. `ASK_DAILY_PER_VISITOR` and `ASK_DAILY_TOTAL` cap the questions a day (40 and 300 there, no cap when unset), so strangers cannot run up the model's bill. The count is kept in memory; no address is stored.

## How this would run on AWS, and why (`infra/aws/`, never applied)

A design written as Terraform. CI checks its format and validates it against the provider's schema; that does not prove it would deploy. No AWS account was used.

```
person -> CloudFront (HTTPS) -> load balancer -> web (Fargate) -> api (Fargate) -> Postgres + pgvector (RDS)
                                                                        |-> language model, through the NAT gateway
raw records: S3      keys: Secrets Manager      logs: CloudWatch, 30 days
```

- **One database, not a vector service.** Filters must run before the vectors are compared, and Postgres does both in one query. A separate vector store would earn its place at millions of chunks, not at a few thousand trials.
- **Fargate, not Lambda.** An agent answer waits on up to six model calls; a container that waits is simpler than a function billed while it waits. At a handful of questions a day Lambda would be cheaper.
- **Only CloudFront and the load balancer face the internet.** Web, API and database have no public address, and each accepts connections only from the one before it.
- **The model key is never in code or state:** Terraform makes an empty secret and a person fills it. The database password is in the state, so the state must be guarded like a secret.
- **Scaling:** each service goes from one copy to four at 60 % CPU. The first real limit is the model's rate, not the CPU.

**Cost at 1,000 questions a day: about US$125 a month before the model**, from AWS's public price list for Mumbai, read on 19 December 2026 (730 hours, no tax, no free tier):

| Part | US$ a month |
|---|---|
| NAT gateway | 41 |
| Database, db.t4g.small, 20 GB, one zone | 33 |
| Load balancer, with one capacity unit | 23 |
| Two Fargate services, ARM, 0.75 vCPU and 1.5 GB together | 16 |
| Three public IPv4 addresses | 11 |
| Two secrets | 1 |

CloudFront, S3, logs and traffic are left out: small at this size, not measured. The model is left out because none has been measured yet. These are fixed costs: ten questions a day cost the same. The NAT gateway is the first saving, a third of the bill: for a demo, the services could sit in public subnets behind the same rules.

**What changes for a pharma client or patient data**

- `production = true`: a standby database in a second zone, two copies of each service, deletion protection.
- HTTPS inside too: today CloudFront talks to the load balancer over plain HTTP, which is fine for public records and not for patient data.
- The model is reached over a private link under a signed data agreement, or runs in the client's own account. No record leaves the network otherwise.
- An audit row for every answer that cannot be changed: who asked, which records and versions were used, the model, the words shown. Validation documents for a GxP setting are work of their own, not a switch.
- Sign-in and roles. The daily question cap counts inside one process, so with several copies it would move to the database or to AWS WAF.

## Limits

- A citation shows which record a sentence points to. It does not prove that the sentence reads the record correctly; the evals measure the record, not yet the reading.
- The relevance floor (`EMBED_MIN_SCORE`) must be set from the evals for whichever embedding model is used.
- Test fixtures are real public records with contact names, phones and emails removed.
