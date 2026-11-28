# Evaluation

Run from the repository root after installing the project dependencies.

```sh
python -m unittest discover -s tests -v
python -m payments_consulting.evaluation
```

The report compares the deterministic baseline with LangGraph driven by a scripted planner. Both modes use the same fixture and playbook corpus, without credentials or a model server. The script calls the same tools as the live planner and asks for a second, narrower segment breakdown on the UAE case.

| Case | Expected behavior |
| --- | --- |
| UAE issuer approval decline | The weighted rate drops from 90.9% to 89.4%. The change is driven by a decline within the cross-border standard segment. The agent requests a cross-border breakdown. |
| Saudi issuer approval decline | The same headline decline is driven by a change in transaction mix. The report cites the global playbook and flags the lack of Saudi-specific material. |
| Segment enters or leaves the population | Report its approval rate for the absent period as unavailable. Reconcile contributions to the portfolio change. |
| Market absent from the dataset | Stop before contacting the planner. |
| No matching playbook | Surface the gap and leave playbook recommendations empty. |
| Missing decline codes | Keep possible causes as hypotheses and request additional evidence. |
| Tampered brief | Flag an incorrect number even when its original citation was retained, and flag a citation from another market. |

Each report row includes binary checks for weighted rates, arithmetic reconciliation, the dominant driver, expected citations, local source coverage, and brief verification. Agent rows also report tool calls. Elapsed time is recorded in milliseconds to help compare modes. Any failing row gives the command a nonzero exit code.

## Model-backed run

With the model provider configured as shown in the README:

```sh
python -m payments_consulting.evaluation --live
```

This adds a live-model row for each market. Model-selected queries can vary across runs, so repeat this evaluation before the interview and inspect the tool calls alongside the results. For a live demonstration, open an original cited excerpt and confirm that it supports the recommendation. Review the hypotheses and data requests before treating the brief as client-facing.
