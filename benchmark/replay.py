"""Run a deterministic coding exercise in an empty directory with real OpenCode 2.

The endpoint below runs on loopback. It sends only the fixed patch for the selected
task. No network inference, credentials, shell tool or project access is needed.
Requires Python 3.10+, tiktoken 0.7.0 and the opencode 2.5.1 CLI.
"""
import argparse
import http.server
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import tiktoken

Path = pathlib.Path
# Each case is a small real regression, a failing check and one reference edit.
CASES = {
    "pagination": (
        "Paginate exact multiples without an empty page. Preserve zero and partial pages.",
        "def pages(n, size):",
        "    return n // size + 1",
        "    return (n + size - 1) // size",
        "assert [pages(x, 10) for x in (0, 1, 10, 20, 21)] == [0, 1, 1, 2, 3]",
    ),
    "duplicates": (
        "Remove duplicate identifiers while preserving the order of their first appearance.",
        "def unique(ids):",
        "    return sorted(set(ids))",
        "    return list(dict.fromkeys(ids))",
        "assert unique(['b', 'a', 'b', 'c', 'a']) == ['b', 'a', 'c'] and unique([]) == []",
    ),
    "intervals": (
        "Fix overlap for nonempty half-open intervals. Cover adjacent and nested ranges.",
        "def overlaps(a, b):",
        "    return a[0] <= b[1] and b[0] <= a[1]",
        "    return max(a[0], b[0]) < min(a[1], b[1])",
        "assert not overlaps((1, 2), (2, 4)) and overlaps((1, 5), (2, 3)) and overlaps((2, 3), (1, 5))",
    ),
}


def run(binary, name, enc):
    prompt, header, old, new, check = CASES[name]
    source = header + "\n" + old + "\n\n" + check + "\n"
    patch = "*** Begin Patch\n*** Update File: task.py\n@@\n " + header + "\n-" + old + "\n+" + new + "\n*** End Patch"
    result = []
    finished = "Updated task.py."
    def count(x):
        s = x if isinstance(x, str) else json.dumps(x, ensure_ascii=False, separators=(",", ":"))
        return len(enc.encode_ordinary(s))

    class Endpoint(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            i = len(result)
            if self.path != "/v1/responses" or i > 1:
                self.send_error(400)
                return
            req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            assert req["model"] == "gpt-6.3-astra:low-cost"
            if i == 0:
                assert any(t["name"] == "patch" for t in req["tools"])
                args = json.dumps({"patchText":patch}, separators=(",", ":"))
                item = dict(type="function_call", id="fc_1", call_id="call_fix", name="patch",
                            arguments=args, status="completed")
                first = {**item, "arguments":"", "status":"in_progress"}
                parts = [("response.function_call_arguments.delta", dict(output_index=0, item_id=item["id"], delta=args)),
                         ("response.function_call_arguments.done", dict(output_index=0, item_id=item["id"], arguments=args))]
            else:
                assert any(t.get("type") == "function_call_output" for t in req["input"])
                item = dict(type="message", id="msg_done", role="assistant", status="completed",
                            content=[dict(type="output_text", text=finished, annotations=[])])
                first = {**item, "content":[], "status":"in_progress"}
                parts = [("response.content_part.added", dict(item_id=item["id"], output_index=0, content_index=0,
                          part=dict(type="output_text", text="", annotations=[]))),
                         ("response.output_text.delta", dict(item_id=item["id"], output_index=0, content_index=0, delta=finished))]
            tokens_in = count({k:req[k] for k in ("instructions", "input", "tools") if k in req})
            tokens_out = count(args if i == 0 else finished)
            result.append(dict(input=tokens_in, output=tokens_out))
            usage = dict(input_tokens=tokens_in, output_tokens=tokens_out, total_tokens=tokens_in+tokens_out,
                         input_tokens_details={"cached_tokens":0}, output_tokens_details={"reasoning_tokens":0})
            resp = dict(id=f"resp_{i}", object="response", created_at=int(time.time()), status="completed",
                        model=req["model"], output=[item], usage=usage)
            events=[("response.created",dict(response={**resp,"status":"in_progress","output":[]})),
                    ("response.output_item.added",dict(output_index=0,item=first)), *parts,
                    ("response.output_item.done",dict(output_index=0,item=item)), ("response.completed",dict(response=resp))]
            self.send_response(200)
            self.send_header("Content-Type","text/event-stream")
            self.end_headers()
            for j,(kind,body) in enumerate(events):
                data = json.dumps(dict(type=kind, sequence_number=j, **body))
                self.wfile.write(f"event: {kind}\ndata: {data}\n\n".encode())

    with tempfile.TemporaryDirectory() as folder, http.server.HTTPServer(("127.0.0.1",0), Endpoint) as server:
        root = Path(folder)
        project = root/"case"
        project.mkdir()
        target = project/"task.py"
        target.write_text(source)
        env = {k:os.environ[k] for k in ("PATH","SYSTEMROOT") if k in os.environ}
        env.update(HOME=str(root), USERPROFILE=str(root), XDG_CONFIG_HOME=str(root/"config"),
                   XDG_CACHE_HOME=str(root/"cache"), XDG_DATA_HOME=str(root/"data"), XDG_STATE_HOME=str(root/"state"),
                   OPENCODE_DISABLE_AUTOUPDATE="1", OPENCODE_DISABLE_MODELS_FETCH="1", OPENCODE_DISABLE_CLAUDE_CODE="1",
                   OPENCODE_DISABLE_EXTERNAL_SKILLS="1", OPENCODE_DISABLE_DEFAULT_PLUGINS="1", INFER_API_KEY="local-replay")
        def regression():
            return subprocess.run([sys.executable,"-I","task.py"], cwd=project, env=env, capture_output=True, timeout=5)
        before = regression()
        if before.returncode != 1 or b"AssertionError" not in before.stderr:
            raise RuntimeError("Expected the regression check to fail before the edit")
        model = "gpt-6.3-astra:low-cost"
        config = {"model":"infer/"+model,"providers":{"infer":{
            "env":["INFER_API_KEY"],"package":"@opencode/ai/providers/openai/responses",
            "settings":{"baseURL":f"http://127.0.0.1:{server.server_port}/v1"}, "models":{model:{"name":"Replay"}}}}}
        (project/"opencode.json").write_text(json.dumps(config))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        start = time.perf_counter()
        try:
            p = subprocess.run([binary,"run","--standalone","--format","json","--title","Regression test",
                                "--model",config["model"],"Fix task.py only. "+prompt+"\n"+source],
                               cwd=project, env=env, text=True, capture_output=True, timeout=45)
            elapsed = round(time.perf_counter()-start,3)
            if p.returncode or len(result)!=2 or target.read_text()!=source.replace(old,new) or finished not in p.stdout:
                raise RuntimeError(f"{name} did not finish the expected patch and two calls. {p.stderr[:320]} {p.stdout[-1400:]}")
            if regression().returncode:
                raise RuntimeError("Regression still fails after the edit")
            return dict(task=name, requests=result, local_seconds=elapsed, regression="failed before, passed after")
        finally:
            server.shutdown()


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--opencode", default="opencode")
    args=parser.parse_args()
    if not __debug__:
        sys.exit("Run Python with assertions enabled")
    binary=shutil.which(args.opencode)
    if not binary or subprocess.check_output([binary,"--version"],text=True).strip()!="opencode v2.5.1":
        sys.exit("Use OpenCode 2.5.1")
    encoder=tiktoken.get_encoding("o200k_base")
    print(json.dumps([run(str(Path(binary).resolve()), name, encoder) for name in CASES], indent=2))
