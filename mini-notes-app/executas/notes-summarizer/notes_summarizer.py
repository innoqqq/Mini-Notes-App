#!/usr/bin/env python3
"""Mini Notes App — Executa Plugin (notes-summarizer)

A local Executa tool that summarizes notes using simple rule-based logic.
Communicates via JSON-RPC 2.0 over stdio.

Usage:
    python notes_summarizer.py

Test:
    echo '{"jsonrpc":"2.0","method":"describe","id":1}' | python notes_summarizer.py
"""

import json
import sys
from datetime import datetime, timezone

MANIFEST = {
    "name": "notes-summarizer",
    "display_name": "Notes Summarizer",
    "version": "1.0.0",
    "description": "Summarizes a list of notes using rule-based logic (keyword categorization and count)",
    "author": "Mini Notes App",
    "tools": [
        {
            "name": "summarize",
            "description": "Summarize a list of notes by count and keyword categories",
            "parameters": [
                {
                    "name": "notes",
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "List of note texts to summarize",
                    "required": True,
                }
            ],
        }
    ],
    "runtime": {
        "type": "binary",
        "min_version": "1.0.0",
    },
}

CATEGORIES = {
    "Development": ["bug", "fix", "code", "dev", "debug", "deploy", "test", "login", "api", "build", "refactor"],
    "Collaboration": ["meeting", "sync", "discuss", "client", "follow", "design", "review", "feedback", "team"],
    "Content": ["prepare", "workshop", "doc", "write", "outline", "ppt", "presentation", "draft", "blog"],
    "Learning": ["learn", "read", "study", "research", "explore", "course"],
}


def categorize_notes(notes):
    result = {}
    for note in notes:
        lower = note.lower()
        matched = False
        for category, keywords in CATEGORIES.items():
            if any(kw in lower for kw in keywords):
                result.setdefault(category, []).append(note)
                matched = True
                break
        if not matched:
            result.setdefault("Other", []).append(note)
    return result


def tool_summarize(notes):
    if not notes:
        return {
            "summary": "No notes to summarize.",
            "count": 0,
            "categories": {},
        }

    categorized = categorize_notes(notes)
    count = len(notes)

    parts = []
    for cat, items in categorized.items():
        parts.append(f"{cat}({len(items)})")

    summary = f"You have {count} pending items, mainly in: {', '.join(parts)}."

    return {
        "summary": summary,
        "count": count,
        "categories": {k: len(v) for k, v in categorized.items()},
    }


TOOL_DISPATCH = {
    "summarize": tool_summarize,
}


def make_response(id, result=None, error=None):
    resp = {"jsonrpc": "2.0", "id": id}
    if error is not None:
        resp["error"] = error
    else:
        resp["result"] = result
    return resp


def handle_describe(request_id):
    return make_response(request_id, result=MANIFEST)


def handle_invoke(request_id, params):
    tool_name = params.get("tool")
    arguments = params.get("arguments", {})

    if not tool_name:
        return make_response(
            request_id,
            error={"code": -32602, "message": "Missing 'tool' in params"},
        )

    fn = TOOL_DISPATCH.get(tool_name)
    if fn is None:
        return make_response(
            request_id,
            error={
                "code": -32601,
                "message": f"Unknown tool: {tool_name}",
                "data": {"available_tools": list(TOOL_DISPATCH.keys())},
            },
        )

    try:
        result = fn(**arguments)
        return make_response(
            request_id,
            result={"success": True, "data": result, "tool": tool_name},
        )
    except TypeError as e:
        return make_response(
            request_id,
            error={"code": -32602, "message": f"Invalid parameters: {e}"},
        )
    except Exception as e:
        return make_response(
            request_id,
            error={"code": -32603, "message": f"Tool execution failed: {e}"},
        )


def handle_health(request_id):
    return make_response(
        request_id,
        result={
            "status": "healthy",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "version": MANIFEST["version"],
            "tools_count": len(MANIFEST["tools"]),
        },
    )


def handle_request(line):
    try:
        request = json.loads(line)
    except json.JSONDecodeError:
        return json.dumps(
            make_response(None, error={"code": -32700, "message": "Parse error"})
        )

    request_id = request.get("id")
    method = request.get("method")
    params = request.get("params", {})

    if method == "describe":
        response = handle_describe(request_id)
    elif method == "invoke":
        response = handle_invoke(request_id, params)
    elif method == "health":
        response = handle_health(request_id)
    else:
        response = make_response(
            request_id,
            error={"code": -32601, "message": f"Method not found: {method}"},
        )

    return json.dumps(response, ensure_ascii=True)


def main():
    if sys.platform == "win32":
        import msvcrt
        msvcrt.setmode(sys.stdin.fileno(), os.O_BINARY)
        msvcrt.setmode(sys.stdout.fileno(), os.O_BINARY)

    for line in sys.stdin.buffer:
        line = line.decode("utf-8").strip()
        if not line:
            continue

        response_str = handle_request(line)
        sys.stdout.buffer.write((response_str + "\n").encode("utf-8"))
        sys.stdout.buffer.flush()


if __name__ == "__main__":
    import os
    main()
