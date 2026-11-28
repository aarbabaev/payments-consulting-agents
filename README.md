# Payments Consulting Agents

A Python portfolio project for diagnosing issuer payment performance and retrieving market-specific consulting playbooks. All transaction aggregates and playbooks in this repository are synthetic.

## Run the local demo

From the repository root with Python 3.11 or later:

```sh
python -m payments_consulting.dashboard
```

Open http://127.0.0.1:8080. Run the default question for the UAE, then switch to Saudi Arabia. Both fixtures have a 1.5 percentage-point approval decline. The UAE case is driven by a decline within a segment. The Saudi case is driven by a change in transaction mix and illustrates a gap in local playbook coverage.

## Current implementation

- **Diagnosis** calculates weighted approval rates and decomposes change into within-segment rate and transaction-mix effects.
- **Playbook retrieval** ranks applicable passages and links investigation actions to source excerpts.
- **Dashboard** shows segment contributions, recommended actions, and gaps in evidence.

This first milestone uses deterministic Python and lexical retrieval. The next milestone adds model-directed orchestration, bounded SQL analysis, and an evidence-backed consulting brief. See the [GitHub Issues](https://github.com/aarbabaev/payments-consulting-agents/issues) for scope and acceptance criteria. Future Azure integration will use a replaceable retrieval adapter. The demo runs locally without external services.

## Run checks

```sh
python -m unittest discover -s tests -v
```

See the [evaluation plan](docs/evaluation.md) for demo cases and expected behavior.
