# Mini Notes App

A minimal Anna-style Mini App for note-taking with rule-based summarization via a local Executa tool.

## Project Structure

```
mini-notes-app/
├── app.json                          # App metadata (slug, name, category)
├── manifest.json                     # AppManifest — permissions, Executa declarations, UI config
├── package.json                      # Node devDependencies (anna-app CLI)
├── harness.py                        # Local dev harness (simulates anna-app dev)
├── bundle/                           # Frontend UI (static-spa, loaded by Anna UI Runtime)
│   ├── index.html
│   ├── style.css
│   └── app.js                        # Calls Executa tool via anna.tools.invoke
├── executas/
│   └── notes-summarizer/             # Local Executa tool (Python, JSON-RPC over stdio)
│       ├── notes_summarizer.py
│       └── pyproject.toml
└── fixtures/
    └── happy-path.jsonl              # Test fixture (recorded RPC interaction)
```

## How to Install Dependencies

### Python (required)

Python 3.10+ is the only requirement. The Executa tool has **zero third-party dependencies**.

```bash
python --version   # Verify Python 3.10+
```

### Node.js (optional, for anna-app CLI)

```bash
cd mini-notes-app
npm install        # Installs @anna-ai/cli
```

### Executa tool (optional uv install)

```bash
cd executas/notes-summarizer
uv tool install .
```

## How to Run

```bash
cd mini-notes-app
python harness.py
```

Open **http://localhost:5180** in your browser.

The harness:
1. Serves the `bundle/` directory on port 5180
2. Provides `/api/rpc` endpoint simulating the Anna SDK (`AnnaAppRuntime.connect()`)
3. Spawns the Executa tool subprocess, proxying `tools.invoke` via JSON-RPC over stdio

> Note: `anna-app dev` has an asyncio compatibility issue on Windows.
> `harness.py` is a functionally equivalent replacement using the same
> `anna.tools.invoke -> JSON-RPC over stdio` pipeline.

## How to Manually Test Executa JSON-RPC

### Test `describe`

```bash
echo '{"jsonrpc":"2.0","method":"describe","id":1}' | python executas/notes-summarizer/notes_summarizer.py
```

Expected: returns the tool manifest with name, version, and tool parameter schema.

### Test `invoke` (summarize)

```bash
echo '{"jsonrpc":"2.0","method":"invoke","params":{"tool":"summarize","arguments":{"notes":["fix login bug","sync with designer","prepare workshop outline"]}},"id":2}' | python executas/notes-summarizer/notes_summarizer.py
```

Expected response:

```json
{
  "jsonrpc": "2.0",
  "id": 2,
  "result": {
    "success": true,
    "data": {
      "summary": "You have 3 pending items, mainly in: Development(1), Collaboration(1), Content(1).",
      "count": 3,
      "categories": {"Development": 1, "Collaboration": 1, "Content": 1}
    },
    "tool": "summarize"
  }
}
```

### Test `health`

```bash
echo '{"jsonrpc":"2.0","method":"health","id":3}' | python executas/notes-summarizer/notes_summarizer.py
```

Expected: returns `{"status": "healthy", ...}`.

### Test unknown method (should return -32601 error)

```bash
echo '{"jsonrpc":"2.0","method":"unknown","id":4}' | python executas/notes-summarizer/notes_summarizer.py
```

Expected: returns `{"error": {"code": -32601, "message": "Method not found: unknown"}}`.

## Relationship: bundle / manifest / executas

```
┌──────────────┐   anna.tools.invoke    ┌──────────────────────┐
│ bundle/app.js│ ─────────────────────▶ │ Anna UI Runtime      │
│  (sandbox)   │ ◀─────────────────────  │   (harness.py)       │
└──────────────┘   JSON-RPC result      └──────────┬───────────┘
                                                   │ stdin/stdout
                                                   ▼
                                      ┌────────────────────────┐
                                      │ executas/               │
                                      │  notes-summarizer      │
                                      │  (Python stdio plugin) │
                                      └────────────────────────┘
```

### bundle (Frontend UI)

The `bundle/` directory is a static single-page application loaded inside Anna's UI Runtime sandbox. It provides the user interface for creating notes, viewing the list, and triggering summarization.

When the user clicks "Summarize", the bundle calls:

```js
anna.tools.invoke({
  tool_id: "tool-mini-notes-summarizer-00000001",
  method: "summarize",
  args: { notes: ["note1", "note2", ...] }
})
```

This call is routed by the Anna runtime (or local harness) to the Executa tool process.

### manifest.json

The manifest is the **core configuration** that Anna uses to validate and load the app. It declares:

