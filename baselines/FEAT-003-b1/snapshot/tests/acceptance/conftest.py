"""Shared fixtures for all acceptance tests. Locked with FEAT-001's tests.

Runs the real API and the real web app against a throwaway database, with local stand-ins for outside services:
  Neon sign-in  a real Better Auth server (what Neon hosts), tables in the neon_auth schema, emails kept in memory
  Google        a small HTTP server that records token revocations and can be made unreachable
TEST_DATABASE_URL is an admin address on a disposable Postgres. A new database is made there for every run.
"""

import base64
import os
import secrets
import socket
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit, urlunsplit

import httpx
import psycopg
import pytest
from playwright.sync_api import Browser, BrowserContext, Page, sync_playwright
from psycopg.rows import dict_row

REPO = Path(__file__).parents[2]
API_DIR = REPO / "apps" / "api"
WEB_DIR = REPO / "apps" / "web"
API_ROLE = "howsure_api"

# Same shape as Neon: sign-in lives under a path, tokens are EdDSA, and issuer and audience are the bare origin.
AUTH_SERVER = """
import http from 'node:http';
import pg from 'pg';
import { betterAuth } from 'better-auth';
import { getMigrations } from 'better-auth/db/migration';
import { toNodeHandler } from 'better-auth/node';
import { jwt } from 'better-auth/plugins';

const { AUTH_PORT, AUTH_DATABASE_URL, WEB_URL } = process.env;
const origin = `http://localhost:${AUTH_PORT}`;
const outbox = [];
const send = kind => async ({ user, url }) => { outbox.push({ kind, to: user.email, url }); };

const auth = betterAuth({
  baseURL: origin,
  basePath: '/neondb/auth',
  secret: 'a-secret-that-only-exists-in-tests-0123456789',
  database: new pg.Pool({ connectionString: AUTH_DATABASE_URL, options: '-c search_path=neon_auth' }),
  trustedOrigins: [WEB_URL],
  rateLimit: { enabled: false },
  telemetry: { enabled: false },
  emailAndPassword: { enabled: true, requireEmailVerification: true, sendResetPassword: send('reset') },
  emailVerification: { sendOnSignUp: true, sendVerificationEmail: send('verify') },
  user: { deleteUser: { enabled: true } },
  advanced: { cookiePrefix: 'neon-auth', useSecureCookies: true, database: { generateId: 'uuid' } },
  plugins: [jwt({
    jwks: { jwksPath: '/.well-known/jwks.json' },
    jwt: { issuer: origin, audience: origin, expirationTime: '15m' },
  })],
});

await (await getMigrations(auth.options)).runMigrations();
const handle = toNodeHandler(auth);
http.createServer((req, res) => {
  if (req.url === '/outbox') { res.setHeader('content-type', 'application/json'); return res.end(JSON.stringify(outbox)); }
  return handle(req, res);
}).listen(Number(AUTH_PORT), () => console.log('ready'));
"""


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _on_database(url: str, name: str, user: str | None = None, password: str | None = None) -> str:
    parts = urlsplit(url)
    netloc = parts.netloc if user is None else f"{user}:{password}@{parts.netloc.rpartition('@')[2]}"
    return urlunsplit((parts.scheme, netloc, f"/{name}", parts.query, ""))


def _base_env() -> dict[str, str]:
    return {k: os.environ[k] for k in ("PATH", "HOME", "TMPDIR") if k in os.environ}


def _wait_until_up(name: str, url: str, process: subprocess.Popen, log: Path, seconds: float = 60) -> None:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if process.poll() is not None:
            break
        try:
            httpx.get(url, timeout=2)
            return
        except httpx.TransportError:
            time.sleep(0.1)
    raise RuntimeError(f"{name} did not start:\n{log.read_text()[-3000:]}")


def _stop(process: subprocess.Popen) -> None:
    process.terminate()
    try:
        process.wait(10)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


