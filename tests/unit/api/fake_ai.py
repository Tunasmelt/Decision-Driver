"""A local stand-in for the AI service. A test file takes it with `ai = fake_ai.ai`."""

import json
import threading
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

TOKEN = "ai-token-that-only-exists-in-tests"
USAGE = {"promptTokenCount": 500, "candidatesTokenCount": 800, "thoughtsTokenCount": 200}


@dataclass(frozen=True)
class Request:
    path: str
    headers: dict[str, str]
    body: dict

    @property
    def data(self) -> dict:
        return json.loads(self.body["contents"][0]["parts"][0]["text"])


@dataclass(frozen=True)
class Reply:
    status: int = 200
    body: bytes = b""
    slowly: bool = False  # One byte at a time, 20 a second.


def generated(answer: object, finish: str = "STOP", usage: object = USAGE) -> Reply:
    """What the AI service sends when the model wrote `answer`."""
    text = answer if isinstance(answer, str) else json.dumps(answer)
    parts = [{"text": "Let me think.", "thought": True}, {"text": text[:5]}, {"text": text[5:]}]
    candidate = {"content": {"role": "model", "parts": parts}, "finishReason": finish}
    return Reply(body=json.dumps({"candidates": [candidate], "usageMetadata": usage}).encode())


@dataclass
class FakeAi:
    """Gives the replies in turn. Each is made from the request, so it can also do something during the call."""

    requests: list[Request] = field(default_factory=list)
    replies: list[Callable[[Request], Reply | None]] = field(default_factory=list)  # None hangs up.
    closing: threading.Event = field(default_factory=threading.Event)

    def never(self, _: Request) -> None:
        """A reply that doesn't come before the test ends."""
        self.closing.wait(20)


@pytest.fixture
def ai(monkeypatch: pytest.MonkeyPatch) -> Iterator[FakeAi]:
    fake = FakeAi()

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            body = json.loads(self.rfile.read(int(self.headers["content-length"])))
            request = Request(self.path, {k.lower(): v for k, v in self.headers.items()}, body)
            fake.requests.append(request)
            reply = fake.replies.pop(0)(request) if fake.replies else Reply(500)
            if reply is None:
                self.close_connection = True
                return
            self.send_response(reply.status)
            self.send_header("content-length", str(len(reply.body)))
            self.end_headers()
            if not reply.slowly:
                self.wfile.write(reply.body)
                return
            for byte in reply.body:
                if fake.closing.wait(0.05):
                    return
                self.wfile.write(bytes([byte]))

        def log_message(self, *_: object) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.handle_error = lambda *_: None  # The API may stop listening, which is no failure here.
    threading.Thread(target=server.serve_forever, args=[0.02], daemon=True).start()
    monkeypatch.setenv("NEON_AI_GATEWAY_BASE_URL", f"http://127.0.0.1:{server.server_port}")
    monkeypatch.setenv("NEON_AI_GATEWAY_TOKEN", TOKEN)
    monkeypatch.delenv("AI_SMALL_MODEL", raising=False)
    monkeypatch.delenv("AI_DECISION_MODEL", raising=False)
    yield fake
    fake.closing.set()
    server.shutdown()
    server.server_close()
