import assert from "node:assert/strict";
import test from "node:test";
import { buildMessages, postChat, readChatStream } from "./app.js";

const bytes = new TextEncoder();
const finish = 'data: {"choices":[{"delta":{},"finish_reason":"stop"}]}\n\n';
const done = "data: [DONE]\n\n";

function fragmentedStream(input) {
  const encoded = bytes.encode(input);
  let offset = 0;
  return new ReadableStream({
    pull(controller) {
      if (offset === encoded.length) {
        controller.close();
        return;
      }
      controller.enqueue(encoded.slice(offset, ++offset));
    },
  });
}

test("delivers a delta while the stream is still open", async () => {
  let writer;
  const stream = new ReadableStream({ start(controller) { writer = controller; } });
  const firstDelta = Promise.withResolvers();
  const result = readChatStream(stream, { onDelta: firstDelta.resolve });
  writer.enqueue(bytes.encode('data: {"choices":[{"delta":{"content":"你好"}}]}\n\n'));
  assert.equal(await firstDelta.promise, "你好");
  writer.enqueue(bytes.encode(finish + done));
  assert.equal(await result, "stop");
});

test("handles every byte boundary, multi-line JSON, mixed line endings, comments and usage", async () => {
  const stream = fragmentedStream(
    ': heartbeat\r\n\r\n' +
    'data: {"choices":[{"delta":{"role":"assistant"},"finish_reason":null}]}\r\n\r\n' +
    'event: message\r\n' +
    'data: {"choices":[\r\n' +
    'data: {"delta":{"content":"野兔🐇"},"finish_reason":null}]}\r\n\r\n' +
    'data: {"choices":[{"delta":{"content":"\u3002"}}]}\r\r' +
    finish +
    'data: {"choices":[],"usage":{"prompt_tokens":8,"completion_tokens":3,"total_tokens":11}}\r\n\r\n' +
    done
  );
  const chunks = [];
  const usage = [];
  assert.equal(await readChatStream(stream, {
    onDelta: (chunk) => chunks.push(chunk),
    onUsage: (value) => usage.push(value),
  }), "stop");
  assert.deepEqual(chunks, ["野兔🐇", "。"]);
  assert.deepEqual(usage, [{ prompt_tokens: 8, completion_tokens: 3, total_tokens: 11 }]);
});

test("preserves received text and rejects a stream error", async () => {
  let text = "";
  const stream = fragmentedStream(
    'data: {"choices":[{"delta":{"content":"部分"}}]}\n\n' +
    'data: {"error":{"message":"模型故障"}}\n\n'
  );
  await assert.rejects(readChatStream(stream, { onDelta: (chunk) => { text += chunk; } }), /模型故障/);
  assert.equal(text, "部分");
});

test("requires both a normal finish and a complete DONE frame", async () => {
  for (const incomplete of [finish, done, finish + done.trimEnd()]) {
    await assert.rejects(readChatStream(fragmentedStream(incomplete)), /结束/);
  }
});

test("requires valid JSON and UTF-8", async () => {
  await assert.rejects(readChatStream(fragmentedStream("data: broken\n\n")), /JSON/);
  const invalid = new ReadableStream({
    start(controller) { controller.enqueue(new Uint8Array([0xff])); controller.close(); },
  });
  await assert.rejects(readChatStream(invalid), /UTF-8/);
});

test("builds retry context from earlier completed pairs and the selected question", () => {
  const turn = (question, text, status) => ({ question, attempts: [{ text, status }] });
  const turns = [
    turn("你是谁？", "我是野兔。", "completed"),
    turn("你在哪里？", "正在", "stopped"),
    turn("你几岁？", "不", "error"),
    turn("你会写作吗？", "会。", "completed"),
    turn("写一篇作文。", "春", "generating"),
  ];
  assert.deepEqual(buildMessages(turns, 4), [
    { role: "user", content: "你是谁？" },
    { role: "assistant", content: "我是野兔。" },
    { role: "user", content: "你会写作吗？" },
    { role: "assistant", content: "会。" },
    { role: "user", content: "写一篇作文。" },
  ]);
  assert.deepEqual(buildMessages(turns, 2), [
    { role: "user", content: "你是谁？" },
    { role: "assistant", content: "我是野兔。" },
    { role: "user", content: "你几岁？" },
  ]);
});

