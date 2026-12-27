"""Mocked provider integration tests through the actual Studio HTTP server."""
import json, unittest, threading, urllib.request, urllib.error
from unittest.mock import patch, Mock
import studio, ai_api

KEY="sk-test-only-dummy-secret-000123"
def request_payload(**overrides):
    return {"api_key":KEY,"model":"gpt-4.1-mini","prompt":"Explain the compiler warning.",**overrides}

class AskTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server=studio.StudioServer(("127.0.0.1",0))
        threading.Thread(target=cls.server.serve_forever,daemon=True).start()
    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown();cls.server.server_close()
    def request(self,path,payload=None,authorized=True):
        headers={}
        if payload is not None:
            headers={"Content-Type":"application/json","Origin":self.server.origin,"X-Studio-Token":self.server.token if authorized else "wrong"}
        req=urllib.request.Request(self.server.origin+path,data=json.dumps(payload).encode() if payload is not None else None,headers=headers)
        try:
            with urllib.request.urlopen(req,timeout=10) as res:
                return res.status,res.read()
        except urllib.error.HTTPError as res:
            return res.code,res.read()
    def result(self,payload,authorized=True):
        status,body=self.request("/api/ask",payload,authorized)
        return status,json.loads(body)
    def mocked(self,status=200,response=None,raw=None):
        connection=Mock()
        connection.sock=None
        provider=Mock(status=status)
        provider.read1.side_effect=[raw if raw is not None else json.dumps(response or {"output":[{"type":"message","content":[{"type":"output_text","text":"Try a semicolon."}]}]}).encode(),b""]
        connection.getresponse.return_value=provider
        return connection
    def test_success_actual_http(self):
        conn=self.mocked()
        with patch("ai_api.http.client.HTTPSConnection",return_value=conn) as constructor:
            status,res=self.result(request_payload())
            self.assertEqual(status,200);self.assertEqual(res,{"answer":"Try a semicolon."})
            constructor.assert_called_once()
            self.assertEqual(constructor.call_args.args,("api.openai.com",))
            self.assertTrue(constructor.call_args.kwargs["context"].check_hostname)
            self.assertEqual(conn.request.call_args.args,("POST","/v1/responses"))
            body=json.loads(conn.request.call_args.kwargs["body"])
            self.assertFalse(body["store"]);self.assertEqual(body["input"],request_payload()["prompt"])
            self.assertNotIn("api_key",body);self.assertEqual(conn.request.call_args.kwargs["headers"]["Authorization"],"Bearer "+KEY)
            conn.close.assert_called_once()
    def test_no_send_until_explicit(self):
        with patch("ai_api.http.client.HTTPSConnection") as ctor:
            for url in ("/","/app.js","/style.css"):
                self.assertEqual(self.request(url)[0],200)
            self.assertEqual(self.request("/api/stop",{})[0],200)
            self.assertEqual(self.result(request_payload(),False)[0],403)
            ctor.assert_not_called()
    def test_bad_key_model_prompt_or_secret_in_prompt(self):
        with patch("ai_api.http.client.HTTPSConnection") as ctor:
            for invalid in (request_payload(api_key=""),request_payload(api_key="not-an-openai-key"),request_payload(api_key=KEY+"\nX-Test: yes"),request_payload(model="https://bad.invalid/"),request_payload(model=""),request_payload(prompt=""),request_payload(prompt="a"*240001),request_payload(prompt="don't leak "+KEY)):
                status,body=self.result(invalid)
                self.assertEqual(status,400)
                self.assertNotIn(KEY,json.dumps(body))
            ctor.assert_not_called()
    def test_provider_errors_never_echo(self):
        for status,expected in [(401,502),(403,502),(404,502),(429,429),(500,502),(302,502)]:
            conn=self.mocked(status=status,raw=(KEY+" raw provider text").encode())
            with patch("ai_api.http.client.HTTPSConnection",return_value=conn):
                code,body=self.result(request_payload())
                self.assertEqual(code,expected)
                self.assertNotIn(KEY,json.dumps(body))
                self.assertNotIn("raw provider text",json.dumps(body))
                conn.getresponse.return_value.read1.assert_not_called()
    def test_redact_and_ignore_reasoning(self):
        response={"output":[{"type":"reasoning","content":[{"type":"output_text","text":"ignored"}]},{"type":"message","content":[{"type":"output_text","text":"first "+KEY},{"type":"output_text","text":"second"}]}]}
        with patch("ai_api.http.client.HTTPSConnection",return_value=self.mocked(response=response)):
            status,body=self.result(request_payload())
            self.assertEqual(status,200);self.assertNotIn(KEY,body["answer"]);self.assertNotIn("ignored",body["answer"])
    def test_malformed_large_and_empty_provider_response(self):
        for raw in (b"{nonsense",b"{}",b"x"*(ai_api.MAX_RESPONSE+1)):
            with patch("ai_api.http.client.HTTPSConnection",return_value=self.mocked(raw=raw)):
                self.assertEqual(self.result(request_payload())[0],502)
    def test_timeout_and_network_error(self):
        for error,expected in [(TimeoutError(KEY),504),(OSError(KEY),502)]:
            conn=Mock()
            conn.request.side_effect=error
            with patch("ai_api.http.client.HTTPSConnection",return_value=conn):
                code,body=self.result(request_payload())
                self.assertEqual(code,expected);self.assertNotIn(KEY,json.dumps(body))
    def test_limit_concurrent_requests(self):
        self.assertTrue(ai_api.SLOT.acquire(blocking=False))
        try:
            with patch("ai_api.http.client.HTTPSConnection") as constructor:
                self.assertEqual(self.result(request_payload())[0],429)
                constructor.assert_not_called()
        finally: ai_api.SLOT.release()
if __name__=="__main__": unittest.main(verbosity=2)
