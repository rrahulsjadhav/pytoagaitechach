"""Demonstrate asyncio gather, concurrency limits, failures, and blocking calls."""

import asyncio
import time
from typing import TypeAlias

Result: TypeAlias = int | Exception


async def run_batch(
    *,
    task_count: int = 20,
    limit: int | None = None,
    raise_on: int | None = None,
    block_on: int | None = None,
    delay: float = 0.3,
) -> tuple[float, int, int, list[Exception]]:
    """Run fake fetches and return elapsed time, peak, successes, and errors."""
    if task_count < 1:
        raise ValueError("task_count must be at least 1")
    if limit is not None and limit < 1:
        raise ValueError("limit must be at least 1")

    semaphore = asyncio.Semaphore(limit if limit is not None else task_count)
    active = 0
    peak = 0

    async def fake_fetch(task_id: int) -> Result:
        nonlocal active, peak
        async with semaphore:
            active += 1
            peak = max(peak, active)
            try:
                if task_id == raise_on:
                    raise ValueError(f"fake fetch {task_id} failed")
                if task_id == block_on:
                    time.sleep(delay)  # Deliberately blocks the event-loop thread.
                else:
                    await asyncio.sleep(delay)
                return task_id
            finally:
                active -= 1

    started = time.perf_counter()
    results = await asyncio.gather(
        *(fake_fetch(task_id) for task_id in range(task_count)),
        return_exceptions=True,
    )
    elapsed = time.perf_counter() - started

    errors = [result for result in results if isinstance(result, Exception)]
    successes = len(results) - len(errors)
    return elapsed, peak, successes, errors


async def main() -> None:
    elapsed, peak, successes, errors = await run_batch()
    print(
        f"uncapped:          {elapsed:.2f}s, peak={peak}, "
        f"successes={successes}, errors={len(errors)}"
    )

    elapsed, peak, successes, errors = await run_batch(limit=5)
    print(
        f"cap=5:             {elapsed:.2f}s, peak={peak}, "
        f"successes={successes}, errors={len(errors)}"
    )

    elapsed, peak, successes, errors = await run_batch(limit=5, raise_on=3)
    print(
        f"cap=5, task 3 fails:{elapsed:.2f}s, peak={peak}, "
        f"successes={successes}, errors={errors}"
    )

    elapsed, peak, successes, errors = await run_batch(block_on=0)
    print(
        f"one time.sleep:    {elapsed:.2f}s, peak={peak}, "
        f"successes={successes}, errors={len(errors)}"
    )
    print("time.sleep blocks the event loop, delaying every other task.")


if __name__ == "__main__":
    asyncio.run(main())
