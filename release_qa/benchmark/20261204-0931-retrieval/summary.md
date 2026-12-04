# Engine benchmark (retrieval), 2026-12-04 09:33 UTC

Cases: 396. Embedder: remote. Answer accuracy is not judged here (reviewers: release_qa/acceptance-review.csv).

| engine | hit@1 | hit@3 | MRR | p50 ms | p95 ms |
|---|---|---|---|---|---|
| current | 52.3% | 72.2% | 0.608 | 38 | 50 |
| layers | 51.5% | 73.1% | 0.609 | 24 | 50 |
| layers_nofilter | 49.4% | 73.4% | 0.597 | 25 | 147 |
| layers_vector_only | 77.2% | 90.4% | 0.831 | 19 | 24 |
| layers_vector_nofilter | 80.7% | 93.6% | 0.865 | 20 | 24 |
| layers_kw10 | 64.3% | 82.7% | 0.722 | 21 | 46 |
| layers_kw20 | 62.0% | 79.2% | 0.694 | 21 | 45 |
| layers_kw30 | 57.9% | 78.7% | 0.672 | 21 | 45 |

hit@3 by language:

| engine | am | en | es | fr | he | ru |
|---|---|---|---|---|---|---|
| current | 68% | 58% | 74% | 68% | 95% | 70% |
| layers | 68% | 68% | 70% | 74% | 82% | 75% |
| layers_nofilter | 67% | 68% | 79% | 74% | 82% | 70% |
| layers_vector_only | 79% | 91% | 91% | 91% | 96% | 93% |
| layers_vector_nofilter | 84% | 96% | 96% | 93% | 96% | 95% |
| layers_kw10 | 74% | 81% | 86% | 82% | 93% | 81% |
| layers_kw20 | 70% | 77% | 77% | 79% | 91% | 81% |
| layers_kw30 | 70% | 77% | 77% | 75% | 89% | 82% |
