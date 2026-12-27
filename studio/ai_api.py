"""Explicit user-triggered OpenAI Responses API client, no third-party packages."""
import http.client
import json
import re
import ssl
import time
import threading

HOST = "api.openai.com"
PATH = "/v1/responses"
TIMEOUT = 30
MAX_PROMPT = 240_000
MAX_RESPONSE = 512 * 1024
MAX_ANSWER = 40_000
SLOT = threading.BoundedSemaphore(1)

class AskError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status

def validate_ask(payload):
    if not isinstance(payload, dict):
        raise AskError(400, "Expected a JSON object.")
    key=payload.get("api_key")
    if not isinstance(key,str) or not re.fullmatch(r"sk-[A-Za-z0-9_-]{12,500}",key):
        raise AskError(400, "Enter a valid OpenAI API key in the key field.")
    model=payload.get("model")
    # Only OpenAI chat/reasoning model IDs, with optional dated snapshots.
    # Availability depends on the user's API project, not on this validator.
    if not isinstance(model,str) or not re.fullmatch(r"(?:gpt-[a-z0-9][a-z0-9._-]{0,70}|o[1-9][a-z0-9._-]{0,70})",model):
        raise AskError(400, "Enter an OpenAI model ID, such as gpt-4.1-mini.")
    prompt=payload.get("prompt")
    try: valid=isinstance(prompt,str) and bool(prompt.strip()) and len(prompt.encode("utf-8"))<=MAX_PROMPT
    except UnicodeError: valid=False
    if not valid:
        raise AskError(400, "Prompt must be nonempty text under 240 KB.")
    if key in prompt:
        raise AskError(400, "Remove your API key from the prompt before sending.")
    return key,model,prompt

def status_error(status):
    if status in (401,403): return AskError(502,"OpenAI rejected the API credentials or project permissions. Check your API key and model access.")
    if status==429: return AskError(429,"OpenAI rate limit or API quota reached. Check your API project billing and limits.")
    if status in (400,404): return AskError(502,"OpenAI rejected the request or model. Check the model ID and API project access.")
    if status>=500: return AskError(502,"The OpenAI API is temporarily unavailable. Please retry later.")
    return AskError(502,"The OpenAI API returned an unexpected response.")

def ask(payload):
    key,model,prompt=validate_ask(payload)
    if not SLOT.acquire(blocking=False):
        raise AskError(429,"An AI request is already in progress. Wait before sending again.")
    connection=None
    try:
        # Fixed TLS host/path, certificate and hostname verification, no redirects,
        # no SDK logging, no proxy inheritance, and no request/response persistence.
        connection=http.client.HTTPSConnection(HOST,timeout=TIMEOUT,context=ssl.create_default_context())
        deadline=time.monotonic()+TIMEOUT
        request=json.dumps({"model":model,"input":prompt,"store":False,"max_output_tokens":1600},ensure_ascii=False).encode("utf-8")
        connection.request("POST",PATH,body=request,headers={"Authorization":"Bearer "+key,"Content-Type":"application/json","Accept":"application/json","Connection":"close"})
        response=connection.getresponse()
        if response.status!=200:
            raise status_error(response.status)
        data=bytearray()
        while True:
            left=deadline-time.monotonic()
            if left<=0: raise AskError(504,"OpenAI request timed out. Please retry.")
            if connection.sock is not None: connection.sock.settimeout(left)
            chunk=response.read1(min(32768,MAX_RESPONSE+1-len(data)))
            if not chunk: break
            data.extend(chunk)
            if len(data)>MAX_RESPONSE: raise AskError(502,"OpenAI response exceeded Studio's size limit.")
        try:
            parsed=json.loads(data)
            if not isinstance(parsed,dict): raise ValueError()
            if parsed.get("status")=="failed": raise AskError(502,"OpenAI could not complete the answer.")
            outputs=[]
            for item in parsed.get("output",[]):
                if not isinstance(item,dict) or item.get("type")!="message":continue
                for content in item.get("content",[]):
                    if isinstance(content,dict) and content.get("type")=="output_text" and isinstance(content.get("text"),str):
                        outputs.append(content["text"])
            answer="\n".join(outputs).strip()
        except (ValueError,TypeError,KeyError,UnicodeError):
            raise AskError(502,"OpenAI returned an unreadable response.") from None
        if not answer:
            raise AskError(502,"OpenAI returned no text answer. Try another model or revise the prompt.")
        # Do not reveal a key even if an upstream response unexpectedly echoes it.
        answer=answer.replace(key,"[REDACTED API KEY]")
        return {"answer":answer[:MAX_ANSWER]+("\n[Answer truncated by Studio.]" if len(answer)>MAX_ANSWER else "")}
    except AskError:raise
    except TimeoutError:
        raise AskError(504,"OpenAI request timed out. Please retry.") from None
    except (OSError,http.client.HTTPException,ValueError):
        raise AskError(502,"Could not connect securely to OpenAI. Check your internet connection and try again.") from None
    finally:
        if connection is not None:
            try:connection.close()
            except OSError:pass
        SLOT.release()
