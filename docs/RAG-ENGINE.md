# AMIGO layered answer engine

Status (2026-12-04): **live in production.** The AI node serving amigo.kortexd.com runs `MKS_ANSWER_ENGINE=layers`
(the operator's decision, after the retrieval benchmark below; the answer benchmark is not finished). The code default
stays `current`.
The audit that led here: [RAG-AUDIT-2026-12-04.md](RAG-AUDIT-2026-12-04.md).

## Layers

| Layer | What answers | Model calls | Code |
|---|---|---|---|
| A | Staff-approved answers: reviewed answers, Smart FAQ (unchanged from the current engine) | 0 | `mks/engine/answer.py: layer_a` |
| B | Structured rights records: 375 records in the 15 rights domains; conditions, amounts, documents, authority, official URL, verification date as data. Personal eligibility only from machine-readable conditions; otherwise "possibly applicable" | 0 | `mks/rights_engine.py` |
| C | Haystack hybrid retrieval over the records + one streamed local-model call, each sentence checked before it is sent | 1 | `mks/engine/` |

### Layer C, step by step

1. Language: `resolve_language` (regex / stop words; the resident's locked language wins). No model.
2. Rights domains: `rights_engine.domains_for` (per-language keywords). No model. Recorded in the trace; used as a
   search filter only when `MKS_RAG_DOMAIN_FILTER=true` (off: it lowered accuracy, see the benchmark).
3. Retrieval (Haystack pipeline): bge-m3 query embedding → `PgvectorEmbeddingRetriever` over all 375 records.
   Non-Hebrew questions are not translated by the model: bge-m3 is cross-lingual.
4. Optional, off by default (`MKS_RAG_KEYWORDS=true`): Hebrew keyword search (`HebrewKeywordRetriever`) fused with the
   vector results (weighted reciprocal rank fusion). Every keyword weight tested lowered accuracy.
5. Reranking: not used yet (no cross-encoder downloaded); to be benchmarked.
6. Minimum passages: `top_k` = 3 whole records (records are never split, so a condition never loses its benefit).
7. Generation: one `OllamaChatGenerator` call, streamed, temperature 0, at most 220 tokens, model kept loaded.
8. Grounding: each sentence is checked as it completes — every figure, phone, e-mail and link must appear in the
   record it cites (`grounding._grounded`), and the sentence must be in the resident's language — before it is sent.
   Ungrounded sentences are dropped (logged in the trace). The "may apply / decided by the authority" notice and the
   "under review" notice are added by code, never by the model.
9. Below `MKS_RAG_MIN_SCORE` similarity, no model call: "no knowledge". Model down or timing out: layer B answers
   with the best record's own text and source.

Follow-ups: the previous user question is added to the search text (no rewrite call).

Against the current engine: 1 model call instead of 2-4 (up to 8); no translation, rewrite or audit calls; text
streams sentence by sentence instead of arriving after the audit.

## Technology

| Piece | Version | Note |
|---|---|---|
| haystack-ai | 3.5 | The brief named Haystack 2.x; the current Ollama integration requires 3.x, so 3.5 (current stable) is used. |
| ollama-haystack | 7.2 | Local model runtime (`ollama serve`, 127.0.0.1:11434) |
| pgvector-haystack | 8.2 | Table `amigo_rights` in the knowledge service's own Postgres (HNSW, cosine) |
| Embeddings | bge-m3 (1024) | Served by Ollama (`MKS_EMBEDDING_MODEL=remote`), wrapped as Haystack components |
| LLM | Gemma 4 E4B / Mistral 7B | Chosen by the benchmark, not assumed (`MKS_RAG_MODEL`) |
| Docling | not adopted yet | The records are already structured; Docling is for new PDF sources and must first be benchmarked on Hebrew PDFs |

All AI runs locally. No cloud AI, no Docker.

## Configuration (`~/.config/amigo-kms/kms.env`)

```
MKS_ANSWER_ENGINE=layers          # default: current
MKS_RAG_MODEL=gemma4:e4b          # an Ollama model name
MKS_RAG_OLLAMA_URL=http://127.0.0.1:11434
MKS_RAG_TOP_K=3
MKS_RAG_MIN_SCORE=0.35
MKS_RAG_KEYWORDS=false            # keyword fusion (off: lowered accuracy)
MKS_RAG_DOMAIN_FILTER=false       # rights-domain search filter (off: lowered accuracy)
MKS_LLM_BASE_URL=http://127.0.0.1:11434/v1     # the current engine and the other model uses, through Ollama
MKS_LLM_MODEL=gemma4:e4b
MKS_EMBEDDING_MODEL=remote
MKS_EMBEDDING_BASE_URL=http://127.0.0.1:11434/v1
MKS_EMBEDDING_REMOTE_MODEL=bge-m3
```

## Install (on the AI node)

```bash
curl -fsSL https://ollama.com/install.sh | sh                 # needs sudo; runs as a system service
# without sudo (this node): the official archive in ~/.local/ollama, a user service ollama.service on 127.0.0.1:11434
# with OLLAMA_NO_CLOUD=1 and OLLAMA_KEEP_ALIVE=24h (ollama.com throttles one connection: fetch it in ranged pieces)
ollama pull bge-m3 && ollama pull gemma4:e4b                   # and/or: ollama pull mistral
~/.local/share/amigo-kms/venv/bin/pip install "haystack-ai>=3.5,<4" "ollama-haystack>=7.2,<8" "pgvector-haystack>=8.2,<9"
# or reinstall with the extra: uv pip install "$HOME/.local/share/amigo-kms/app[embeddings,voice,rag]"
```

The index (`amigo_rights`) is built and updated incrementally at API startup when `MKS_ANSWER_ENGINE=layers`:
only records whose text or metadata changed are re-embedded; removed records are deleted.

## Benchmark

```bash
python deploy/tools/benchmark_engines.py retrieval            # hit@1 / hit@3 / MRR per engine and language
python deploy/tools/benchmark_engines.py answers --model gemma4:e4b
python deploy/tools/benchmark_engines.py answers --model mistral --engines layers
```

Runs on a throw-away database under `--workdir`, never the node's knowledge base. Writes
`release_qa/benchmark/<run>/results.jsonl` and `summary.md`. The test set: `tests/eval/acceptance_cases.py`
(66 scenarios x 6 languages = 396 cases; `python3 tests/eval/build_acceptance.py` writes the review sheet
`release_qa/acceptance-review.csv`). Answer accuracy needs the reviewers' expected answers; the tool never infers it.

### Results, 2026-12-04 (bge-m3 via Ollama, 396 cases, `release_qa/benchmark/20261204-0931-retrieval`)

| engine | hit@1 | hit@3 | MRR | p50 ms |
|---|---|---|---|---|
| current (without its model translation step) | 52.3% | 72.2% | 0.608 | 38 |
| layers, hybrid + domain filter (first design) | 51.5% | 73.1% | 0.609 | 24 |
| layers, vector only, no filter (**now the default**) | 80.7% | 93.6% | 0.865 | 20 |

Keyword weights 0.1 / 0.2 / 0.3 gave hit@1 64.3% / 62.0% / 57.9%. The gold records were set by the test author, not yet
by the reviewers. Answer quality has not been benchmarked yet: in a 12-case trial the current engine answered nothing
through Ollama, which points to a test-setup problem, so that comparison is not valid.

## Switch over and roll back

Switch: set `MKS_ANSWER_ENGINE=layers`, then `systemctl --user restart amigo-kms-api`. Until the engine has built
its index and loaded the model, the current engine keeps answering.

Roll back: set `MKS_ANSWER_ENGINE=current` (or remove the line), then `systemctl --user restart amigo-kms-api`. Nothing
else changes: the current engine's tables, sources and caches are untouched by the new engine (it only adds the
`amigo_rights` table, which can be dropped: `DROP TABLE amigo_rights;`).

## Known limits

- Domain assignment of the 375 records is a rule (provider, category, explicit overrides) marked `proposed`;
  reviewers must confirm it. Domains 14 (military, 2 records) and 5 (education, 5 records) are thin.
- No record has machine-readable eligibility conditions yet, so layer B never computes personal eligibility.
- Record content is Hebrew; layer B's fallback answer shows Hebrew content with labels in the resident's language.
- Answers are only as good as the records: 115 of 375 are "partial" and none has completed independent review.
