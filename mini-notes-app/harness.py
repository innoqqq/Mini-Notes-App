#!/usr/bin/env python3
"""Mini Anna App Local Harness — simplified for Windows."""

import json
import subprocess
import sys
import os
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from queue import Queue, Empty

HARNESS_PORT = 5180
BUNDLE_DIR = Path(__file__).parent / "bundle"
TOOL_SCRIPT = Path(__file__).parent / "executas" / "notes-summarizer" / "notes_summarizer.py"


class ToolProcess:
    def __init__(self):
        self.proc = None
        self.lock = threading.Lock()
        self.rpc_id = 0
        self.response_queue = Queue()
        self._start()

    def _start(self):
        env = os.environ.copy()
        env["PYTHONUTF8"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        self.proc = subprocess.Popen(
            [sys.executable, "-u", str(TOOL_SCRIPT)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            env=env,
        )
        self._reader_thread = threading.Thread(target=self._read_stdout, daemon=True)
        self._reader_thread.start()

    def _read_stdout(self):
        try:
            while True:
                line = self.proc.stdout.readline()
                if not line:
                    break
                self.response_queue.put(line)
        except Exception:
            pass

    def call(self, method, params=None):
        with self.lock:
            if self.proc.poll() is not None:
                self._start()

            self.rpc_id += 1
            request = {"jsonrpc": "2.0", "method": method, "id": self.rpc_id}
            if params:
                request["params"] = params

            line = json.dumps(request, ensure_ascii=True) + "\n"
            self.proc.stdin.write(line.encode("ascii"))
            self.proc.stdin.flush()

            try:
                resp_bytes = self.response_queue.get(timeout=10)
                return json.loads(resp_bytes.decode("utf-8"))
            except Empty:
                return {"jsonrpc": "2.0", "id": self.rpc_id,
                        "error": {"code": -32603, "message": "Tool timeout"}}
            except Exception as e:
                return {"jsonrpc": "2.0", "id": self.rpc_id,
                        "error": {"code": -32603, "message": str(e)}}

    def stop(self):
        if self.proc and self.proc.poll() is None:
            self.proc.stdin.close()
            self.proc.wait(timeout=3)


tool = None


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(BUNDLE_DIR), **kwargs)

    def do_POST(self):
        if self.path == "/api/rpc":
            self._handle_rpc()
        else:
            self.send_error(404)

    def do_GET(self):
        if self.path.startswith("/static/anna-apps/_sdk/"):
            self._serve_sdk()
            return
        super().do_GET()

    def _handle_rpc(self):
        cl = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(cl)
        body = raw.decode("utf-8", errors="replace")

        try:
            rpc = json.loads(body)
        except json.JSONDecodeError:
            self._respond(400, {"error": "Invalid JSON"})
            return

        method = rpc.get("method", "")
        params = rpc.get("params", {})

        if method == "tools.invoke":
            tool_method = params.get("method", "")
            args = params.get("args", {})
            result = tool.call("invoke", {"tool": tool_method, "arguments": args})
            if "error" in result:
                self._respond(200, {"error": result["error"]})
            else:
                self._respond(200, result.get("result", {}).get("data", {}))

        elif method == "tools.list":
            result = tool.call("describe")
            self._respond(200, result.get("result", {}))

        elif method in ("window.set_title", "window.ready"):
            self._respond(200, {"ok": True})

        else:
            self._respond(200, {"error": f"Unknown method: {method}"})

    def _serve_sdk(self):
        data = SDK_JS.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/javascript")
        self.send_header("Content-Length", len(data))
        self.end_headers()
        self.wfile.write(data)

    def _respond(self, status, data):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", len(body))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def log_message(self, fmt, *args):
        pass


SDK_JS = r"""
(function() {
  async function rpc(method, params) {
    const r = await fetch("/api/rpc", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({jsonrpc:"2.0", id:Date.now(), method, params})
    });
    return r.json();
  }
  window.AnnaAppRuntime = {
    connect: async () => ({
      tools: { invoke: (p) => rpc("tools.invoke", p) },
      storage: {
        get: async ({key}) => ({value: localStorage.getItem("anna:"+key)}),
        set: async ({key,value}) => { localStorage.setItem("anna:"+key, value); },
      },
      chat: { write_message: async (m) => { console.log("[chat]",m); return {ok:true}; } },
      window: { set_title: (p) => rpc("window.set_title", p) },
    })
  };
  console.log("[SDK] AnnaAppRuntime stub loaded");
})();
"""


def main():
    global tool
    tool = ToolProcess()

    # Verify tool works
    result = tool.call("describe")
    if "result" in result:
        print(f"[harness] Tool OK: {result['result'].get('display_name')}")
    else:
        print(f"[harness] Tool FAILED: {result}")
        sys.exit(1)

    server = ThreadingHTTPServer(("0.0.0.0", HARNESS_PORT), Handler)
    print(f"[harness] Running at http://localhost:{HARNESS_PORT}")
    print(f"[harness] Open this URL in your browser")
    print(f"[harness] Press Ctrl+C to stop")

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[harness] Stopped.")
    finally:
        tool.stop()
        server.server_close()


if __name__ == "__main__":
    main()
