"""Offline OAuth tests: synthetic identity keys/credentials, mocked OpenAI HTTP.
No OpenAI sign-in, account usage or paid inference is performed.
"""
import base64
import hashlib
import io
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
from unittest.mock import patch

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from siwc import SIWCManager, SIWCError, TOKEN, JWKS, RESOURCE, DISCOVERY, ISSUER, REQUIRED
import studio

CID = "oaiapp_mock_12345678"
SUCCESS = b'data: {"type":"response.output_text.delta","delta":"Hello "}\n\ndata: {"type":"response.output_text.delta","delta":"world"}\n\ndata: {"type":"response.completed"}\n\n'


class FakeOpenAI:
    def __init__(self, key):
        self.key = key
        self.calls = []
        self.claims = {}
        self.signing_key = key
        self.scope = "openid profile email offline_access resource.invoke chatgpt.tokens.use.direct"
        self.stream = SUCCESS
        self.fail_refresh = False
        self.fail_revoke = False
        self.revoke_endpoint = ISSUER + "/test/revoke"
        self.host = None
        self.token_type = "Bearer"
        self.expiry = 3600
        self.refresh_count = 0

    def json(self, obj):
        return io.BytesIO(json.dumps(obj).encode())

    def open(self, req, timeout):
        self.calls.append(req)
        if req.full_url == TOKEN:
            p = {k: v[0] for k, v in parse_qs(req.data.decode()).items()}
            if p["grant_type"] == "refresh_token":
                self.refresh_count += 1
                if self.fail_refresh: raise HTTPError(TOKEN, 400, "mock", {}, io.BytesIO(b""))
                return self.json({"access_token": "mock_new_access", "refresh_token": "mock_rotated_refresh", "token_type": "Bearer", "expires_in": 3600})
            claims = {"iss": ISSUER, "sub": "mock_subject", "aud": p["client_id"], "exp": int(time.time()) + 600, "iat": int(time.time()), "nonce": self.host["nonce"], "email": "test@example.invalid"}
            claims.update(self.claims)
            id_token = jwt.encode(claims, self.signing_key, algorithm="RS256", headers={"kid": "mock_key"})
            return self.json({"access_token": "mock_access", "refresh_token": "mock_refresh", "token_type": self.token_type, "expires_in": self.expiry, "scope": self.scope, "id_token": id_token})
        if req.full_url == JWKS:
            pub = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(self.key.public_key()))
            return self.json({"keys": [pub | {"kid": "mock_key", "use": "sig", "alg": "RS256"}]})
        if req.full_url == RESOURCE + "/models":
            return self.json({"models": [{"slug": "mock-model", "display_name": "Mock Model", "visibility": "list"}, {"slug": "hidden", "display_name": "Hidden", "visibility": "hidden"}]})
        if req.full_url == RESOURCE + "/responses":
            return io.BytesIO(self.stream)
        if req.full_url == DISCOVERY:
            return self.json({"issuer": ISSUER, "revocation_endpoint": self.revoke_endpoint})
        if req.full_url == self.revoke_endpoint:
            if self.fail_revoke: raise URLError("fake network error containing secret which must not leak")
            return io.BytesIO(b"")
        raise AssertionError("Unexpected URL: " + req.full_url)


class SIWCTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "registrations.json"
        self.fake = FakeOpenAI(self.key)
        self.url = None
        self.manager = SIWCManager(self.path, self.browser, self.fake)

    def tearDown(self):
        self.manager.close()
        self.tmp.cleanup()

    def browser(self, url):
        self.url = url
        self.fake.host = {k: v[0] for k, v in parse_qs(urlsplit(url).query).items()}
        return True

    def callback(self, params=None, expected=200):
        auth = self.fake.host
        values = {"state": auth["state"], "code": "mock_code", "client_id": CID}
        if params: values.update(params)
        try:
            with urlopen(auth["redirect_uri"] + "?" + urlencode(values), timeout=5) as response:
                self.assertEqual(response.status, expected)
                text = response.read().decode()
        except HTTPError as e:
            self.assertEqual(e.code, expected)
            text = e.read().decode()
        self.assertNotIn("mock_code", text)
        self.assertNotIn("mock_access", text)

    def login(self):
        self.manager.connect()
        self.callback()
        self.assertTrue(self.manager.status()["connected"])

    def test_registration_pkce_and_model_response(self):
        status = self.manager.connect()
        self.assertEqual(status["state"], "connecting")
        a = self.fake.host
        self.assertEqual(urlsplit(self.url).netloc, "auth.openai.com")
        self.assertEqual(a["client_id"], "dynamic_agent_client")
        self.assertEqual(a["agent_name_hint"], "FMB Studio")
        self.assertEqual(a["resource"], RESOURCE)
        self.assertEqual(a["code_challenge_method"], "S256")
        self.assertEqual(urlsplit(a["redirect_uri"]).hostname, "127.0.0.1")
        self.assertTrue(REQUIRED <= set(a["scope"].split()))
        self.assertEqual(json.loads(self.path.read_text())["host_id"], a["ext_agent_host_id"])
        self.callback()
        req = self.fake.calls[0]
        p = {k: v[0] for k, v in parse_qs(req.data.decode()).items()}
        self.assertEqual(p["client_id"], CID)
        self.assertEqual(p["redirect_uri"], a["redirect_uri"])
        self.assertEqual(base64.urlsafe_b64encode(hashlib.sha256(p["code_verifier"].encode()).digest()).rstrip(b"=").decode(), a["code_challenge"])
        self.assertEqual(self.manager.status()["email"], "test@example.invalid")
        self.assertEqual(self.manager.models(), [{"slug": "mock-model", "display_name": "Mock Model"}])
        self.assertEqual(self.manager.ask("mock-model", "Explain my C code"), "Hello world")
        last = self.fake.calls[-1]
        self.assertEqual(last.get_header("Authorization"), "Bearer mock_access")
        self.assertEqual(json.loads(last.data), {"model": "mock-model", "input": [{"role": "user", "content": "Explain my C code"}], "store": False, "stream": True})
        self.assertNotIn("mock_access", self.path.read_text())
        self.assertNotIn("mock_refresh", self.path.read_text())
        self.assertNotIn("mock_access", json.dumps(self.manager.status()))
        self.assertNotIn("mock_refresh", json.dumps(self.manager.status()))

    def test_wrong_state_rejected_without_exchange(self):
        self.manager.connect()
        self.callback({"state": "forged"}, 400)
        self.assertEqual(self.fake.calls, [])
        self.callback()
        self.assertTrue(self.manager.status()["connected"])

    def test_denied_callback_no_exchange(self):
        self.manager.connect()
        self.callback({"error": "access_denied"}, 400)
        self.assertFalse(self.manager.status()["connected"])
        self.assertEqual(self.fake.calls, [])

    def test_new_registration_requires_issued_id(self):
        self.manager.connect()
        self.callback({"client_id": "dynamic_agent_client"}, 400)
        self.assertEqual(self.fake.calls, [])

    def test_invalid_nonce(self):
        self.fake.claims = {"nonce": "mismatch"}
        self.manager.connect(); self.callback(expected=400)
        self.assertFalse(self.manager.status()["connected"])

    def test_invalid_issuer(self):
        self.fake.claims = {"iss": "https://example.invalid"}
        self.manager.connect(); self.callback(expected=400)
        self.assertFalse(self.manager.status()["connected"])

    def test_invalid_audience(self):
        self.fake.claims = {"aud": "different-client"}
        self.manager.connect(); self.callback(expected=400)
        self.assertFalse(self.manager.status()["connected"])

    def test_expired_identity(self):
        self.fake.claims = {"exp": int(time.time())-10}
        self.manager.connect(); self.callback(expected=400)
        self.assertFalse(self.manager.status()["connected"])

    def test_untrusted_signing_key(self):
        self.fake.signing_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self.manager.connect(); self.callback(expected=400)
        self.assertFalse(self.manager.status()["connected"])

    def test_access_and_refresh_credentials_never_echo(self):
        self.login(); self.manager.models()
        self.fake.stream = b'data: {"type":"response.output_text.delta","delta":"mock_access mock_refresh"}\n\ndata: {"type":"response.completed"}\n\n'
        answer=self.manager.ask("mock-model", "test")
        self.assertNotIn("mock_access", answer); self.assertNotIn("mock_refresh", answer)
        self.assertIn("credential redacted", answer)

    def test_close_clears_tokens_without_network_or_credential_files(self):
        self.login(); before=len(self.fake.calls)
        self.manager.close()
        self.assertEqual(before,len(self.fake.calls))
        self.assertEqual(self.manager.sessions,{})
        self.assertNotIn("mock_access",self.path.read_text())

    def test_invalid_scope(self):
        self.fake.scope = "openid profile email"
        self.manager.connect(); self.callback(expected=400)
        self.assertFalse(self.manager.status()["connected"])
        with self.assertRaises(SIWCError): self.manager.ask("mock-model", "prompt")
        self.assertNotIn(RESOURCE + "/responses", [r.full_url for r in self.fake.calls])

    def test_reauthorize_same_host_client(self):
        self.login()
        host = self.fake.host["ext_agent_host_id"]
        st = self.manager.disconnect()
        self.assertTrue(st["revocation_confirmed"])
        self.assertFalse(st["connected"])
        self.manager.close()
        self.manager = SIWCManager(self.path, self.browser, self.fake)
        self.manager.connect(CID)
        self.assertEqual(self.fake.host["ext_agent_host_id"], host)
        self.assertEqual(self.fake.host["client_id"], CID)
        self.assertNotIn("agent_name_hint", self.fake.host)
        self.callback()
        self.assertTrue(self.manager.status()["connected"])

    def test_wrong_saved_subject_does_not_replace_registration(self):
        self.login(); self.manager.disconnect()
        self.manager.connect(CID)
        self.fake.claims = {"sub": "different-user"}
        self.callback(expected=400)
        self.assertFalse(self.manager.status()["connected"])
        self.assertEqual(json.loads(self.path.read_text())["accounts"][CID]["subject"], "mock_subject")

    def test_wrong_reauthorization_client(self):
        self.login(); self.manager.disconnect()
        self.manager.connect(CID)
        before = len(self.fake.calls)
        self.callback({"client_id":"oaiapp_different"}, 400)
        self.assertEqual(len(self.fake.calls), before)

    def test_refresh_rotates_credentials(self):
        self.login()
        self.manager.sessions[CID]["expires"] = time.time() - 1
        self.manager.models()
        self.assertEqual(self.fake.refresh_count, 1)
        self.assertEqual(self.fake.calls[-1].get_header("Authorization"), "Bearer mock_new_access")
        self.assertTrue(self.manager.disconnect()["revocation_confirmed"])
        self.assertIn("token=mock_rotated_refresh", self.fake.calls[-1].data.decode())

    def test_refresh_failure_clears_connection(self):
        self.login()
        self.manager.sessions[CID]["expires"] = time.time() - 1
        self.fake.fail_refresh = True
        with self.assertRaises(SIWCError): self.manager.models()
        self.assertFalse(self.manager.status()["connected"])

    def test_revoke_error_is_clear_and_local_tokens_removed(self):
        self.login(); self.fake.fail_revoke = True
        st = self.manager.disconnect()
        self.assertFalse(st["revocation_confirmed"])
        self.assertIn("Remote revocation could not be confirmed", st["error"])
        self.assertEqual(self.manager.sessions, {})
        self.assertNotIn("secret", st["error"])

    def test_revoke_discovery_other_host_refused(self):
        self.login(); self.fake.revoke_endpoint = "https://untrusted.example.invalid/revoke"
        self.assertFalse(self.manager.disconnect()["revocation_confirmed"])
        self.assertNotIn(self.fake.revoke_endpoint, [r.full_url for r in self.fake.calls])

    def test_incomplete_stream_rejected(self):
        self.login(); self.manager.models(); self.fake.stream = b'data: {"type":"response.output_text.delta","delta":"partial"}\n\n'
        with self.assertRaisesRegex(SIWCError, "before completing"): self.manager.ask("mock-model", "prompt")

    def test_usage_limit_stream(self):
        self.login(); self.manager.models(); self.fake.stream = b'data: {"type":"response.failed","response":{"error":{"code":"subscription_sharing_usage_limit_exceeded"}}}\n\n'
        with self.assertRaises(SIWCError) as exc: self.manager.ask("mock-model", "prompt")
        self.assertEqual(exc.exception.status_code, 429)

    def test_unlisted_model_not_sent(self):
        self.login(); self.manager.models()
        with self.assertRaises(SIWCError): self.manager.ask("hidden", "prompt")
        self.assertNotIn(RESOURCE+"/responses", [r.full_url for r in self.fake.calls])

    def test_cancel_pending(self):
        self.manager.connect()
        st = self.manager.disconnect()
        self.assertFalse(st["connected"])
        self.assertEqual(st["state"], "disconnected")
        self.assertEqual(self.fake.calls, [])

    def test_http_routes_are_protected_and_connected(self):
        server = studio.StudioServer(("127.0.0.1", 0), siwc=self.manager)
        thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
        def post(route, value, authorized=True):
            headers = {"Content-Type": "application/json"}
            if authorized: headers.update({"X-Studio-Token": server.token, "Origin": server.origin})
            request = Request(server.origin+"/api/chatgpt/"+route, data=json.dumps(value).encode(), headers=headers)
            with urlopen(request, timeout=5) as response: return json.loads(response.read())
        try:
            with self.assertRaises(HTTPError) as exc: post("connect", {}, False)
            self.assertEqual(exc.exception.code,403)
            self.assertEqual(post("status", {})["state"], "disconnected")
            self.assertEqual(post("connect", {})["state"], "connecting")
            self.callback()
            self.assertTrue(post("status", {})["connected"])
            self.assertEqual(post("models", {})["models"][0]["slug"],"mock-model")
            self.assertEqual(post("ask", {"model":"mock-model","prompt":"example"}),{"answer":"Hello world"})
            self.assertTrue(post("disconnect", {})["revocation_confirmed"])
        finally:
            server.shutdown(); server.server_close(); thread.join()


if __name__ == "__main__": unittest.main(verbosity=2)
