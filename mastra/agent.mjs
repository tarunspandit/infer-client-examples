import { createOpenAI } from '@ai-sdk/openai';
import { Agent } from '@mastra/core/agent';
import { Mastra } from '@mastra/core/mastra';
import { pathToFileURL } from 'node:url';

const baseURL = 'https://infer.flow7.org/v1';
const defaultModel = 'infer/gpt-6.3-astra:low-cost';

// Pass a model object directly so this also works before a registry refresh.
export function createInferAgent(env = process.env, transport = globalThis.fetch) {
  const apiKey = env.INFER_API_KEY?.trim();
  if (!apiKey) throw new Error('Set INFER_API_KEY before running a paid request.');
  const model = env.INFER_MODEL ?? defaultModel;
  if (!/^infer\/[a-zA-Z0-9][a-zA-Z0-9._-]*:low-cost$/.test(model)) {
    throw new Error('Use a full Low cost selector from discover.py.');
  }
  // A single-use transport keeps retries from issuing a second paid request.
  let sent = false;
  const infer = createOpenAI({
    baseURL,
    apiKey,
    fetch: async (url, options) => {
      if (sent) throw new Error('This example only permits one request.');
      sent = true;
      return transport(url, { ...options, redirect: 'error' });
    },
  });
  const agent = new Agent({
    id: 'infer-example',
    name: 'Infer example',
    instructions: 'Answer the question in one concise sentence.',
    model: infer.responses(model),
    maxRetries: 0,
  });
  const mastra = new Mastra({ agents: { infer: agent }, logger: false });
  return mastra.getAgent('infer');
}

export async function ask(agent, prompt) {
  const result = await agent.generate(prompt, {
    maxSteps: 1,
    modelSettings: { maxOutputTokens: 1024, maxRetries: 0 },
    providerOptions: { openai: { store: false } },
    abortSignal: AbortSignal.timeout(90_000),
  });
  if (!result.text?.trim()) throw new Error('No answer returned.');
  return result.text;
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const prompt = process.argv.slice(2).join(' ').trim();
  if (!prompt || !process.env.INFER_API_KEY?.trim()) {
    console.error('Set INFER_API_KEY and pass a prompt to node agent.mjs.');
    process.exitCode = 2;
  } else {
    try {
      console.log(await ask(createInferAgent(), prompt));
    } catch {
      console.error('Check the selector, key and wallet usage before retrying.');
      process.exitCode = 1;
    }
  }
}
