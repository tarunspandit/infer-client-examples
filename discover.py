"""Print current Infer Low cost Responses routes or a client configuration."""

import argparse
import json
import math
import re
from datetime import datetime, timedelta, timezone
from urllib.request import Request, urlopen

BASE = "https://infer.flow7.org/v1"
PUBLIC = "https://infer.flow7.org/api/public/"
LABELS = {
    "gpt-6.3-astra": "GPT-6.3 Astra",
    "gpt-6.2-astra": "GPT-6.2 Astra",
    "gemini-4-neon": "Gemini 4 Neon",
}


def read_public(resource):
    request = Request(
        PUBLIC + resource,
        headers={
            "Accept": "application/json",
            "User-Agent": "InferClientExamples/1.0 (+https://github.com/tarunspandit/infer-client-examples)",
        },
    )
    with urlopen(request, timeout=15) as response:
        return json.load(response)


def check_live(data):
    if data["environment"] != "live" or data["simulated"] is not False:
        raise ValueError("Expected live data")
    updated = datetime.fromisoformat(data["updated_at"].replace("Z", "+00:00"))
    age = datetime.now(timezone.utc) - updated
    if not -timedelta(minutes=5) <= age <= timedelta(hours=1):
        raise ValueError("Check your clock and the public catalog timestamp")


def discover(catalog, status):
    check_live(catalog)
    check_live(status)
    if (
        catalog["live_available"] is not True
        or catalog["currency"] != "USD"
        or catalog["unit"] != "per_million_tokens"
    ):
        raise ValueError("No live USD token prices")
    healthy = {s["service"] for s in status["services"] if s["status"] == "operational"}
    routes = {}
    for model in catalog["models"]:
        slug = model["slug"]
        tier = model["tiers"].get("low-cost")
        if (
            not tier
            or tier["available"] is not True
            or model["kind"] != "exact"
            or slug not in healthy
            or re.search(r"(?:^|-)(?:image|nano-banana)(?:-|$)", slug, re.I)
            or model.get("runtime", {}).get("status", "operational") != "operational"
            or tier.get("generation") is not None
            or tier.get("request_usd") != 0
        ):
            continue
        runtime = tier["runtime"]
        if (
            runtime["status"] != "operational"
            or runtime["streaming"] is not True
            or runtime["responses_api"] is not True
            or runtime["tools"] is not True
            or runtime.get("image_generation")
            or runtime.get("video_generation")
        ):
            continue
        selector = tier["selector"]
        if (
            not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]*", slug)
            or selector != f"infer/{slug}:low-cost"
            or slug in routes
        ):
            raise ValueError("Invalid or ambiguous model ID")
        prices = [tier[f"{side}_per_million_usd"] for side in ("input", "output")]
        if not all(type(p) in (int, float) and math.isfinite(p) and p > 0 for p in prices):
            raise ValueError("Incomplete price pair")
        context = runtime.get("max_context_tokens")
        if context is None:
            context = model["runtime"].get("max_context_tokens")
        output = runtime.get("max_output_tokens") or model["runtime"].get("max_output_tokens")
        read = tier.get("cached_input_per_million_usd")
        write = tier.get("cache_write_per_million_usd")
        if write is None or (type(write) in (int, float) and write == 0):
            write = prices[0]
        if not all(type(p) in (int, float) and math.isfinite(p) and p >= 0 for p in (read, write)):
            continue
        routes[slug] = {
            "cost": {"input": prices[0], "output": prices[1], "cache": {"read": read, "write": write}},
            "max_output_tokens": output,
            "selector": selector,
            "input_per_million_usd": prices[0],
            "output_per_million_usd": prices[1],
            "max_context_tokens": context,
            "url": f"https://infer.flow7.org/models?model={slug}",
        }
    if not routes:
        raise ValueError("No eligible Low cost Responses routes")
    return routes


def config(slug, route, client):
    selector = route["selector"]
    label = LABELS.get(slug, slug) + " · Low cost"
    model_id = selector.removeprefix("infer/")
    if client == "llm":
        return (
            f'- model_id: "{selector}"\n'
            f'  model_name: "{selector}"\n'
            f'  api_base: "{BASE}"\n'
            "  api_key_name: infer\n  responses: true\n  supports_tools: true"
        )
    if client == "zed":
        context = route["max_context_tokens"]
        if type(context) is not int or context <= 0:
            raise ValueError("Zed requires a known context window")
        model = {
            "name": selector,
            "display_name": label,
            "max_tokens": context,
            "capabilities": {
                "tools": True,
                "images": False,
                "parallel_tool_calls": False,
                "chat_completions": False,
            },
        }
        provider = {"api_url": BASE, "available_models": [model]}
        return {"language_models": {"openai_compatible": {"infer": provider}}}
    doc = {"$schema": "https://opencode.ai/config.json", "model": selector}
    if client == "opencode":
        entry = {"name": label, "cost": route["cost"]}
        context, output = route["max_context_tokens"], route["max_output_tokens"]
        if all(type(x) is int and x > 0 for x in (context, output)):
            entry["limit"] = {"context": context, "output": min(context, output)}
        doc["providers"] = {
            "infer": {
                "name": "Infer by Flow7",
                "env": ["INFER_API_KEY"],
                "package": "@opencode/ai/providers/openai/responses",
                "settings": {"baseURL": BASE},
                "models": {model_id: entry},
            }
        }
    elif client == "opencode1":
        doc["provider"] = {
            "infer": {
                "npm": "@ai-sdk/openai",
                "name": "Infer by Flow7",
                "options": {"baseURL": BASE, "apiKey": "{env:INFER_API_KEY}"},
                "models": {model_id: {"id": selector, "name": label}},
            }
        }
    else:
        raise ValueError("Unknown client")
    return doc


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("slug", nargs="?", help="e.g. gpt-6.3-astra")
    parser.add_argument(
        "--format", default="list", choices=("list", "json", "opencode", "opencode1", "zed", "llm")
    )
    args = parser.parse_args()
    if not args.slug and args.format not in ("list", "json"):
        parser.error("Choose a model slug to generate a configuration")
    try:
        catalog = read_public("catalog")
        routes = discover(catalog, read_public("status"))
        if args.slug:
            if args.slug not in routes:
                parser.error("No eligible Low cost route for this model. Run without a slug to list.")
            routes = {args.slug: routes[args.slug]}
        if args.format == "list":
            print(f"USD per million tokens at {catalog['updated_at']}")
            print("Selector\tInput\tOutput\tDetails")
            for r in routes.values():
                print(
                    r["selector"],
                    r["input_per_million_usd"],
                    r["output_per_million_usd"],
                    r["url"],
                    sep="\t",
                )
            return
        if args.format == "json":
            output = {"updated_at": catalog["updated_at"], "models": routes}
        else:
            output = config(args.slug, routes[args.slug], args.format)
        print(output if isinstance(output, str) else json.dumps(output, indent=2, ensure_ascii=False))
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        parser.error(f"Could not generate a configuration. {error}")


if __name__ == "__main__":
    main()