test("sends only supported request fields and reports HTTP protocol errors", async () => {
  const controller = new AbortController();
  const messages = [{ role: "user", content: "你好" }];
  let observed;
  const request = async (url, init) => {
    observed = { url, init };
    return new Response(JSON.stringify({ error: { message: "上下文超限" } }), {
      status: 400,
      headers: { "Content-Type": "application/json" },
    });
  };
  await assert.rejects(postChat({
    baseURL: "/v1", key: "temporary", model: "local", messages, signal: controller.signal,
  }, request), /HTTP 400.*上下文超限/);
  assert.equal(observed.url, "/v1/chat/completions");
  assert.equal(observed.init.signal, controller.signal);
  assert.equal(observed.init.headers.Authorization, "Bearer temporary");
  assert.deepEqual(JSON.parse(observed.init.body), {
    model: "local", messages, stream: true, temperature: 0, max_completion_tokens: 128,
    stream_options: { include_usage: true, include_metrics: true },
  });
});

test("normalizes all request roles without rewriting stored raw answers or tool JSON", async () => {
  const tool = '{"call_id":"c1","name":"add","arguments":{"a":2,"b":3}}';
  const turns = [
    { question: "【对话】你好【作文】", attempts: [{ text: "【推理】" + tool + "【工具】", status: "completed" }] },
    { question: "【重点】继【解题】续【推导】", attempts: [] },
  ];
  const expected = [{ role: "user", content: "你好" }, { role: "assistant", content: tool }, { role: "user", content: "【重点】继续" }];
  assert.deepEqual(buildMessages(turns, 1), expected);
  assert.equal(turns[0].attempts[0].text, "【推理】" + tool + "【工具】");
  let sent;
  await assert.rejects(postChat({ baseURL: "/v1", model: "local", messages: [
    { role: "user", content: "【对话】你好【作文】" },
    { role: "assistant", content: "【推理】" + tool + "【工具】" },
    { role: "user", content: "【重点】继【解题】续【推导】" },
  ] }, async (_, init) => {
    sent = JSON.parse(init.body).messages;
    return new Response("<html>not SSE</html>");
  }), /SSE/);
  assert.deepEqual(sent, expected);
  await assert.rejects(postChat({ baseURL: "/v1", model: "local", messages: [{ role: "user", content: "【工具】" }] },
    async () => { throw new Error("must not send empty normalized request"); }), /消息为空/);
});

test("a successful response must be SSE", async () => {
  await assert.rejects(postChat({
    baseURL: "/v1", model: "local", messages: [],
  }, async () => new Response("<html>wrong route</html>")), /SSE/);
});

test("metrics use server token counts independently of visible deltas and survive fragmentation", async () => {
  const metrics = {completion_tokens: 9, elapsed_ms: 300, tokens_per_second: 30, final: true};
  const wire = 'data: '+JSON.stringify({choices:[],metrics})+'\n\n'+finish+done;
  const observed=[];
  await readChatStream(fragmentedStream(wire),{onMetrics:m=>observed.push(m),onDelta:()=>assert.fail("metrics are not text")});
  assert.deepEqual(observed,[metrics]);
  const {formatGenerationMetrics}=await import('./generation-metrics.js');
  assert.equal(formatGenerationMetrics(metrics),'平均 30.0 token/s · 9 tokens · 0.30 s');
  assert.equal(formatGenerationMetrics({...metrics,tokens_per_second:Infinity}),'');
});
