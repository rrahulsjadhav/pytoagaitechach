"""Scratch FastAPI app that streams a fake answer as Server-Sent Events."""

import asyncio
import json
import logging
from collections.abc import AsyncIterator

import anyio
from fastapi import FastAPI, Query
from fastapi.responses import StreamingResponse

app = FastAPI(title="Atlas UI Playground SSE Demo")
logger = logging.getLogger(__name__)

FAKE_ANSWER = "This fake answer arrives one word at a time from the server."
FAIL_AFTER_WORDS = 5


class DisconnectAwareStreamingResponse(StreamingResponse):
    async def __call__(self, scope, receive, send) -> None:
        async with anyio.create_task_group() as task_group:
            async def stream_response() -> None:
                await self.stream_response(send)
                task_group.cancel_scope.cancel()

            task_group.start_soon(stream_response)
            await self.listen_for_disconnect(receive)
            task_group.cancel_scope.cancel()

        if self.background is not None:
            await self.background()


def sse_frame(event: str, data: dict[str, str]) -> str:
    """Encode one Server-Sent Event frame."""
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


async def stream_answer(fail: bool) -> AsyncIterator[str]:
    words = FAKE_ANSWER.split()
    try:
        for index, word in enumerate(words):
            if fail and index == FAIL_AFTER_WORDS:
                yield sse_frame(
                    "error",
                    {"message": "The fake answer failed halfway through the stream."},
                )
                return

            print(f"[SSE] sending word {index + 1}: {word}", flush=True)
            yield sse_frame("word", {"word": word})
            await asyncio.sleep(0.35)

        yield sse_frame("done", {"message": "Stream complete."})
    except asyncio.CancelledError:
        logger.info("SSE client disconnected; stopping answer generation.")
        raise
    finally:
        logger.info("SSE answer generator stopped.")
        print("[SSE] answer generator stopped.", flush=True)


@app.get("/stream")
async def stream(fail: bool = Query(default=False)) -> StreamingResponse:
    """Stream a fake answer; with `fail=true`, end with an SSE error event."""
    return DisconnectAwareStreamingResponse(
        stream_answer(fail),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )
