"""Minimal MCP client over stdio (JSON-RPC 2.0, newline-delimited).

Spawns a server command (e.g. `npx -y @modelcontextprotocol/server-filesystem /path`),
does initialize -> tools/list -> tools/call. Transport is injectable for tests.
External MCP tools register in actions.ToolRegistry as mcp_<server>_<tool> (confirm risk).
"""
from __future__ import annotations

import json
import subprocess
import threading
from typing import Callable


class StdioTransport:
    def __init__(self, command: list[str]):
        self.command = command
        self._proc = None
        self._lock = threading.Lock()
        self._next_id = 1

    def start(self):
        self._proc = subprocess.Popen(  # noqa: S603 - user-configured server command, no shell
            self.command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, text=True, bufsize=1,
        )
        return self

    def request(self, method: str, params: dict | None = None) -> dict:
        if self._proc is None:
            self.start()
        with self._lock:
            req_id = self._next_id
            self._next_id += 1
            payload = {"jsonrpc": "2.0", "id": req_id, "method": method, "params": params or {}}
            assert self._proc.stdin and self._proc.stdout
            self._proc.stdin.write(json.dumps(payload) + "\n")
            self._proc.stdin.flush()
            while True:
                line = self._proc.stdout.readline()
                if not line:
                    raise RuntimeError("MCP server closed the connection")
                msg = json.loads(line)
                if msg.get("id") == req_id:
                    if "error" in msg:
                        raise RuntimeError(f"MCP error: {msg['error']}")
                    return msg.get("result") or {}
                # else: notification from server, ignore

    def notify(self, method: str, params: dict | None = None) -> None:
        if self._proc is None:
            self.start()
        assert self._proc.stdin
        self._proc.stdin.write(json.dumps({"jsonrpc": "2.0", "method": method, "params": params or {}}) + "\n")
        self._proc.stdin.flush()

    def close(self):
        if self._proc:
            try:
                self._proc.terminate()
            finally:
                self._proc = None


class McpClient:
    def __init__(self, name: str, transport=None, command: list[str] | None = None,
                 request_fn: Callable[[str, dict], dict] | None = None, notify_fn=None):
        self.name = name
        self.request_fn = request_fn
        self.notify_fn = notify_fn
        self._transport = transport
        if request_fn is None and self._transport is None:
            if not command:
                raise ValueError("McpClient needs a command or a transport")
            self._transport = StdioTransport(command)
        self._initialized = False

    def _request(self, method: str, params: dict | None = None) -> dict:
        if self.request_fn is not None:
            return self.request_fn(method, params or {})
        assert self._transport
        return self._transport.request(method, params)

    def _notify(self, method: str, params: dict | None = None) -> None:
        if self.notify_fn is not None:
            self.notify_fn(method, params or {})
            return
        if self._transport is not None and hasattr(self._transport, "notify"):
            self._transport.notify(method, params)

    def initialize(self):
        self._request("initialize", {
            "protocolVersion": "2024-11-05",
            "capabilities": {},
            "clientInfo": {"name": "jarvis-ultron", "version": "0.1.0"},
        })
        self._notify("notifications/initialized", {})
        self._initialized = True

    def list_tools(self) -> list[dict]:
        if not self._initialized:
            self.initialize()
        result = self._request("tools/list", {})
        return list(result.get("tools") or [])

    def call_tool(self, name: str, arguments: dict | None = None) -> str:
        if not self._initialized:
            self.initialize()
        result = self._request("tools/call", {"name": name, "arguments": arguments or {}})
        parts = []
        for item in result.get("content") or []:
            if isinstance(item, dict) and item.get("type") == "text":
                parts.append(item.get("text", ""))
        return "\n".join(parts) if parts else "(tool returned no text)"
