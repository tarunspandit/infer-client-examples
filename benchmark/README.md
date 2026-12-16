# How much would three OpenCode fixes cost?

This is a local replay with fixed patches. OpenCode 2.5.1 sends two requests per task to a loopback server. The server returns a patch tool call and then a short completion message. Every regression test failed before its patch and passed after it. No real model generated the patches or incurred charges.

| Task | Input | Output | Local elapsed time | Test |
| --- | ---: | ---: | ---: | --- |
| Exact page boundaries | 10,192 | 58 | 0.609 s | Passed |
| Deduplication in insertion order | 10,144 | 52 | 0.596 s | Passed |
| Half-open interval overlap | 10,235 | 81 | 0.605 s | Passed |

## GPT-6.3 Astra price comparison

Estimated USD for the same six requests at [Infer](https://infer.flow7.org/models/gpt-6.3-astra) prices sampled on December 16, 2026 at 05:38 UTC.

| Route | Pagination | Duplicates | Intervals | Total |
| --- | ---: | ---: | ---: | ---: |
| Low cost | $0.009889 | $0.009821 | $0.010011 | $0.029721 |
| Balanced | $0.012803 | $0.012717 | $0.012961 | $0.038481 |
| Stable | $0.037057 | $0.036806 | $0.037516 | $0.111379 |
| Official API | $0.104820 | $0.104040 | $0.106400 | $0.315260 |

[Compare your own session in your browser](https://infer.flow7.org/tools/opencode-cost?utm_source=github&utm_medium=referral&utm_campaign=infer-client-examples&utm_content=replay) or [get the OpenCode configuration](https://infer.flow7.org/integrations/opencode?model=gpt-6.3-astra&route=low-cost#opencode-generator). Estimates use each request's input and output prices, rounded up to the nearest microdollar before summing. Cache and reasoning counts are zero here.

## Reproduce

Use Python 3.10 or newer and run these commands from the repository root. The first command only needs the standard library. It reads the current public prices for [the saved counts](results.json). An optional model slug selects another model.

```sh
python3 benchmark/price.py gpt-6.3-astra
```

For the local replay, install OpenCode 2.5.1 and use an isolated Python environment.

```sh
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install tiktoken==0.7.0
python3 benchmark/replay.py --opencode "$(command -v opencode)" > .venv/infer-replay.json
python3 benchmark/price.py --results .venv/infer-replay.json
```

[The harness](replay.py) starts a fresh temporary project per task and uses a dummy key. No account or Infer credentials are required. The tokenizer may download its vocabulary on first use. We count the compact JSON of instructions, input and tool definitions with `o200k_base`, then count patch arguments and final text. Machine paths and tool metadata can change token counts. Elapsed time includes local CLI startup and tool execution.

These tests measure whether OpenCode applies each reference patch. They cannot measure model quality, network latency, exact provider tokenization or the number of attempts a live model would need. For real charges see your receipt. [Earlier paid integration checks](https://infer.flow7.org/notes/codex-opencode-live-responses-record) cover other versions.
