"""A scripted stand-in for the Messages API, so real Claude Code permission checks run without a model.

Each request with tools gets the next scripted tool call from script.json; the tool_result blocks
Claude Code sends back are appended to results.jsonl. Requests without tools get a short text.
"""
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(sys.argv[1])
PORT = int(sys.argv[2])
counter = {"n": 0}
lock = threading.Lock()


def sse(handler, events):
    handler.send_response(200)
    handler.send_header("Content-Type", "text/event-stream")
    handler.end_headers()
    for name, data in events:
        handler.wfile.write(f"event: {name}\ndata: {json.dumps(data)}\n\n".encode())
    handler.wfile.flush()


def message(blocks, stop):
    counter["n"] += 1
    start = {"type": "message_start", "message": {
        "id": f"msg_{counter['n']}", "type": "message", "role": "assistant", "model": "claude-sonnet-5-5",
        "content": [], "stop_reason": None, "stop_sequence": None,
        "usage": {"input_tokens": 1, "output_tokens": 1}}}
    events = [("message_start", start)]
    for index, block in enumerate(blocks):
        if block["type"] == "text":
            events += [("content_block_start", {"type": "content_block_start", "index": index,
                                                "content_block": {"type": "text", "text": ""}}),
                       ("content_block_delta", {"type": "content_block_delta", "index": index,
                                                "delta": {"type": "text_delta", "text": block["text"]}})]
        else:
            events += [("content_block_start", {"type": "content_block_start", "index": index, "content_block": {
                           "type": "tool_use", "id": block["id"], "name": block["name"], "input": {}}}),
                       ("content_block_delta", {"type": "content_block_delta", "index": index, "delta": {
                           "type": "input_json_delta", "partial_json": json.dumps(block["input"])}})]
        events.append(("content_block_stop", {"type": "content_block_stop", "index": index}))
    events += [("message_delta", {"type": "message_delta", "delta": {"stop_reason": stop, "stop_sequence": None},
                                  "usage": {"output_tokens": 1}}),
               ("message_stop", {"type": "message_stop"})]
    return events


MARKERS = {"writer": "You write the project's mathematical exposition",
           "consultant": "Main consults you on a strategic question",
           "referee": "A verifier sends you the path of one exported candidate"}


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        if "count_tokens" in self.path:
            payload = json.dumps({"input_tokens": 1}).encode()
            self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers()
            self.wfile.write(payload); return
        if not body.get("tools"):
            return sse(self, message([{"type": "text", "text": "ok"}], "end_turn"))
        with lock:
            return self.answer(body)

    def answer(self, body):
        logged = HERE / "logged.json"
        seen = set(json.loads(logged.read_text())) if logged.exists() else set()
        for turn in body["messages"]:
            if not isinstance(turn.get("content"), list):
                continue
            for block in turn["content"]:
                if block.get("type") == "tool_result" and block["tool_use_id"] in seen:
                    continue
                if block.get("type") == "tool_result":
                    seen.add(block["tool_use_id"]); logged.write_text(json.dumps(sorted(seen)))
                if block.get("type") == "tool_result":
                    content = block.get("content")
                    text = content if isinstance(content, str) else " ".join(
                        part.get("text", "") for part in content or [] if isinstance(part, dict))
                    with (HERE / "results.jsonl").open("a") as log:
                        log.write(json.dumps({"id": block["tool_use_id"], "error": bool(block.get("is_error")),
                                              "text": text[:2000]}) + "\n")
        # Items marked "for": NAME go to that subagent, the rest to the session, each in its own
        # order, because a subagent runs alongside its parent. Its role text identifies it.
        system = json.dumps(body.get("system", ""))
        agent = next((name for name, marker in MARKERS.items() if marker in system), "session")
        script = [item for item in json.loads((HERE / "script.json").read_text()) if item.get("for", "session") == agent]
        state = HERE / f"position-{agent}"
        position = int(state.read_text()) if state.exists() else 0
        if position < len(script):
            state.write_text(str(position + 1))
            item = {key: value for key, value in script[position].items() if key != "for"}
            # A text item ends the current agent's turn, so a subagent can return to its parent.
            return sse(self, message([item], "end_turn" if item["type"] == "text" else "tool_use"))
        return sse(self, message([{"type": "text", "text": "done"}], "end_turn"))

    def do_GET(self):
        self.send_response(200); self.end_headers(); self.wfile.write(b"{}")

    def log_message(self, *args):
        pass


ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
