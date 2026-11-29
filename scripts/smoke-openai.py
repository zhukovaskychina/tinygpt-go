"""Pinned OpenAI client compatibility check. Inference stays inside local Go.

python -m pip install --target out/sdk-site openai==3.60.0
$env:PYTHONPATH='out/sdk-site'; python scripts/smoke-openai.py
"""
import argparse
import importlib.metadata
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from openai import APIError, BadRequestError, NotFoundError, OpenAI


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8080/v1")
    parser.add_argument("--out", default="out/openai-sdk-smoke.json")
    args = parser.parse_args()
    version = importlib.metadata.version("openai")
    assert version == "3.60.0", version
    client = OpenAI(base_url=args.base_url, api_key="local-demo", max_retries=0, timeout=30)
    models = [model.id for model in client.models.list().data]
    assert "tinygpt-rabbit" in models, models
    request = dict(model="tinygpt-rabbit", messages=[dict(role="user", content="你是谁？")],
                   temperature=0, seed=42, max_completion_tokens=64)
    normal = client.chat.completions.create(**request)
    assert normal.choices[0].finish_reason == "stop"
    text = normal.choices[0].message.content
    chunks, content, first, finish, usage = [], [], None, None, None
    started = time.perf_counter()
    for chunk in client.chat.completions.create(**request, stream=True, stream_options={"include_usage": True}):
        chunks.append(chunk)
        if chunk.choices:
            delta = chunk.choices[0].delta.content
            if delta:
                first = first if first is not None else time.perf_counter() - started
                content.append(delta)
            if chunk.choices[0].finish_reason:
                finish = chunk.choices[0].finish_reason
        elif chunk.usage:
            assert finish is not None, "usage preceded finish"
            usage = chunk.usage
    elapsed = time.perf_counter() - started
    assert "".join(content) == text and finish == "stop"
    assert chunks[0].choices[0].delta.role == "assistant"
    assert len({(c.id, c.created, c.model) for c in chunks}) == 1
    assert first is not None and first < elapsed
    assert usage and usage.model_dump() == normal.usage.model_dump()
    multi = client.chat.completions.create(**{**request, "messages": request["messages"] + [
        dict(role="assistant", content=text), dict(role="user", content="你的爸爸是谁？")]})
    limited = client.chat.completions.create(**{**request, "max_completion_tokens": 3})
    assert limited.choices[0].finish_reason == "length"
    stopped = client.chat.completions.create(**request, stop="乌拉尔")
    assert "乌拉尔" not in stopped.choices[0].message.content
    boundary = client.chat.completions.create(**request, stop="。\n")
    assert text.endswith("。") and boundary.choices[0].message.content == text[:-1]
    boundary_parts = []
    for chunk in client.chat.completions.create(**request, stop="。\n", stream=True):
        if chunk.choices and chunk.choices[0].delta.content:
            boundary_parts.append(chunk.choices[0].delta.content)
    assert "".join(boundary_parts) == boundary.choices[0].message.content
    assert boundary.usage.completion_tokens == normal.usage.completion_tokens
    failures = []
    for fields, expected in [({"model": "missing-model"}, NotFoundError),
                             ({"messages": [dict(role="system", content="hello")]}, BadRequestError),
                             ({"max_completion_tokens": 4096}, BadRequestError)]:
        try:
            client.chat.completions.create(**{**request, **fields})
            raise AssertionError("invalid request accepted")
        except expected as exc:
            failures.append(dict(status=exc.status_code, body=exc.body))

    # Isolated transport fixture only tests SDK handling of this service's
    # documented midstream error envelope. It never supplies a model answer.
    class BrokenStream(BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers.get("Content-Length", "0")))
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            self.wfile.write(b'data: {"error":{"message":"fixture inference failure","type":"server_error","code":"generation_failed"}}\n\n')
            self.wfile.flush()

        def log_message(self, *args):
            pass

    fixture = ThreadingHTTPServer(("127.0.0.1", 0), BrokenStream)
    worker = threading.Thread(target=fixture.serve_forever, daemon=True)
    worker.start()
    try:
        with OpenAI(base_url=f"http://127.0.0.1:{fixture.server_port}/v1", api_key="fixture", max_retries=0) as broken:
            try:
                list(broken.chat.completions.create(**request, stream=True))
                raise AssertionError("SDK swallowed stream error")
            except APIError as exc:
                assert "fixture inference failure" in str(exc)
    finally:
        fixture.shutdown()
        fixture.server_close()
        worker.join()
    report = dict(sdk="openai-python", version=version, base_url=args.base_url,
                  models=models, normal=text, stream="".join(content), usage=usage.model_dump(),
                  first_content_seconds=first, complete_seconds=elapsed, chunks=len(chunks),
                  multi_turn=multi.choices[0].message.content,
                  length_text=limited.choices[0].message.content,
                  stop_text=stopped.choices[0].message.content,
                  boundary_stop_text=boundary.choices[0].message.content,
                  boundary_stop_stream="".join(boundary_parts),
                  boundary_stop_completion_tokens=boundary.usage.completion_tokens,
                  invalid_requests=failures,
                  isolated_stream_error_fixture="APIError observed", passed=True)
    Path(args.out).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    client.close()


if __name__ == "__main__":
    main()
