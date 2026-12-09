import json
import unittest

from fastapi.testclient import TestClient
from stream_sse_demo import app


class SSEStreamingTests(unittest.TestCase):
    def setUp(self) -> None:
        self.client = TestClient(app)

    def test_stream_sends_words_then_done_event(self) -> None:
        with self.client.stream("GET", "/stream") as response:
            body = "".join(response.iter_text())

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.headers["content-type"],
            "text/event-stream; charset=utf-8",
        )
        self.assertIn("event: word\ndata: ", body)
        self.assertIn("event: done\ndata: ", body)
        self.assertNotIn("event: error", body)

        data_events = [
            json.loads(line.removeprefix("data: "))
            for line in body.splitlines()
            if line.startswith("data: ")
        ]
        words = [event["word"] for event in data_events if "word" in event]
        self.assertEqual(
            words,
            ["This", "fake", "answer", "arrives", "one", "word", "at", "a", "time", "from", "the", "server."],
        )

    def test_fail_mode_finishes_with_error_event(self) -> None:
        with self.client.stream("GET", "/stream?fail=true") as response:
            body = "".join(response.iter_text())

        frames = [frame for frame in body.split("\n\n") if frame]
        self.assertEqual(response.status_code, 200)
        self.assertEqual(frames[-1].splitlines()[0], "event: error")
        self.assertIn(
            '"message": "The fake answer failed halfway through the stream."',
            frames[-1],
        )
        self.assertEqual(sum(frame.startswith("event: word") for frame in frames), 5)


if __name__ == "__main__":
    unittest.main()
