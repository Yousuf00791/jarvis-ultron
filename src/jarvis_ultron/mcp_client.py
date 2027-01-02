"""Minimal MCP client over stdio (JSON-RPC 2.0, newline-delimited).

Spawns a server command (e.g. `npx -y @modelcontextprotocol/server-filesystem /path`),
does initialize -> tools/list -> tools/call. Transport is injectable for tests.
External MCP tools register in actions.ToolRegistry as mcp_<server>_<tool> (confirm risk).
"""
from __future__ import annotations

import json
import queue
import subprocess
import threading
from typing import Callable


class StdioTransport:
    def __init__(self, command: list[str], timeout: float = 30.0):
        self.command = command
        self.timeout = timeout
        self._proc = None
        self._lock = threading.Lock()
        self._next_id = 1
        self._lines: queue.Queue = queue.Queue()

    @staticmethod
    def _read_loop(proc, lines: queue.Queue):
        try:
            assert proc.stdout
            for line in proc.stdout:
                lines.put(line)
        except Exception:
            pass
        finally:
            lines.put(None)  # EOF sentinel

    def start(self):
        with self._lock:
            if self._proc is not None and self._proc.poll() is None:
                return self
            lines: queue.Queue = queue.Queue()
            proc = subprocess.Popen(  # noqa: S603 - user-configured server command, no shell
                self.command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL, text=True, bufsize=1,
            )
            self._proc = proc
            self._lines = lines
            threading.Thread(target=self._read_loop, args=(proc, lines), daemon=True).start()
        return self

    def request(self, method: str, params: dict | None = None) -> dict:
        if self._proc is None:
            self.start()
        with self._lock:
            proc = self._proc
            if proc is None:
                raise RuntimeError("MCP transport is closed")
            req_id = self._next_id
            self._next_id += 1
            payload = {"jsonrpc": "2.0", "id": req_id, "method": method, "params": params or {}}
            assert proc.stdin
            try:
                proc.stdin.write(json.dumps(payload) + "\n")
                proc.stdin.flush()
            except (BrokenPipeError, OSError) as e:
                raise RuntimeError("MCP server closed the connection") from e
            while True:
                try:
                    line = self._lines.get(timeout=self.timeout)
                except queue.Empty:
                    raise RuntimeError(f"MCP server timed out after {self.timeout:g}s") from None
                if line is None:
                    self._lines.put(None)  # fail fast for later calls too
                    raise RuntimeError("MCP server closed the connection")
                try:
                    msg = json.loads(line)
                except ValueError:
                    continue
                if msg.get("id") == req_id:
                    if "error" in msg:
                        raise RuntimeError(f"MCP error: {msg['error']}")
                    return msg.get("result") or {}
                # else: notification from server, ignore

    def notify(self, method: str, params: dict | None = None) -> None:
        if self._proc is None:
            self.start()
        with self._lock:
            proc = self._proc
            if proc is None:
                raise RuntimeError("MCP transport is closed")
            assert proc.stdin
            try:
                proc.stdin.write(json.dumps({"jsonrpc": "2.0", "method": method, "params": params or {}}) + "\n")
                proc.stdin.flush()
            except (BrokenPipeError, OSError) as e:
                raise RuntimeError("MCP server closed the connection") from e

    def close(self):
        with self._lock:
            proc = self._proc
            self._proc = None
        if proc:
            try:
                proc.terminate()
            except Exception:
                pass
            try:
                proc.wait(timeout=5)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
            for stream in (proc.stdin, proc.stdout):
                try:
                    if stream:
                        stream.close()
                except Exception:
                    pass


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
