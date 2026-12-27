"""FMB Studio's local OpenID Connect / ChatGPT-plan integration.

Uses the official open-source Sign in with ChatGPT flow. OAuth credentials live
only in this process, never in the editor or a file. Only host/account registration
metadata persists; saved accounts reauthorize after restart.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import math
import os
from pathlib import Path
import re
import secrets
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError, URLError
import uuid
import webbrowser

ISSUER = "https://auth.openai.com"
AUTHORIZE = ISSUER + "/api/accounts/authorize"
TOKEN = ISSUER + "/api/accounts/oauth/token"
JWKS = ISSUER + "/.well-known/jwks.json"
DISCOVERY = ISSUER + "/.well-known/openid-configuration"
RESOURCE = "https://api.openai.com/v1"
SCOPES = "openid profile email offline_access resource.invoke chatgpt.tokens.use.direct"
REQUIRED = {"resource.invoke", "chatgpt.tokens.use.direct"}
APP_NAME = "FMB Studio"
CALLBACK = "/auth/callback"
MAX_RESPONSE = 2_000_000
MAX_PROMPT = 256_000
MAX_ANSWER = 150_000


class SIWCError(RuntimeError):
    def __init__(self, message, status_code=400):
        super().__init__(message)
        self.status_code = status_code


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None  # Never send credentials to redirected hosts.


def _safe_error(status):
    if status == 401:
        return SIWCError("ChatGPT authorization expired or was revoked. Reconnect your account.", 401)
    if status == 403:
        return SIWCError("This ChatGPT account or workspace has not authorized plan usage.", 403)
    if status == 429:
        return SIWCError("ChatGPT plan usage limit reached or temporarily unavailable. Check ChatGPT usage settings.", 429)
    if status >= 500:
        return SIWCError("OpenAI is temporarily unavailable. Try again later.", 503)
    return SIWCError("OpenAI rejected the request. Reconnect your account or choose another listed model.", 400)


def _scope_set(value):
    return set(value.split()) if isinstance(value, str) else set()


def _nonempty(value, limit=32768):
    return isinstance(value, str) and 0 < len(value) <= limit and not any(ord(c) < 32 for c in value)


def _client_id(value):
    return isinstance(value, str) and bool(re.fullmatch(r"oaiapp_[A-Za-z0-9_-]{1,200}", value))


def _base64url(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _dependency():
    try:
        import jwt
        from jwt.algorithms import RSAAlgorithm  # noqa: F401
        import cryptography  # noqa: F401
        return jwt
    except ImportError:
        raise SIWCError("Install the optional ChatGPT sign-in support: python -m pip install -r requirements-chatgpt.txt", 503) from None


def _config_path():
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return base / "fmb-studio" / "chatgpt-registrations.json"


class SIWCManager:
    def __init__(self, config_path=None, open_browser=None, opener=None):
        self.path = Path(config_path) if config_path is not None else _config_path()
        self.open_browser = open_browser or webbrowser.open
        self.opener = opener or build_opener(NoRedirect())
        self.lock = threading.RLock()
        self.config = None
        self.sessions = {}
        self.active = None
        self.pending = None
        self.error = ""
        self.catalog = {}
        self.closed = False

    def _load(self):
        if self.config is not None:
            return
        try:
            if self.path.exists():
                if self.path.stat().st_size > 1_000_000:
                    raise ValueError()
                data = json.loads(self.path.read_text(encoding="utf-8"))
                host = data.get("host_id", "")
                if not isinstance(host, str) or not host.startswith("urn:uuid:") or uuid.UUID(host[9:]).version != 4:
                    raise ValueError()
                records = data.get("accounts", {})
                if not isinstance(records, dict) or len(records) > 100:
                    raise ValueError()
                accounts = {}
                for cid, record in records.items():
                    if not _client_id(cid) or not isinstance(record, dict) or not _nonempty(record.get("subject"), 500):
                        raise ValueError()
                    email = record.get("email", "")
                    if email and not _nonempty(email, 500):
                        raise ValueError()
                    accounts[cid] = {"subject": record["subject"], "email": email}
                self.config = {"host_id": host, "accounts": accounts}
            else:
                self.config = {"host_id": uuid.uuid4().urn, "accounts": {}}
        except (OSError, ValueError, TypeError, AttributeError):
            raise SIWCError("ChatGPT registration metadata is unreadable. Check FMB Studio's local configuration or use API-key mode.", 503) from None

    def _save(self):
        # Access/refresh/ID tokens are deliberately not part of this file.
        tmp = None
        try:
            self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            fd, name = tempfile.mkstemp(prefix="registrations-", dir=self.path.parent)
            tmp = Path(name)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                if os.name != "nt":
                    os.fchmod(f.fileno(), 0o600)
                json.dump(self.config, f, ensure_ascii=False)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self.path)
            tmp = None
        except OSError:
            raise SIWCError("Could not securely save ChatGPT registration metadata. Check the local configuration directory permissions.", 503) from None
        finally:
            if tmp is not None:
                try: tmp.unlink()
                except OSError: pass

    def _json(self, url, form=None, token=None, timeout=15):
        headers = {"Accept": "application/json"}
        data = None
        if form is not None:
            data = urlencode(form).encode("ascii")
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        if token is not None:
            headers["Authorization"] = "Bearer " + token
        req = Request(url, data=data, headers=headers)
        try:
            with self.opener.open(req, timeout=timeout) as resp:
                body = resp.read(MAX_RESPONSE + 1)
                if len(body) > MAX_RESPONSE:
                    raise SIWCError("OpenAI returned an oversized response.", 502)
                value = json.loads(body) if body else {}
                if not isinstance(value, dict):
                    raise ValueError()
                return value
        except HTTPError as e:
            status = e.code
            e.close()
            raise _safe_error(status) from None
        except (URLError, OSError, TimeoutError):
            raise SIWCError("Could not reach OpenAI securely. Check your connection and try again.", 503) from None
        except (ValueError, UnicodeError):
            raise SIWCError("OpenAI returned an unexpected response.", 502) from None

    def status(self):
        with self.lock:
            config_error = ""
            try:
                self._load()
                accounts = [dict(client_id=cid, email=rec["email"], label=(rec["email"] or "ChatGPT account") + " · " + cid[-8:]) for cid, rec in self.config["accounts"].items()]
            except SIWCError as exc:
                accounts = []
                config_error = str(exc)
            session = self.sessions.get(self.active)
            connected = bool(session and REQUIRED <= session["scopes"] and (session["expires"] > time.time() or session.get("refresh_token")))
            state = "connecting" if self.pending else "connected" if connected else "error" if self.error or config_error else "disconnected"
            return {"state": state, "connected": connected, "accounts": accounts,
                    "active_client_id": self.active if connected else None,
                    "email": session["email"] if connected else "", "error": self.error or config_error,
                    "models": self.catalog.get(self.active, []) if connected else []}

    def connect(self, client_id=None):
        _dependency()
        with self.lock:
            if self.closed:
                raise SIWCError("Studio is closing.", 503)
            self._load()
            if client_id is not None and (not isinstance(client_id, str) or client_id not in self.config["accounts"]):
                raise SIWCError("Choose a saved ChatGPT account or add a new account.")
            if self.pending:
                raise SIWCError("A ChatGPT sign-in is already in progress. Cancel it before starting another.", 409)
            self._save()  # Persist host ID before attempting authorization.
            p = {"state": secrets.token_urlsafe(32), "nonce": secrets.token_urlsafe(32),
                 "verifier": secrets.token_urlsafe(64), "client_id": client_id,
                 "deadline": time.monotonic() + 600, "consumed": False, "cancel": threading.Event()}
            manager = self

            class CallbackHandler(BaseHTTPRequestHandler):
                def log_message(self, *_):
                    pass  # Callback URL contains one-time code/state; never log it.
                def setup(self):
                    super().setup()
                    self.connection.settimeout(5)
                def do_GET(self):
                    try:
                        url = urlsplit(self.path)
                        if self.headers.get("Host") != "127.0.0.1:" + str(self.server.server_port) or url.path != CALLBACK or url.scheme or url.netloc or len(self.path) > 24000:
                            raise SIWCError("Not a valid FMB Studio callback.", 404)
                        query = parse_qs(url.query, keep_blank_values=True, max_num_fields=20)
                        manager._complete(p, query)
                        ok = True
                        message = "Sign-in is complete. Return to FMB Studio to continue."
                    except (SIWCError, ValueError) as e:
                        ok = False
                        message = "Sign-in was not completed. Return to FMB Studio for status."
                    body = ("<!doctype html><meta charset=utf-8><meta name=referrer content=no-referrer><title>FMB Studio</title><h1>FMB Studio</h1><p>" + message + "</p>").encode()
                    self.send_response(200 if ok else 400)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(body)))
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("Referrer-Policy", "no-referrer")
                    self.send_header("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'; base-uri 'none'")
                    self.end_headers()
                    try: self.wfile.write(body)
                    except OSError: pass
            try:
                listener = HTTPServer(("127.0.0.1", 0), CallbackHandler)
                listener.timeout = .35
            except OSError:
                raise SIWCError("Could not start the local sign-in callback listener.", 503) from None
            p["redirect"] = f"http://127.0.0.1:{listener.server_port}{CALLBACK}"
            self.pending = p
            self.error = ""
            params = {"client_id": client_id or "dynamic_agent_client", "ext_agent_host_id": self.config["host_id"],
                      "response_type": "code", "redirect_uri": p["redirect"], "scope": SCOPES, "resource": RESOURCE,
                      "state": p["state"], "nonce": p["nonce"], "code_challenge_method": "S256",
                      "code_challenge": _base64url(hashlib.sha256(p["verifier"].encode("ascii")).digest())}
            if not client_id:
                params["agent_name_hint"] = APP_NAME
            else:
                record = self.config["accounts"][client_id]
                if record["email"]:
                    params["login_hint"] = record["email"]
            url = AUTHORIZE + "?" + urlencode(params)

            def serve():
                try:
                    while not p["cancel"].is_set() and not p["consumed"] and time.monotonic() < p["deadline"]:
                        listener.handle_request()
                finally:
                    listener.server_close()
                    with self.lock:
                        if self.pending is p:
                            self.pending = None
                            if not self.error and not p["cancel"].is_set():
                                self.error = "ChatGPT sign-in timed out. Start again."
            threading.Thread(target=serve, daemon=True).start()
            try:
                opened = self.open_browser(url)
            except Exception:
                opened = False
            if not opened:
                p["cancel"].set()
                self.pending = None
                self.error = "Could not open your system browser. Check browser settings and retry."
                raise SIWCError(self.error, 503)
            return self.status()

    def _verify(self, token, client_id, nonce):
        jwt = _dependency()
        try:
            # The trusted JWKS endpoint is fixed. Ignore embedded keys/URLs.
            header = jwt.get_unverified_header(token)
            if header.get("alg") != "RS256" or not _nonempty(header.get("kid"), 500) or header.get("crit"):
                raise ValueError()
            records = self._json(JWKS).get("keys", [])
            matches = [k for k in records if isinstance(k, dict) and k.get("kid") == header["kid"] and k.get("kty") == "RSA" and k.get("use", "sig") == "sig" and k.get("alg", "RS256") == "RS256"]
            if len(matches) != 1:
                raise ValueError()
            key = jwt.algorithms.RSAAlgorithm.from_jwk(matches[0])
            claims = jwt.decode(token, key, algorithms=["RS256"], issuer=ISSUER, audience=client_id,
                                options={"require": ["iss", "aud", "sub", "exp", "iat", "nonce"]})
            if not _nonempty(claims.get("sub"), 500) or claims.get("nonce") != nonce:
                raise ValueError()
            audience = claims.get("aud")
            if (isinstance(audience, list) and len(audience) > 1 and claims.get("azp") != client_id) or ("azp" in claims and claims["azp"] != client_id):
                raise ValueError()
            return claims
        except SIWCError:
            raise
        except Exception:
            raise SIWCError("OpenAI sign-in identity could not be verified. Start sign-in again.", 401) from None

    def _tokens(self, result, old=None):
        access = result.get("access_token")
        ttl = result.get("expires_in")
        refresh = result.get("refresh_token", old.get("refresh_token") if old else None)
        scopes = _scope_set(result.get("scope")) if "scope" in result else old["scopes"] if old else set()
        token_type = result.get("token_type")
        if not _nonempty(access) or not isinstance(token_type, str) or token_type.lower() != "bearer" or isinstance(ttl, bool) or not isinstance(ttl, (int, float)) or not math.isfinite(ttl) or not 0 < ttl <= 31_536_000:
            raise SIWCError("OpenAI did not issue a valid session. Reconnect your account.", 401)
        if refresh is not None and not _nonempty(refresh):
            raise SIWCError("OpenAI returned an invalid renewal token.", 401)
        if not REQUIRED <= scopes:
            raise SIWCError("ChatGPT plan usage was not granted. Reconnect and explicitly approve plan usage or use an API key.", 403)
        return {"access_token": access, "refresh_token": refresh, "expires": time.time() + ttl, "scopes": scopes}

    def _complete(self, attempt, q):
        def one(name):
            vals = q.get(name, [])
            if len(vals) > 1:
                raise SIWCError("Invalid sign-in callback.")
            return vals[0] if vals else None
        with self.lock:
            if self.pending is not attempt or attempt["consumed"] or attempt["cancel"].is_set() or time.monotonic() >= attempt["deadline"]:
                raise SIWCError("Sign-in expired or already completed.")
            state = one("state")
            if not state or not hmac.compare_digest(state.encode(), attempt["state"].encode()):
                raise SIWCError("Sign-in state did not match.")
            attempt["consumed"] = True  # State-matched callback is one-use even on failure.
            try:
                if one("error"):
                    raise SIWCError("ChatGPT sign-in was declined or cancelled.", 403)
                cid = one("client_id") or attempt["client_id"]
                if not _client_id(cid) or (attempt["client_id"] and cid != attempt["client_id"]):
                    raise SIWCError("OpenAI returned an unexpected client registration.", 401)
                code = one("code")
                if not _nonempty(code, 16000):
                    raise SIWCError("OpenAI did not return a sign-in code.", 401)
                result = self._json(TOKEN, {"grant_type": "authorization_code", "client_id": cid,
                                   "code": code, "code_verifier": attempt["verifier"],
                                   "redirect_uri": attempt["redirect"], "resource": RESOURCE})
                if not _nonempty(result.get("id_token")):
                    raise SIWCError("OpenAI did not return a verified identity.", 401)
                claims = self._verify(result["id_token"], cid, attempt["nonce"])
                subject = claims["sub"]
                existing = self.config["accounts"].get(cid)
                if existing and existing["subject"] != subject:
                    raise SIWCError("OpenAI returned a different account. Add it as a new account instead.", 401)
                email = claims.get("email", "")
                if not _nonempty(email, 500):
                    email = ""
                self.config["accounts"][cid] = {"subject": subject, "email": email}
                try:
                    self._save()
                except SIWCError:
                    if existing: self.config["accounts"][cid] = existing
                    else: del self.config["accounts"][cid]
                    raise
                # The client registration may be reused even if plan scope wasn't granted.
                session = self._tokens(result)
                session["email"] = email
                self.sessions[cid] = session
                self.catalog.pop(cid, None)
                self.active = cid
                self.error = ""
            except SIWCError as exc:
                self.error = str(exc)
                raise
            except (ValueError, TypeError, AttributeError):
                self.error = "OpenAI returned an unexpected sign-in response."
                raise SIWCError(self.error, 502) from None
            finally:
                self.pending = None

    def _session(self):
        if self.pending:
            raise SIWCError("Finish the ChatGPT sign-in first.", 409)
        session = self.sessions.get(self.active)
        if not session or not REQUIRED <= session["scopes"]:
            raise SIWCError("Continue with ChatGPT before requesting a plan response.", 401)
        if session["expires"] < time.time() + 60:
            if not session.get("refresh_token"):
                self.sessions.pop(self.active, None)
                raise SIWCError("ChatGPT authorization expired. Reconnect your account.", 401)
            try:
                result = self._json(TOKEN, {"grant_type": "refresh_token", "client_id": self.active,
                                           "refresh_token": session["refresh_token"], "resource": RESOURCE})
                latest = self._tokens(result, session)
                latest["email"] = session["email"]
                self.sessions[self.active] = session = latest
            except SIWCError as exc:
                # An invalid or revoked refresh grant must not keep reporting connected.
                if exc.status_code in {400, 401, 403}:
                    self.sessions.pop(self.active, None)
                    self.catalog.pop(self.active, None)
                    self.error = "ChatGPT session could not be renewed. Reconnect your account."
                    raise SIWCError(self.error, 401) from None
                raise
        return session

    def models(self):
        with self.lock:
            session = self._session()
            try:
                data = self._json(RESOURCE + "/models", token=session["access_token"])
            except SIWCError as exc:
                if exc.status_code == 401:
                    self.sessions.pop(self.active, None)
                    self.catalog.pop(self.active, None)
                    self.error = str(exc)
                raise
            models = data.get("models")
            if not isinstance(models, list):
                raise SIWCError("OpenAI did not return this account's model catalog.", 502)
            listed = []
            seen = set()
            for model in models:
                if not isinstance(model, dict) or model.get("visibility") != "list": continue
                slug, name = model.get("slug"), model.get("display_name")
                if _nonempty(slug, 200) and _nonempty(name, 200) and slug not in seen:
                    seen.add(slug)
                    listed.append({"slug": slug, "display_name": name})
            self.catalog[self.active] = listed
            return listed

    def ask(self, model, prompt):
        if not isinstance(model, str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,200}", model) or not isinstance(prompt, str) or not prompt.strip():
            raise SIWCError("Choose a ChatGPT model and enter a prompt.")
        try:
            if len(prompt.encode("utf-8")) > MAX_PROMPT:
                raise SIWCError("ChatGPT prompt exceeds 256 KB.", 413)
        except UnicodeError:
            raise SIWCError("Prompt must be valid UTF-8 text.") from None
        with self.lock:
            session = self._session()
            if self.active not in self.catalog:
                self.models()
                session = self._session()
            if not any(m["slug"] == model for m in self.catalog[self.active]):
                raise SIWCError("Choose a model listed for your connected ChatGPT account.")
            try:
                answer = self._stream(session["access_token"], model, prompt)
                # No secret may reach the editor even if a malformed upstream returns one.
                # The ID token is never retained after identity validation.
                for credential in (session["access_token"], session.get("refresh_token")):
                    if credential:
                        answer = answer.replace(credential, "[credential redacted]")
                return answer
            except SIWCError as exc:
                if exc.status_code == 401:
                    self.sessions.pop(self.active, None)
                    self.catalog.pop(self.active, None)
                    self.error = str(exc)
                raise

    def _stream(self, access, model, prompt):
        payload = {"model": model, "input": [{"role": "user", "content": prompt}], "store": False, "stream": True}
        request = Request(RESOURCE + "/responses", data=json.dumps(payload).encode(), headers={"Authorization": "Bearer " + access, "Content-Type": "application/json", "Accept": "text/event-stream"})
        answer = []
        total = used = 0
        event_data = []
        deadline = time.monotonic() + 120
        try:
            with self.opener.open(request, timeout=25) as response:
                while True:
                    line = response.readline(256_001)
                    total += len(line)
                    if total > MAX_RESPONSE or len(line) > 256_000 or time.monotonic() > deadline:
                        raise SIWCError("ChatGPT response exceeded Studio's size or time limit.", 502)
                    if not line:
                        break
                    line = line.rstrip(b"\r\n")
                    if line.startswith(b"data:"):
                        event_data.append(line[5:].lstrip(b" "))
                    elif not line and event_data:
                        blob = b"\n".join(event_data)
                        event_data = []
                        if blob == b"[DONE]": break
                        event = json.loads(blob)
                        et = event.get("type")
                        if et == "response.output_text.delta":
                            delta = event.get("delta")
                            if not isinstance(delta, str): raise ValueError()
                            used += len(delta.encode("utf-8"))
                            if used > MAX_ANSWER: raise SIWCError("ChatGPT response exceeded Studio's answer limit.", 502)
                            answer.append(delta)
                        elif et == "response.completed":
                            text = "".join(answer)
                            if not text.strip(): raise SIWCError("ChatGPT completed without a text answer.", 502)
                            return text
                        elif et in {"response.failed", "response.incomplete", "error"}:
                            error = event.get("response", {}).get("error") or event.get("error") or {}
                            code = error.get("code") if isinstance(error, dict) else None
                            if code in {"subscription_sharing_usage_limit_exceeded", "subscription_sharing_usage_unavailable"}:
                                raise _safe_error(429)
                            raise SIWCError("ChatGPT did not complete the response. Try again later.", 502)
                raise SIWCError("ChatGPT connection closed before completing its answer.", 502)
        except HTTPError as exc:
            status = exc.code
            exc.close()
            raise _safe_error(status) from None
        except (URLError, OSError, TimeoutError):
            raise SIWCError("Could not complete the ChatGPT request securely. Check your connection.", 503) from None
        except (ValueError, UnicodeError, AttributeError, TypeError):
            raise SIWCError("ChatGPT returned an invalid stream.", 502) from None

    def _revoke(self, cid, session):
        if not session.get("refresh_token"):
            return True
        for attempt in range(2):
            try:
                discovery = self._json(DISCOVERY, timeout=7)
                endpoint = discovery.get("revocation_endpoint")
                parsed = urlsplit(endpoint) if isinstance(endpoint, str) else None
                if not parsed or parsed.scheme != "https" or parsed.netloc != "auth.openai.com" or parsed.query or parsed.fragment or not parsed.path.startswith("/") or discovery.get("issuer") != ISSUER:
                    return False
                self._json(endpoint, {"token": session["refresh_token"], "token_type_hint": "refresh_token", "client_id": cid}, timeout=7)
                return True
            except SIWCError as exc:
                if exc.status_code != 503: return False
                if attempt == 0: time.sleep(.3)
        return False

    def disconnect(self):
        with self.lock:
            if self.pending:
                self.pending["cancel"].set()
                self.pending = None
            cid = self.active
            session = self.sessions.pop(cid, None)
            self.catalog.pop(cid, None)
            self.active = None
            self.error = ""
            confirmed = not session or self._revoke(cid, session)
            if not confirmed:
                self.error = "Signed out locally. Remote revocation could not be confirmed; disconnect FMB Studio in ChatGPT Settings."
            return self.status() | {"revocation_confirmed": confirmed}

    def close(self):
        with self.lock:
            self.closed = True
            if self.pending: self.pending["cancel"].set()
            self.pending = None
            self.sessions.clear()
            self.catalog.clear()
            self.active = None
