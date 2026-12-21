"""Streaming terminal agent that discovers Atlas HTTP and stdio MCP servers."""

import argparse
import asyncio
import json
import logging
import os
import sys
from collections.abc import Awaitable, Callable
from contextlib import AsyncExitStack
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from mcp import ClientSession, StdioServerParameters, stdio_client
from mcp.client.streamable_http import streamable_http_client
from openai import AsyncOpenAI

PLAYGROUND_DIR = Path(__file__).resolve().parent
REPOSITORY_ROOT = PLAYGROUND_DIR.parents[1]
DEFAULT_TRACKER_URL = "http://127.0.0.1:8000/mcp"
DEFAULT_FILES_ROOT = REPOSITORY_ROOT / "data"
DEFAULT_MAX_TURNS = 8
LOGGER = logging.getLogger(__name__)


def _function_tool_schema(server_name: str, tool: Any) -> dict[str, Any]:
    return {
        "type": "function",
        "function": {
            "name": tool.name,
            "description": f"{server_name}: {tool.description or tool.name}",
            "parameters": tool.input_schema,
        },
    }


def _format_tool_result(result: Any) -> str:
    parts = [
        item.text for item in result.content if getattr(item, "type", None) == "text"
    ]
    if result.structured_content is not None:
        parts.append(json.dumps(result.structured_content, ensure_ascii=False))
    if result.is_error:
        return "MCP tool returned an error: " + ("\n".join(parts) or "unknown error")
    return "\n".join(parts) if parts else "(Tool returned no text content.)"


async def _discover_prompt(session: ClientSession, goal: str) -> list[dict[str, str]]:
    prompts = await session.list_prompts()
    prompt = next(
        (
            candidate
            for candidate in prompts.prompts
            if candidate.name == "atlas_ticket_assistant"
        ),
        None,
    )
    if prompt is None:
        names = ", ".join(candidate.name for candidate in prompts.prompts) or "(none)"
        raise RuntimeError(
            "Atlas tracker does not expose the reusable "
            f"'atlas_ticket_assistant' prompt. Available prompts: {names}"
        )
    result = await session.get_prompt(
        prompt.name,
        arguments={"goal": goal},
    )
    return [
        {
            "role": message.role,
            "content": message.content.text
            if getattr(message.content, "type", None) == "text"
            else json.dumps(message.content.model_dump(), ensure_ascii=False),
        }
        for message in result.messages
    ]


async def _chat_turn(
    client: AsyncOpenAI,
    *,
    model: str,
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]],
    on_event: Callable[[dict[str, Any]], Awaitable[None]] | None = None,
) -> tuple[dict[str, Any], bool]:
    response = await client.chat.completions.create(
        model=model,
        messages=messages,
        tools=tools,
        tool_choice="auto",
        temperature=0,
        max_tokens=800,
        stream=True,
    )
    content_parts: list[str] = []
    tool_calls: dict[int, dict[str, Any]] = {}
    async for chunk in response:
        if not chunk.choices:
            continue
        delta = chunk.choices[0].delta
        if delta.content:
            content_parts.append(delta.content)
            if on_event is None:
                print(delta.content, end="", flush=True)
            else:
                await on_event({"type": "token", "text": delta.content})
        for partial in delta.tool_calls or []:
            call = tool_calls.setdefault(
                partial.index,
                {
                    "id": "",
                    "type": "function",
                    "function": {"name": "", "arguments": ""},
                },
            )
            if partial.id:
                call["id"] += partial.id
            if partial.function:
                if partial.function.name:
                    call["function"]["name"] += partial.function.name
                if partial.function.arguments:
                    call["function"]["arguments"] += partial.function.arguments
    if content_parts and on_event is None:
        print(flush=True)
    assistant_message: dict[str, Any] = {
        "role": "assistant",
        "content": "".join(content_parts) or None,
    }
    if tool_calls:
        assistant_message["tool_calls"] = [
            tool_calls[index] for index in sorted(tool_calls)
        ]
    return assistant_message, bool(tool_calls)


