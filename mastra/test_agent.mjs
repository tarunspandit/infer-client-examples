import assert from 'node:assert/strict';
import test from 'node:test';
import { ask, createInferAgent } from './agent.mjs';

test('a missing Infer key cannot fall back to a different API key', () => {
  assert.throws(() => createInferAgent({ OPENAI_API_KEY: 'unused' }), /INFER_API_KEY/);
  assert.throws(() => createInferAgent({ INFER_API_KEY: ' ', OPENAI_API_KEY: 'unused' }), /INFER_API_KEY/);
});

test('rejects a different route before sending', () => {
  assert.throws(() => createInferAgent({ INFER_API_KEY: 'offline', INFER_MODEL: 'infer/x:official' }), /selector/);
});

for (const override of [undefined, 'infer/gpt-6.2-astra:low-cost']) {
  test('one bounded Responses request for ' + (override ?? 'Astra 6.3'), async () => {
    const requests = [];
    const model = override ?? 'infer/gpt-6.3-astra:low-cost';
    const agent = createInferAgent({
      INFER_API_KEY: 'offline', OPENAI_API_KEY: 'unused', INFER_MODEL: override,
    }, async (url, options) => {
      requests.push({ url: String(url), options, body: JSON.parse(options.body) });
      return Response.json({
        id: 'resp_test', object: 'response', status: 'completed', model, created_at: 1,
        output: [{ type: 'message', id: 'msg_test', role: 'assistant', status: 'completed',
          content: [{ type: 'output_text', text: 'Example answer.', annotations: [] }] }],
        usage: { input_tokens: 10, output_tokens: 4, total_tokens: 14 },
      });
    });
    assert.equal(await ask(agent, 'What is a regression test?'), 'Example answer.');
    assert.equal(requests.length, 1);
    const { url, options, body } = requests[0];
    assert.equal(url, 'https://infer.flow7.org/v1/responses');
    assert.equal(options.method, 'POST');
    assert.equal(new Headers(options.headers).get('authorization'), 'Bearer offline');
    assert.equal(options.redirect, 'error');
    assert.equal(body.model, model);
    assert.equal(body.max_output_tokens, 1024);
    assert.equal(body.store, false);
  });
}

test('a transient HTTP failure makes one attempt', async () => {
  let calls = 0;
  const agent = createInferAgent({ INFER_API_KEY: 'offline' }, async () => {
    calls += 1;
    return Response.json({ error: { message: 'Offline fixture' } }, { status: 503 });
  });
  await assert.rejects(ask(agent, 'Will this request retry?'));
  assert.equal(calls, 1);
});
