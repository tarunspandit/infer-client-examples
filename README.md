# Infer by Flow7 client examples

Use [GPT-6.3 Astra](https://infer.flow7.org/models/gpt-6.3-astra?utm_source=github&utm_medium=referral&utm_campaign=infer-client-examples&utm_content=astra-prices) with OpenCode, Zed, Mastra, the LLM CLI, Python or JavaScript. [Infer by Flow7](https://infer.flow7.org/) accepts the full model ID `infer/gpt-6.3-astra:low-cost` at `https://infer.flow7.org/v1/responses`.

## Price a coding session before you switch

Use the [OpenCode cost calculator](https://infer.flow7.org/tools/opencode-cost?utm_source=github&utm_medium=referral&utm_campaign=infer-client-examples&utm_content=calculator) with an OpenCode 2 export or manual token counts. Your export stays in your browser. The [reproducible example](benchmark/) covers three small Python fixes, a measured local replay and a script that prices the six requests at current rates.

Download [OpenCode 2 settings](https://infer.flow7.org/downloads/opencode.json) or [Pi settings](https://infer.flow7.org/downloads/pi-models.json) for compatible live routes. Both files are generated from the current catalog when requested. Review and merge the models you want. Keep your other settings, default model and credentials. Refresh the file to pick up new releases and prices. The checked-in Astra example uses the December 16, 2026 snapshot.

## Check prices and availability without a key

From the repository root, run [discover.py](discover.py) with Python 3.9 or newer. It needs only the standard library.

```bash
python3 discover.py gpt-6.3-astra
python3 discover.py
python3 discover.py --format json
```

The first command shows Astra's current input and output prices in USD per million tokens. The others list eligible models or return the same data as JSON. For cache rates and other charges, follow the pricing link in the output. You can also look up [GPT-6.2 Astra](https://infer.flow7.org/models?model=gpt-6.2-astra) and [Gemini 4 Neon](https://infer.flow7.org/models/gemini-4-neon).

The script reads the public [catalog](https://infer.flow7.org/api/public/catalog) and [status](https://infer.flow7.org/api/public/status) each time. It lists operational Low cost routes with token prices, streaming, tools and Responses support. It never reads your API key, runs inference, writes configuration files or switches to a different route. It stops if either feed is over an hour old.

## Choose an example

| Client | Example | Get a current configuration |
| --- | --- | --- |
| [OpenCode 2](#use-the-models-in-opencode) | [opencode.json](opencode-2/opencode.json) | `python3 discover.py gpt-6.3-astra --format opencode` |
| [Zed](#use-astra-in-zed) | [settings.json](zed/settings.json) | `python3 discover.py gpt-6.3-astra --format zed` |
| [LLM CLI](#use-astra-with-the-llm-cli) | [extra-openai-models.yaml](llm/extra-openai-models.yaml) | `python3 discover.py gpt-6.3-astra --format llm` |
| [Mastra](#run-one-mastra-agent-step) | [agent.mjs](mastra/agent.mjs) | Defaults to `infer/gpt-6.3-astra:low-cost` |
| [JavaScript](#one-responses-request-with-javascript) | [responses.mjs](responses.mjs) | Set `INFER_MODEL` to a listed selector |
| [Python](#one-responses-request-with-python) | [responses.py](responses.py) | Set `INFER_MODEL` to a listed selector |

To use another eligible model, replace `gpt-6.3-astra` with its slug. For instance, `python3 discover.py gemini-4-neon --format zed` prints a Zed configuration. Review the output and merge the relevant entries into your settings. Preserve existing models and providers.

**Before sending a paid prompt**, [create an Infer account](https://infer.flow7.org/signup?utm_source=github&utm_medium=referral&utm_campaign=infer-client-examples&utm_content=quickstart), verify your email, add wallet credit (from $5) and create a key. Set a daily or monthly cap. Keep keys out of source control and browser code. Agent tasks can send multiple requests.

## Use the models in OpenCode

Check `opencode --version` first. Set `INFER_API_KEY` in the environment that launches OpenCode.

- **OpenCode 2** uses `providers.infer`. Merge the [OpenCode 2 example](opencode-2/opencode.json) and select `infer/gpt-6.3-astra:low-cost`. You can also use [Infer's configuration generator](https://infer.flow7.org/integrations/opencode?model=gpt-6.3-astra&route=low-cost&utm_source=github&utm_medium=referral&utm_campaign=infer-client-examples&utm_content=opencode#opencode-generator).
- **OpenCode 1** uses `provider.infer`. Run `python3 discover.py gpt-6.3-astra --format opencode1` for Astra 6.3. The [original example](opencode.json) keeps GPT-6 Astra and GPT-5.6 Sol. The model map omits the `infer/` prefix and each `id` preserves the full selector.

## Use Astra in Pi

Merge the entries you want into `providers.infer` in `~/.pi/agent/models.json`. Keep the literal `$INFER_API_KEY` reference and set the variable in your shell. You can generate just one model with [Infer Setup](https://infer.flow7.org/setup).

```bash
npx --yes https://infer.flow7.org/downloads/infer-setup-0.2.1.tgz export pi --model infer/gpt-6.3-astra:low-cost
```

To start a paid session after setup, run `pi --provider infer --model infer/gpt-6.3-astra:low-cost`.

## Use Astra in Zed

Merge [the Zed example](zed/settings.json) under `language_models.openai_compatible` in your user settings. Enter your Infer key in [Zed's provider settings](https://zed.dev/docs/ai/use-api-access#openai-compatible), then select **GPT-6.3 Astra · Low cost** in the agent panel. The configuration selects Responses and uses the catalog's context window. The generator skips configuration if that limit is unknown.

## Use Astra with the LLM CLI

Run `llm keys path` to find the directory containing your keys file. In that directory, add [this list item](llm/extra-openai-models.yaml) to `extra-openai-models.yaml`. Use a [version of LLM with Responses support](https://llm.datasette.io/en/stable/other-models.html#openai-compatible-models). The first command below checks registration locally. The second prompts for your key and stores it locally. The last sends a paid request.

```bash
llm models -m infer/gpt-6.3-astra:low-cost
llm keys set infer
llm -m infer/gpt-6.3-astra:low-cost --no-stream --no-log -o max_tokens 1024 "What is a regression test?"
```

## Run one Mastra agent step

The [Mastra example](mastra/agent.mjs) passes an [AI SDK model directly to Mastra](https://mastra.ai/models#custom-base-url). This lets you use the full Infer selector even if your local model picker has an older list. Use Node.js 22.13 or newer. Install the dependencies and run the offline tests first.

```bash
cd mastra
npm ci --ignore-scripts
npm test
```

For one **paid** request, set `INFER_API_KEY` and run the following command from `mastra/`. To try a different Low cost model, set `INFER_MODEL` to a full selector from `discover.py`.

```bash
node agent.mjs "What is a regression test?"
```

The sample creates a single-use agent. It permits one HTTP request, limits output to 1,024 tokens and stops waiting after 90 seconds. Check your wallet usage before trying again if the request times out.

## One Responses request with JavaScript

Use Node.js 22 or newer with `INFER_API_KEY` in your environment.

```bash
INFER_MODEL=infer/gpt-6.3-astra:low-cost node responses.mjs "What is a regression test?"
```

## One Responses request with Python

Use Python 3.9 or newer with `INFER_API_KEY` in your environment.

```bash
INFER_MODEL=infer/gpt-6.3-astra:low-cost python3 responses.py "What is a regression test?"
```

Both scripts send one non-streaming request with a 1,024-token output cap and a 90-second client timeout. Input and other applicable charges still apply. Check usage before retrying a timeout. The scripts never retry automatically. Both still default to `infer/gpt-6-astra:low-cost` if you omit `INFER_MODEL`. Set it to `infer/gpt-5.6-sol:low-cost` for Sol.

## Verify the example without spending credit

```bash
python3 -m unittest -v
node --test test_responses.mjs
```

The tests use local fixtures and mocked requests. They check the model IDs, configuration examples, output caps and error handling. They also check that unavailable routes are skipped.

## Sources and support

- [Current prices](https://infer.flow7.org/models) · [API documentation](https://infer.flow7.org/docs#responses) · [Wallet and refunds](https://infer.flow7.org/brief)
- Contact infer@flow7.org

The Infer team maintains these examples under the [MIT License](LICENSE). Each client is an independent project. Infer's service terms apply to API usage.