@dataclass(frozen=True)
class Database:
    admin_url: str
    api_url: str

    def rows(self, sql: str, params: object = None) -> list[dict]:
        """Runs one statement as the database owner, who sees every row."""
        with psycopg.connect(self.admin_url, row_factory=dict_row, autocommit=True) as conn:
            cursor = conn.execute(sql, params)
            return cursor.fetchall() if cursor.description else []

    def rows_as_api(self, sql: str, params: object = None, *, user_id: str | None = None) -> list[dict]:
        """Runs one statement as the API's own role, with app.user_id set the way the API sets it."""
        with psycopg.connect(self.api_url, row_factory=dict_row) as conn:
            if user_id is not None:
                conn.execute("select set_config('app.user_id', %s, true)", [str(user_id)])
            cursor = conn.execute(sql, params)
            return cursor.fetchall() if cursor.description else []


@pytest.fixture(scope="session")
def database() -> Iterator[Database]:
    admin = os.environ.get("TEST_DATABASE_URL")
    if not admin:
        pytest.fail("TEST_DATABASE_URL is not set. Run scripts/dev-setup.sh", pytrace=False)
    name = f"howsure_t_{secrets.token_hex(4)}"
    # Neon roles are made outside migrations, because they carry a password. The API's role is made here.
    password = "only-for-tests"
    with psycopg.connect(admin, autocommit=True) as conn:
        conn.execute(
            f"do $$ begin create role {API_ROLE}; exception when duplicate_object or unique_violation then null; end $$"
        )
        conn.execute(
            f"alter role {API_ROLE} login nosuperuser nobypassrls nocreatedb nocreaterole password '{password}'"
        )
        conn.execute(f"create database {name}")
    db = Database(_on_database(admin, name), _on_database(admin, name, API_ROLE, password))
    db.rows("create schema neon_auth")
    yield db
    with psycopg.connect(admin, autocommit=True) as conn:
        conn.execute(f"drop database {name} with (force)")


@dataclass(frozen=True)
class Urls:
    auth: str
    api: str
    web: str


@pytest.fixture(scope="session")
def urls() -> Urls:
    return Urls(
        auth=f"http://localhost:{_free_port()}/neondb/auth",
        api=f"http://127.0.0.1:{_free_port()}",
        web=f"http://localhost:{_free_port()}",
    )


@pytest.fixture(scope="session")
def auth_server(database: Database, urls: Urls, tmp_path_factory: pytest.TempPathFactory) -> Iterator[str]:
    log = tmp_path_factory.mktemp("auth") / "log.txt"
    env = _base_env() | {
        "AUTH_PORT": str(urlsplit(urls.auth).port),
        "AUTH_DATABASE_URL": database.admin_url,
        "WEB_URL": urls.web,
    }
    with log.open("w") as out:
        process = subprocess.Popen(
            ["node", "--input-type=module", "-e", AUTH_SERVER], cwd=REPO, env=env, stdout=out, stderr=out
        )
    try:
        _wait_until_up("sign-in server", f"{urls.auth}/ok", process, log)
        yield urls.auth
    finally:
        _stop(process)


@dataclass
class Google:
    """Stand-in for Google's token revocation endpoint."""

    url: str
    reachable: bool = True
    revoked: list[str] = field(default_factory=list)


@pytest.fixture(scope="session")
def _google_server() -> Iterator[Google]:
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            body = self.rfile.read(int(self.headers.get("content-length", 0))).decode()
            if not google.reachable:
                self.close_connection = True
                self.connection.close()
                return
            google.revoked += (parse_qs(urlsplit(self.path).query) | parse_qs(body)).get("token", [])
            self.send_response(200)
            self.send_header("content-type", "application/json")
            self.send_header("content-length", "2")
            self.end_headers()
            self.wfile.write(b"{}")

        def log_message(self, *_: object) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    google = Google(f"http://127.0.0.1:{server.server_port}/revoke")
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield google
    server.shutdown()


@pytest.fixture
def google(_google_server: Google) -> Iterator[Google]:
    _google_server.reachable = True
    _google_server.revoked.clear()
    yield _google_server
    _google_server.reachable = True