| Field | Purpose |
|-------|---------|
| `permissions` | What the app is allowed to do (`tools.invoke`) |
| `required_executas` | Which Executa tools the app depends on |
| `ui.bundle` | Frontend entry point and format (`static-spa`) |
| `ui.views` | Window size constraints and display settings |
| `ui.host_api` | ACL — which host APIs the bundle can call (only declared tools) |

The manifest ensures the app can **only** access resources it has explicitly declared. The runtime dispatcher does strict equality matching on `tool_id`.

### executas (Local Tool)

`notes-summarizer` is a Python Executa plugin that:
- Receives JSON-RPC 2.0 requests via **stdin** (one JSON per line)
- Returns JSON-RPC 2.0 responses via **stdout** (one JSON per line)
- Runs as a **long-lived process** (loops on stdin until EOF)
- Implements the standard protocol methods:
  - `describe` — returns tool manifest (name, version, tools, parameters)
  - `invoke` — executes the summarize tool (keyword categorization + count)
  - `health` — health check

The tool does NOT use any external LLM. Summarization is purely rule-based: it categorizes notes by keyword matching (Development, Collaboration, Content, Learning, Other) and generates a count-based summary.

## Verification & Acceptance Criteria

### 1. Manifest validation

```bash
npx anna-app validate --strict
```

Or verify manually that `manifest.json` conforms to the AppManifest schema:
- Has `schema`, `permissions`, `required_executas`, `ui.bundle`, `ui.views`, `ui.host_api`
- All `host_api.tools` entries reference IDs in `required_executas`

### 2. Local harness starts successfully

```bash
python harness.py
# Expected output:
# [harness] Tool OK: Notes Summarizer
# [harness] Running at http://localhost:5180
```

### 3. Note input, save, and display

1. Open http://localhost:5180
2. Type a note in the input field (e.g. "fix login bug")
3. Click "Save" or press Enter
4. Note appears in the list with index number, content, and timestamp

### 4. Summarize triggers tools.invoke via RPC

1. Add several notes
2. Click "Summarize" button
3. The harness console shows the RPC call being proxied to the Executa tool
4. Summary appears in the UI (e.g. "You have 3 pending items, mainly in: Development(1), Collaboration(1), Content(1).")

### 5. Executa describe / invoke are functional

```bash
# describe
echo '{"jsonrpc":"2.0","method":"describe","id":1}' | python executas/notes-summarizer/notes_summarizer.py
# Should return manifest with tools array

# invoke
echo '{"jsonrpc":"2.0","method":"invoke","params":{"tool":"summarize","arguments":{"notes":["fix bug","team meeting"]}},"id":2}' | python executas/notes-summarizer/notes_summarizer.py
# Should return {success: true, data: {summary: "...", count: 2, categories: {...}}}
```

### 6. End-to-end automated test

```bash
python -c "
import subprocess, sys, os, json, time, urllib.request, threading

env = os.environ.copy()
env['PYTHONUTF8'] = '1'
harness = subprocess.Popen([sys.executable, 'harness.py'], stdout=open(os.devnull,'w'), stderr=open(os.devnull,'w'), env=env)
time.sleep(4)

# Test: GET bundle
resp = urllib.request.urlopen('http://localhost:5180/', timeout=5)
assert resp.status == 200, 'Bundle not served'
print('PASS: bundle served')

# Test: tools.invoke via RPC
data = json.dumps({'jsonrpc':'2.0','id':1,'method':'tools.invoke','params':{'tool_id':'tool-mini-notes-summarizer-00000001','method':'summarize','args':{'notes':['fix bug','meeting','write docs']}}}).encode('utf-8')
req = urllib.request.Request('http://localhost:5180/api/rpc', data=data, headers={'Content-Type':'application/json'})
resp = urllib.request.urlopen(req, timeout=5)
result = json.loads(resp.read().decode('utf-8'))
assert 'summary' in result, f'Unexpected: {result}'
assert result['count'] == 3
print('PASS: tools.invoke returns summary')
print(f'  -> {result[\"summary\"]}')

harness.terminate()
print('ALL TESTS PASSED')
"
```

## Features

1. **Create note** — type text, click "Save" or press Enter
2. **View note list** — displays all notes with index, content, timestamp, and delete button
3. **Summarize** — click "Summarize" to invoke the Executa tool via `anna.tools.invoke`, returns a rule-based categorized summary

## Tech Stack

- **Frontend**: Vanilla HTML/CSS/JS (no framework dependencies)
- **Executa tool**: Python 3.10+ (no third-party dependencies)
- **Protocol**: JSON-RPC 2.0 over stdio
- **Local dev**: harness.py (equivalent to anna-app dev)
