# Retrieval and workflow evaluation

`cases.json` contains 25 synthetic cases:

- 23 factual questions with an expected source document;
- 2 explicit human-handoff cases used to check routing and proposed actions.

Run the reproducible report with a real Chinese embedding model:

```powershell
$env:HF_ENDPOINT = "https://hf-mirror.com"
..\.venv\Scripts\python evaluation\run_eval.py --embedding fastembed --k 5
```

`run_eval.py` overwrites `summary.json`. The report compares document-level
Recall@5 and MRR@5 for lexical, vector, and hybrid retrieval. It also checks
order extraction, whether an action is proposed, and citation coverage across
workflow cases.

The `hash` backend exists only for offline tests. It is not a semantic model
and must not be presented as a semantic baseline. The current corpus is small
and synthetic, so these metrics are regression evidence rather than a
production quality estimate.