@pytest.fixture(scope="session")
def api_env(database: Database, auth_server: str, _google_server: Google) -> dict[str, str]:
    """The API's environment. Migrations have run, after sign-in made its own tables, as on Neon."""
    env = _base_env() | {
        "PYTHONDONTWRITEBYTECODE": "1",
        "DATABASE_URL": database.api_url,
        "NEON_AUTH_BASE_URL": auth_server,
        "NEON_AUTH_JWKS_URL": f"{auth_server}/.well-known/jwks.json",
        "GOOGLE_REVOKE_URL": _google_server.url,
        "TOKEN_ENCRYPTION_KEY": base64.b64encode(bytes(range(32))).decode(),
        "AUDIT_HASH_KEY": base64.b64encode(bytes(range(32, 64))).decode(),
    }
    subprocess.run(
        [sys.executable, "-m", "howsure.store.migrate"],
        cwd=API_DIR,
        env=env | {"MIGRATION_DATABASE_URL": database.admin_url},
        check=True,
    )
    return env


@pytest.fixture(scope="session")
def api_url(api_env: dict[str, str], urls: Urls, tmp_path_factory: pytest.TempPathFactory) -> Iterator[str]:
    log = tmp_path_factory.mktemp("api") / "log.txt"
    port = str(urlsplit(urls.api).port)
    with log.open("w") as out:
        process = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "howsure.main:app", "--host", "127.0.0.1", "--port", port],
            cwd=API_DIR,
            env=api_env,
            stdout=out,
            stderr=out,
        )
    try:
        _wait_until_up("API", f"{urls.api}/health", process, log)
        yield urls.api
    finally:
        _stop(process)


@pytest.fixture(scope="session")
def api(api_url: str) -> Iterator[httpx.Client]:
    """Calls the API without signing in. Add `headers=user.headers` to call it as a user."""
    with httpx.Client(base_url=api_url, timeout=20) as client:
        yield client


@pytest.fixture
def run_job(api_env: dict[str, str]) -> Callable[[str], None]:
    """run_job("google_revoke") runs howsure.jobs.google_revoke once, as a Neon trigger would."""

    def run(name: str) -> None:
        subprocess.run(
            [sys.executable, "-m", f"howsure.jobs.{name}"], cwd=API_DIR, env=api_env, check=True, timeout=60
        )

    return run


@dataclass
class SignInSession:
    """One signed-in device. `headers` is what the web app sends to the API."""

    id: str
    headers: dict[str, str]
    client: httpx.Client

    def sign_out(self) -> None:
        self.client.post("/sign-out", json={}).raise_for_status()


@dataclass
class User:
    id: str
    name: str
    email: str
    password: str
    sessions: list[SignInSession]
    _sign_in: Callable[[str, str, str], SignInSession]

    @property
    def headers(self) -> dict[str, str]:
        return self.sessions[0].headers

    def sign_in(self, device: str = "Another device") -> SignInSession:
        self.sessions.append(self._sign_in(self.email, self.password, device))
        return self.sessions[-1]


@pytest.fixture(scope="session")
def outbox(auth_server: str) -> Callable[[str, str], str]:
    """outbox(email, "verify" | "reset") waits for that email and returns the newest link in it."""

    def newest_link(email: str, kind: str) -> str:
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            mails = httpx.get(auth_server.removesuffix("/neondb/auth") + "/outbox").json()
            links = [m["url"] for m in mails if m["to"] == email.lower() and m["kind"] == kind]
            if links:
                return links[-1]
            time.sleep(0.1)
        raise AssertionError(f"no {kind} email was sent to {email}")

    return newest_link


@pytest.fixture(scope="session")
def new_email() -> Callable[[], str]:
    return lambda: f"person-{secrets.token_hex(5)}@example.com"


