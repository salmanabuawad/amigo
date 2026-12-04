"""The three-layer answer engine (RAG upgrade, docs/RAG-ENGINE.md). Runs beside the current engine
(`mks/conversation.py`) and replaces it only when `MKS_ANSWER_ENGINE=layers` and the benchmarks say so.

  A  approved answers (reviewed answers, Smart FAQ)            no LLM          `answer.layer_a`
  B  structured rights records in 15 domains (rights_engine)   no LLM          `answer.layer_b`
  C  Haystack hybrid retrieval + local LLM, sentence-grounded  one LLM call    `answer.layer_c`

Haystack (haystack-ai 3.x, ollama-haystack, pgvector-haystack) is an optional dependency: `pip install ".[rag]"`.
"""
