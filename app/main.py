from typing import Any, Literal

from fastapi import FastAPI
from pydantic import BaseModel

from app.store import store
from app.tools import TOOL_DEFINITIONS, TOOL_REGISTRY

app = FastAPI(title="Alcovia Assistant Tool Layer")


class ToolRequest(BaseModel):
    caller_id: str
    role: Literal["teen", "parent", "coach"]
    args: dict[str, Any] = {}


@app.get("/tools")
def get_tools():
    return {"tools": TOOL_DEFINITIONS}


@app.post("/reset")
def reset():
    store.reset()
    return {"ok": True, "data": {"status": "reset"}}


@app.post("/tools/{tool_name}")
def call_tool(tool_name: str, req: ToolRequest):
    handler = TOOL_REGISTRY.get(tool_name)
    if not handler:
        return {
            "ok": False,
            "error": {
                "code": "not_found",
                "message": f"Unknown tool '{tool_name}'. Call GET /tools to list available tools.",
            },
        }
    return handler(req.caller_id, req.role, req.args)