async def _run_connected_agent(
    client: AsyncOpenAI,
    *,
    goal: str,
    tracker_url: str,
    files_root: Path,
    model: str,
    max_turns: int = DEFAULT_MAX_TURNS,
    on_event: Callable[[dict[str, Any]], Awaitable[None]] | None = None,
) -> None:
    if not goal.strip():
        raise ValueError("A user goal is required.")
    if max_turns < 1:
        raise ValueError("max_turns must be at least 1.")

    files_root = files_root.resolve()
    files_root.mkdir(parents=True, exist_ok=True)
    files_server_script = PLAYGROUND_DIR / "atlas_mcp_servers.py"
    file_server_params = StdioServerParameters(
        command=sys.executable,
        args=[
            str(files_server_script),
            "--files-stdio",
            "--files-root",
            str(files_root),
        ],
        cwd=str(REPOSITORY_ROOT),
    )
    async with AsyncExitStack() as stack:
        tracker_read, tracker_write = await stack.enter_async_context(
            streamable_http_client(tracker_url)
        )
        files_read, files_write = await stack.enter_async_context(
            stdio_client(file_server_params)
        )
        tracker_session = await stack.enter_async_context(
            ClientSession(tracker_read, tracker_write)
        )
        files_session = await stack.enter_async_context(
            ClientSession(files_read, files_write)
        )
        await tracker_session.initialize()
        await files_session.initialize()

        sessions = {
            "tracker": tracker_session,
            "files": files_session,
        }
        tools: list[dict[str, Any]] = []
        tool_sessions: dict[str, ClientSession] = {}
        for server_name, session in sessions.items():
            listed = await session.list_tools()
            for discovered_tool in listed.tools:
                if discovered_tool.name in tool_sessions:
                    raise RuntimeError(
                        f"Duplicate MCP tool name: {discovered_tool.name}"
                    )
                tool_sessions[discovered_tool.name] = session
                tools.append(_function_tool_schema(server_name, discovered_tool))

        prompt_messages = await _discover_prompt(tracker_session, goal)
        messages: list[dict[str, Any]] = [
            {
                "role": "system",
                "content": (
                    "You are Atlas, a helpful ticket-support copilot. Use the "
                    "MCP tools to perform ticket lookups, create tickets, list "
                    "open tickets, and read or write local files when useful. "
                    "Only say an operation succeeded when its MCP tool result "
                    "confirms success. Ask the user for required missing "
                    "details before creating a ticket. Never invent ticket data."
                ),
            },
            *prompt_messages,
        ]
        LOGGER.info(
            "Discovered %d MCP tools and reusable prompt '%s'.",
            len(tools),
            "atlas_ticket_assistant",
        )
        for _ in range(max_turns):
            assistant_message, has_tool_calls = await _chat_turn(
                client,
                model=model,
                messages=messages,
                tools=tools,
                on_event=on_event,
            )
            messages.append(assistant_message)
            if not has_tool_calls:
                return

            for call in assistant_message["tool_calls"]:
                name = call["function"]["name"]
                session = tool_sessions.get(name)
                arguments: dict[str, Any] = {}
                if on_event is not None:
                    await on_event(
                        {
                            "type": "tool_start",
                            "name": name,
                            "arguments": call["function"]["arguments"],
                        }
                    )
                if session is None:
                    observation = f"Unknown MCP tool requested: {name}"
                else:
                    try:
                        arguments = json.loads(call["function"]["arguments"])
                    except json.JSONDecodeError as exc:
                        raise ValueError(
                            f"Model returned invalid JSON for tool {name}: {exc}"
                        ) from exc
                    print(f"[MCP] {name}({json.dumps(arguments, ensure_ascii=False)})")
                    result = await session.call_tool(name, arguments)
                    observation = _format_tool_result(result)
                    if result.is_error:
                        LOGGER.warning("MCP tool %s returned an error.", name)
                if on_event is not None:
                    await on_event(
                        {
                            "type": "tool_result",
                            "name": name,
                            "result": observation,
                            "is_error": observation.startswith(
                                "MCP tool returned an error:"
                            ),
                        }
                    )
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": call["id"],
                        "content": observation,
                    }
                )
            raise RuntimeError(
                f"Agent reached its {max_turns}-turn limit before completing."
            )


async def run_agent(
    *,
    goal: str,
    tracker_url: str,
    files_root: Path,
    model: str,
    max_turns: int = DEFAULT_MAX_TURNS,
    api_key: str,
    base_url: str | None = None,
    timeout: float = 30,
    max_retries: int = 2,
    on_event: Callable[[dict[str, Any]], Awaitable[None]] | None = None,
) -> None:
    client_options: dict[str, Any] = {
        "api_key": api_key,
        "timeout": timeout,
        "max_retries": max_retries,
    }
    if base_url:
        client_options["base_url"] = base_url
    async with AsyncOpenAI(**client_options) as client:
        await _run_connected_agent(
            client,
            goal=goal,
            tracker_url=tracker_url,
            files_root=files_root,
            model=model,
            max_turns=max_turns,
            on_event=on_event,
        )


async def _run_cli(args: argparse.Namespace) -> None:
    load_dotenv(PLAYGROUND_DIR / ".env", override=False)
    load_dotenv(PLAYGROUND_DIR.parent / ".env", override=False)
    from llm_settings import LLMSettings

    settings = LLMSettings(_env_file=None)
    api_key = (
        settings.llm_api_key.get_secret_value()
        if settings.llm_api_key is not None
        else ""
    )
    if not api_key:
        raise RuntimeError(
            "ATLAS_LLM_API_KEY is required. Set it in backend/playground/.env "
            "or backend/.env."
        )
    await run_agent(
        goal=args.goal,
        tracker_url=args.tracker_url,
        files_root=args.files_root,
        model=args.model or settings.llm_model,
        max_turns=args.max_turns,
        api_key=api_key,
        base_url=settings.llm_base_url,
        timeout=settings.llm_timeout_seconds,
        max_retries=settings.llm_max_retries,
    )


def main(argv: list[str] | None = None) -> None:
    load_dotenv(PLAYGROUND_DIR / ".env", override=False)
    load_dotenv(PLAYGROUND_DIR.parent / ".env", override=False)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "goal",
        nargs="?",
        help=(
            "Goal such as 'get status for ticket 1205', 'create a high priority "
            "hardware ticket for VPN disconnects', or 'list open tickets'."
        ),
    )
    parser.add_argument(
        "--tracker-url",
        default=os.getenv("ATLAS_TRACKER_MCP_URL", DEFAULT_TRACKER_URL),
    )
    parser.add_argument(
        "--files-root",
        type=Path,
        default=Path(os.getenv("ATLAS_FILES_ROOT", DEFAULT_FILES_ROOT)),
    )
    parser.add_argument("--model")
    parser.add_argument("--max-turns", type=int, default=DEFAULT_MAX_TURNS)
    args = parser.parse_args(argv)
    args.goal = args.goal or input("What would you like Atlas to do? ").strip()
    if not args.goal:
        parser.error("Provide a user goal.")

    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    asyncio.run(_run_cli(args))


if __name__ == "__main__":
    main()
