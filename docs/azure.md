# Azure integration interfaces

## Planner

The graph accepts a `Planner` callable. It receives the current case and prior tool events and returns a tool name and argument. It can use local Ollama or Azure OpenAI via `planner_from_env()`.

For Azure, set `PAYMENTS_MODEL_PROVIDER=azure`, `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_DEPLOYMENT`, and `AZURE_OPENAI_API_KEY`. Choose a deployment with JSON object output. The adapter uses the [Microsoft Foundry Chat Completions v1 endpoint](https://learn.microsoft.com/en-us/rest/api/aifoundry/azureopenai/chat).

## Retrieval

The graph and dashboard accept a `retriever(question, market)` callable. The local implementation searches the bundled playbooks. An Azure adapter can be bound with `functools.partial(application, retriever=azure_retriever)` at server setup, with no changes to the graph or dashboard UI. The baseline remains local for reproducible comparisons.

The Azure adapter should use a market-or-global filter on an index with stable document IDs, market, title, excerpt, actions and a vector field. Map results to the same contract as `playbook.retrieve`: `market`, `status`, `sources`, `actions`, and `gaps`. Retain action-to-source references. Return a coverage gap when only global matches exist. [Azure AI Search hybrid queries](https://learn.microsoft.com/en-us/azure/search/hybrid-search-how-to-query).

Before switching backends, run the UAE and Saudi cases against a test index. Verify that foreign-market entries never enter the trace or brief, every recommendation cites a returned document, and an empty result produces an evidence gap. Then compare the measured latency against the local run.
