"""
mcp_server.py — MCP-сервер, предоставляющий fill_sixmo_form как инструмент.

Запуск:
    python mcp_server.py
"""

from __future__ import annotations

import asyncio
import json
import sys

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import CallToolResult, TextContent, Tool

from automation import FormInput, default_payload_template, run_form_automation

app = Server("sixmo-form-automation")


@app.list_tools()
async def list_tools() -> list[Tool]:
    return [
        Tool(
            name="fill_sixmo_form",
            description=(
                "Автоматически проходит форму на https://sixmo.ru/, "
                "может принять payload с ответами и данными текстового файла, "
                "и возвращает структурированный результат."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "payload": {
                        "type": "object",
                        "description": (
                            "JSON payload с ключами answers и artifact_file. "
                            "Для answers используйте названия полей house, owl_name, school, platform, quidditch_item. "
                            "Если payload не передан, используются значения по умолчанию."
                        ),
                        "default": default_payload_template(),
                    },
                    "headless": {
                        "type": "boolean",
                        "default": True,
                        "description": "Запускать браузер без графического интерфейса.",
                    },
                },
            },
        )
    ]


@app.call_tool()
async def call_tool(name: str, arguments: dict) -> CallToolResult:
    if name != "fill_sixmo_form":
        raise ValueError(f"Unknown tool: {name}")

    payload = arguments.get("payload") or {}
    inp = FormInput.from_payload(
        payload,
        headless=arguments.get("headless", True),
    )

    loop = asyncio.get_running_loop()
    result = await loop.run_in_executor(None, run_form_automation, inp)
    data = result.as_dict()

    summary = (
        f"success={data['success']}\n"
        f"final_identifier={data['final_identifier']}\n"
        f"completed_at={data['completed_at']}\n"
        f"flow_id={data['flow_id']}\n"
        f"error={data['error']}"
    )

    return CallToolResult(
        content=[TextContent(type="text", text=summary + "\n\n" + json.dumps(data, ensure_ascii=False, indent=2))],
        structuredContent=data,
        isError=not result.success,
    )


async def _serve() -> None:
    async with stdio_server() as (r, w):
        await app.run(r, w, app.create_initialization_options())


def mcp_main() -> None:
    print("[sixmo-mcp] запуск", file=sys.stderr)
    asyncio.run(_serve())


if __name__ == "__main__":
    mcp_main()
