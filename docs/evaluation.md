# Evaluation

Run `python -m unittest discover -s tests -v` from the repository root. The regression suite uses synthetic payment aggregates and local playbook documents. It requires no model credentials.

| Case | Expected behavior |
| --- | --- |
| UAE issuer approval decline | The weighted approval rate falls from 90.9% to 89.4%. The cross-border standard segment accounts for the full 1.5 percentage-point decline in the bundled fixture. |
| Segment enters or leaves the population | Report the approval rate for the absent period as unavailable and reconcile contributions to the portfolio change. |
| Market absent from the dataset | Report that diagnosis cannot continue with the requested market. |
| UAE playbook search | Return a citation that can be traced to the relevant document. |
| Target market has no applicable playbook | Surface the coverage gap and distinguish any cross-market material. |

For the interview demo, ask the same diagnosis question for a second market and open a cited source. Verify that the source supports the proposed action and that the agent labels possible causes as hypotheses when the dataset only establishes where the decline occurred. Once an LLM is integrated, track claim support, citation applicability, and latency across these same cases.
