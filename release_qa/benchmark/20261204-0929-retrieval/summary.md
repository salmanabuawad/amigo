# Engine benchmark (retrieval), 2026-12-04 09:31 UTC

Cases: 396. Embedder: remote. Answer accuracy is not judged here (reviewers: release_qa/acceptance-review.csv).

| engine | hit@1 | hit@3 | MRR | p50 ms | p95 ms |
|---|---|---|---|---|---|
| current | 52.3% | 72.2% | 0.608 | 37 | 51 |
| layers | 51.5% | 73.1% | 0.609 | 24 | 52 |
| layers_nofilter | 49.4% | 73.4% | 0.597 | 25 | 146 |
| layers_vector_only | 77.2% | 90.4% | 0.831 | 20 | 23 |

hit@3 by language:

| engine | am | en | es | fr | he | ru |
|---|---|---|---|---|---|---|
| current | 68% | 58% | 74% | 68% | 95% | 70% |
| layers | 68% | 68% | 70% | 74% | 82% | 75% |
| layers_nofilter | 67% | 68% | 79% | 74% | 82% | 70% |
| layers_vector_only | 79% | 91% | 91% | 91% | 96% | 93% |
