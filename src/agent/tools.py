import os
import sys
from contextlib import AsyncExitStack, asynccontextmanager
from uuid import uuid4

from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_mcp_adapters.tools import load_mcp_tools

from src.config import ROOT


@asynccontextmanager
async def connect(channel="demo", folder=None):
    web = channel == "web"
    env = {
        "PREP_WEB": str(int(web)),
        "PREP_OUTPUT_DIR": str(folder or ROOT / "outputs" / channel),
    }
    if web:
        env.update(
            {
                key: os.getenv(key, "")
                for key in ("PREP_STORAGE_URL", "PREP_AGENT_TOKEN")
            }
        )
    connections = {
        "prep": {
            "transport": "stdio",
            "command": sys.executable,
            "args": ["-m", "src.agent.mcp_server"],
            "cwd": str(ROOT),
            "env": env,
        }
    }
    if not web:
        server = (
            ROOT / "node_modules/@modelcontextprotocol/server-filesystem/dist/index.js"
        )
        connections["samples"] = {
            "transport": "stdio",
            "command": "node",
            "args": [str(server), str(ROOT / "data/samples")],
        }
    client = MultiServerMCPClient(connections)
    async with AsyncExitStack() as stack:
        tools = {}
        for name in connections:
            session = await stack.enter_async_context(client.session(name))
            allowed = (
                {"read_text_file"}
                if name == "samples"
                else {"save_prep_sheet", "compute_skill_overlap"}
            )
            discovered = await load_mcp_tools(session)
            if name == "prep" and {t.name for t in discovered} != allowed:
                raise ValueError("Unexpected prep tool list")
            tools.update({t.name: t for t in discovered if t.name in allowed})
            if allowed - tools.keys():
                raise ValueError("Missing required MCP tool")
        yield tools


async def call(tools, name, args, config):
    message = await tools[name].ainvoke(
        {"type": "tool_call", "name": name, "id": uuid4().hex, "args": args},
        config=config,
    )
    if message.status == "error":
        raise RuntimeError(f"{name} failed")
    if name == "read_text_file":
        return (
            message.content
            if isinstance(message.content, str)
            else message.content[0]["text"]
        )
    return message.artifact["structured_content"]
