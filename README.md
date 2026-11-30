# Smart Contract Auditor
CSCI 435 Final Project. Team 13: Adil Tatiyev and Ulan Mustafin.

We created LLM-based Solidity vulnerability benchmarking program. It checks reentrancy and integer overflow.

Where you can use it - for example to compare LLM findings with labeled contracts or Slither.

**Tech Stack that we used:** Python 3.11, Anthropic, Gemini, OpenRouter, Slither, pytest.

## How to run it:

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e '.[dev]'
python -m pytest -q
python -m smart_contract_auditor run --offline
python -m smart_contract_auditor analyse
```

`run --offline` uses stored model responses.

## AI use disclosure

Generative-AI tools (GitHub Copilot and chat assistants) were used for discussion about implementation and overall architecture and writing/editing support. Our team reviewed all the suggestions and then we made a decision on how and what to implement.

```sh
printf 'ANTHROPIC_API_KEY=...\n' > .env
python -m smart_contract_auditor run
```

```sh
python -m smart_contract_auditor baseline
```
