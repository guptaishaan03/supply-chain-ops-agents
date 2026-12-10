"""MCP server (Phase C6): OpsGraph as tools any MCP client can drive.

Pedestal's engineering writing describes MCP-based tooling (GitHub,
Sentry, internal docs) around their agents. OpsGraph exposes the other
direction: the ops systems and agent actions themselves as MCP tools,
over the standard JSON-RPC stdio transport — so an external agent (or
the llm-gateway demos) can run order processing, read the human queue,
or ask the shipping Q&A through the protocol instead of a bespoke API.

Run: python -m opsgraph.mcp_server   (stdio JSON-RPC, one request per line)
"""
from __future__ import annotations
import json, sys

from .agents import (OpsAnalystAgent, OrderProcessingAgent, ShippingQAAgent)
from .context_layer import default_context
from .human_queue import HumanQueue
from .systems import Systems

class OpsGraphMCP:
    def __init__(self):
        self.systems = Systems.from_seed()
        self.ctx = default_context()
        self.queue = HumanQueue()

    def tools(self) -> list[dict]:
        return [
            {"name": "run_order_processing", "description": "Process all PO emails: enter clean orders in the ERP, escalate the rest.",
             "inputSchema": {"type": "object", "properties": {}}},
            {"name": "list_human_queue", "description": "List pending human-queue items (exceptions and approvals).",
             "inputSchema": {"type": "object", "properties": {}}},
            {"name": "get_inventory", "description": "Current stock for one SKU.",
             "inputSchema": {"type": "object", "properties": {"sku": {"type": "string"}}, "required": ["sku"]}},
            {"name": "analyst_findings", "description": "Run the ops analyst and return ranked findings with root causes.",
             "inputSchema": {"type": "object", "properties": {}}},
            {"name": "ask_shipping_qa", "description": "Ask a customs/shipping question, grounded in the knowledge base.",
             "inputSchema": {"type": "object", "properties": {"question": {"type": "string"}}, "required": ["question"]}},
        ]

    def call(self, name: str, args: dict) -> dict:
        if name == "run_order_processing":
            run = OrderProcessingAgent(self.systems, self.ctx, self.queue).run()
            return {"actions": run.actions, "escalations": run.escalations}
        if name == "list_human_queue":
            return {"pending": [{"id": i.id, "title": i.title, "reason": i.reason} for i in self.queue.pending()]}
        if name == "get_inventory":
            return {"sku": args["sku"], "stock": self.systems.inventory.get(args["sku"])}
        if name == "analyst_findings":
            _, findings = OpsAnalystAgent(self.systems, self.ctx, self.queue).run()
            return {"findings": findings}
        if name == "ask_shipping_qa":
            return ShippingQAAgent(self.systems, self.ctx, self.queue).answer(args["question"])
        raise KeyError(f"unknown tool {name}")

    def handle(self, req: dict) -> dict | None:
        method = req.get("method", "")
        rid = req.get("id")
        if method == "initialize":
            return {"jsonrpc": "2.0", "id": rid, "result": {
                "protocolVersion": "2024-11-05",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "opsgraph", "version": "0.2.0"}}}
        if method == "tools/list":
            return {"jsonrpc": "2.0", "id": rid, "result": {"tools": self.tools()}}
        if method == "tools/call":
            params = req.get("params", {})
            try:
                result = self.call(params.get("name", ""), params.get("arguments", {}))
                return {"jsonrpc": "2.0", "id": rid, "result": {
                    "content": [{"type": "text", "text": json.dumps(result)}]}}
            except Exception as e:
                return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32602, "message": str(e)}}
        if method.startswith("notifications/"):
            return None
        return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": f"method not found: {method}"}}

def main() -> None:
    server = OpsGraphMCP()
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            resp = server.handle(json.loads(line))
        except json.JSONDecodeError:
            continue
        if resp is not None:
            print(json.dumps(resp), flush=True)

if __name__ == "__main__":
    main()