@pytest.fixture
def make_user(
    auth_server: str, urls: Urls, outbox: Callable, new_email: Callable
) -> Iterator[Callable[..., User]]:
    """make_user() registers, verifies and signs in a new person directly at the sign-in service."""
    clients: list[httpx.Client] = []

    def client(device: str) -> httpx.Client:
        clients.append(
            httpx.Client(base_url=auth_server, headers={"origin": urls.web, "user-agent": device}, timeout=20)
        )
        return clients[-1]

    def sign_in(email: str, password: str, device: str) -> SignInSession:
        c = client(device)
        signed_in = c.post("/sign-in/email", json={"email": email, "password": password})
        signed_in.raise_for_status()
        # The cookies are marked Secure, which httpx will not send over plain http.
        c.headers["cookie"] = "; ".join(v.split(";")[0] for v in signed_in.headers.get_list("set-cookie"))
        current = c.get("/get-session")
        current.raise_for_status()
        session_id = current.json()["session"]["id"]
        token = current.headers["set-auth-jwt"]
        return SignInSession(
            session_id, {"authorization": f"Bearer {token}", "x-sign-in-session": session_id}, c
        )

    def make(name: str = "Sam Rivera", device: str = "First device") -> User:
        email, password = new_email(), f"pw-{secrets.token_hex(8)}"
        c = client(device)
        c.post("/sign-up/email", json={"name": name, "email": email, "password": password}).raise_for_status()
        assert c.get(outbox(email, "verify")).status_code in (200, 302)
        session = sign_in(email, password, device)
        user_id = session.client.get("/get-session").json()["user"]["id"]
        return User(user_id, name, email, password, [session], sign_in)

    yield make
    for c in clients:
        c.close()


@pytest.fixture(scope="session")
def web_url(
    api_url: str, auth_server: str, urls: Urls, tmp_path_factory: pytest.TempPathFactory
) -> Iterator[str]:
    """A production build of the web app, because that is what the browser will install."""
    log = tmp_path_factory.mktemp("web") / "log.txt"
    env = _base_env() | {
        "NEXT_TELEMETRY_DISABLED": "1",
        "NEON_AUTH_BASE_URL": auth_server,
        "NEON_AUTH_COOKIE_SECRET": "a-cookie-secret-that-only-exists-in-tests",
        "HOWSURE_API_URL": api_url,
    }
    next_bin = str(REPO / "node_modules" / "next" / "dist" / "bin" / "next")
    with log.open("w") as out:
        built = subprocess.run(
            ["node", next_bin, "build"], check=False, cwd=WEB_DIR, env=env, stdout=out, stderr=out
        )
    if built.returncode != 0:
        raise RuntimeError(f"the web app did not build:\n{log.read_text()[-3000:]}")
    with log.open("w") as out:
        process = subprocess.Popen(
            ["node", next_bin, "start", "--port", str(urlsplit(urls.web).port)],
            cwd=WEB_DIR,
            env=env,
            stdout=out,
            stderr=out,
        )
    try:
        _wait_until_up("web app", urls.web, process, log)
        yield urls.web
    finally:
        _stop(process)


@pytest.fixture(scope="session")
def browser() -> Iterator[Browser]:
    with sync_playwright() as p:
        # channel="chromium" is the full browser, which can answer whether an app is installable.
        browser = p.chromium.launch(channel="chromium")
        yield browser
        browser.close()


@pytest.fixture
def new_context(browser: Browser, web_url: str) -> Iterator[Callable[..., BrowserContext]]:
    """new_context(**options) opens a separate device: its own cookies, and any Playwright context option."""
    contexts: list[BrowserContext] = []

    def make(**options: object) -> BrowserContext:
        context = browser.new_context(
            **{"base_url": web_url, "timezone_id": "Europe/Berlin", "locale": "en-US"} | options
        )
        context.set_default_timeout(10_000)
        contexts.append(context)
        return context

    yield make
    for context in contexts:
        context.close()


@pytest.fixture
def page(new_context: Callable[..., BrowserContext]) -> Page:
    return new_context().new_page()
