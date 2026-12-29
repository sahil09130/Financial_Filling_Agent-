# Evaluation

- `questions.csv`: the 50 questions on the real Infosys reports. **Empty until the PDFs are in
  `data/raw/`**: proposed answers and page numbers are only written from the real documents.
- `demo_questions.csv`: 15 questions on the synthetic demo reports, to test the runner.

Only rows with status `VERIFIED` are scored. To verify a row, open the PDF at the listed page,
check the answer, value, unit and basis, then change `UNVERIFIED` to `VERIFIED`.

| Column | Meaning |
|---|---|
| `value`, `unit` | the number asked for, if the answer is a single number |
| `tolerance` | allowed absolute difference; blank means 0.01 |
| `pages` | PDF page positions, `;` separated; retrieving or citing any one counts |
| `split` | `dev` for tuning, `test` held back |

## Scores

- **hit@k, MRR**: was an expected page retrieved, and how high. No LLM calls.
- **number_exact_match**: value within tolerance and same unit.
- **refusal_accuracy** / **false_refusal_rate**: refusing unanswerable / answerable questions.
- **clarification_rate**: how often the agent asks the user something back.
- **citation_accuracy**: of answered questions, how many cite an expected page.
- **faithfulness, context_precision, context_recall** (`--ragas`): judged by a second model.

`compare_retrieval.py` adds each retrieval improvement in turn and prints the page scores after
each one, with no LLM calls.

```
export RAW_DIR=data/demo PROCESSED_DIR=data/processed/demo
uv run python eval/run_eval.py --questions eval/demo_questions.csv --include-unverified --split all            # the agent
uv run python eval/run_eval.py --questions eval/demo_questions.csv --include-unverified --split all --pipeline simple
uv run python eval/compare_retrieval.py --questions eval/demo_questions.csv --include-unverified
```
