"""Local, model-independent reproduction of the rounding regression."""

import asyncio
import json
import sys
from pathlib import Path
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from langchain_core.callbacks import BaseCallbackHandler
from test_graph import MockModel

from src.agent.graph import analyze
from src.agent.tools import connect


class Recorder(BaseCallbackHandler):
    def __init__(self):
        self.events = []
        self.started = {}

    def on_tool_start(self, serialized, input_str, *, run_id, inputs=None, **kwargs):
        self.started[run_id] = (serialized["name"], inputs, perf_counter())

    def on_tool_end(self, output, *, run_id, **kwargs):
        name, inputs, start = self.started[run_id]
        event = {"tool": name, "elapsed_ms": round(1000 * (perf_counter() - start), 2)}
        if name == "compute_skill_overlap":
            event.update(inputs=inputs, result=output.artifact["structured_content"])
        self.events.append(event)


async def main():
    recorder = Recorder()
    async with connect("eval") as tools:
        state = await analyze(
            tools, MockModel(), sample="rounding", channel="eval", callbacks=[recorder]
        )
    print(
        json.dumps(
            {
                "source": "Local MCP callbacks with a test question generator",
                "case": "rounding",
                "tools": recorder.events,
                "expected": 13,
                "actual": state["gap"]["matchScore"],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    asyncio.run(main())
