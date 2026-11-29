"""The app-facing client: chat, structured JSON, option scoring, grounded answers and tool calls."""
import json
import math
import re
import string
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Dict, Iterator, List, Optional, Sequence, Union

from . import host as _host
from .dates import ground_dates, today_line
from .errors import HostUnavailable, PIError, RequestFailed

Messages = List[Dict[str, Any]]
NOT_IN_DOCUMENT = "NOT_IN_DOCUMENT"
LETTERS = string.ascii_uppercase


@dataclass
class Choice:
    """Result of Client.choose(): the best option and the probability of every option."""
    index: int
    option: str
    probability: float
    probabilities: List[float]
    coverage: float  # share of the model's next-token probability that landed on option letters (low = unsure/confused)


@dataclass
class ToolCall:
    name: str
    arguments: Dict[str, Any]
    id: Optional[str] = None


@dataclass
class Answer:
    """Result of Client.answer(..., detailed=True)."""
    text: str
    found: bool
    evidence: str = ""
    raw: Dict[str, Any] = field(default_factory=dict)


def connect(app_id: Optional[str] = None, bundle_dir=None, *, timeout: float = 180, fetch: bool = False,
            ground_dates: bool = True) -> "Client":
    """Find (or install and start) the shared host and return a Client.

    app_id      a stable id for your app; registers it so uninstalling another app keeps the model.
    bundle_dir  the 'pi' folder you ship with your app (pi-host + package.json + runtime + models).
    fetch       download missing models (slim installs) instead of failing.
    """
    info = _host.ensure(app_id, bundle_dir, timeout=timeout, fetch=fetch)
    return Client(info, app_id=app_id, bundle_dir=bundle_dir, ground_dates=ground_dates)


class Client:
    def __init__(self, info: dict, app_id=None, bundle_dir=None, ground_dates=True, request_timeout=600):
        self.info = info
        self.app_id = app_id
        self.bundle_dir = bundle_dir
        self.ground_dates = ground_dates
        self.request_timeout = request_timeout

    # ------------------------------------------------------------------ transport
    def _request(self, path, body=None, stream=False, _retry=True):
        data = None if body is None else json.dumps(body).encode("utf-8")
        req = urllib.request.Request(self.info["base_url"] + path, data=data, method="GET" if body is None else "POST",
                                     headers={"Authorization": "Bearer " + self.info["token"],
                                              "Content-Type": "application/json"})
        try:
            resp = _host._opener.open(req, timeout=self.request_timeout)
        except urllib.error.HTTPError as e:
            msg = e.read().decode("utf-8", "replace")
            try:
                msg = json.loads(msg)["error"]["message"]
            except Exception:
                pass
            raise RequestFailed(e.code, msg) from None
        except (urllib.error.URLError, ConnectionError, TimeoutError) as e:
            if not _retry:
                raise HostUnavailable(f"host not reachable: {e}") from None
            self.reconnect()  # the host may have restarted on a new port
            return self._request(path, body, stream, _retry=False)
        if stream:
            return resp
        with resp:
            return json.loads(resp.read().decode("utf-8"))

    def reconnect(self):
        self.info = _host.ensure(self.app_id, self.bundle_dir)

    def health(self) -> bool:
        return _host.is_healthy(self.info)

    def warm(self) -> float:
        """Wake the model if the host put it to sleep after being idle (sleep frees most of its VRAM; waking
        takes ~1.5 s). Call it when a scene or screen that will use the model opens. Returns seconds taken."""
        import time
        t = time.perf_counter()
        self._request("/completion", {"prompt": "Hi", "n_predict": 1, "cache_prompt": False})
        return time.perf_counter() - t

    @property
    def backend(self) -> str:
        """'cuda', 'vulkan' or 'cpu'. On 'cpu' expect ~10x slower generation: ask for shorter replies."""
        return self.info.get("backend", "")

    # ------------------------------------------------------------------ helpers
    def _messages(self, prompt, messages, system, today):
        msgs: Messages = [dict(m) for m in (messages or [])]
        if prompt is not None:
            msgs.append({"role": "user", "content": prompt})
        if not msgs:
            raise PIError("give a prompt or messages")
        sys_parts = []
        if system:
            sys_parts.append(system)
        if self.ground_dates and today is not False:
            now = None if today in (None, True) else today
            sys_parts.append(today_line(now))
            for m in msgs:
                if m.get("role") == "user" and isinstance(m.get("content"), str):
                    m["content"] = ground_dates(m["content"], now)
        if sys_parts:
            if msgs[0].get("role") == "system":
                msgs[0]["content"] = "\n\n".join([msgs[0]["content"]] + sys_parts)
            else:
                msgs.insert(0, {"role": "system", "content": "\n\n".join(sys_parts)})
        return msgs

    def _body(self, msgs, max_tokens, temperature, stop, extra):
        body = {"messages": msgs, "max_tokens": max_tokens, "temperature": temperature,
                "chat_template_kwargs": {"enable_thinking": False}}
        if stop:
            body["stop"] = stop
        body.update(extra)
        return body

    # ------------------------------------------------------------------ public API
    def chat(self, prompt: Optional[str] = None, *, messages: Optional[Messages] = None, system: Optional[str] = None,
             max_tokens: int = 256, temperature: float = 0.7, stop: Optional[Sequence[str]] = None,
             stream: bool = False, today=None, **extra) -> Union[str, Iterator[str]]:
        """Free-text reply. stream=True returns an iterator of text pieces.

        today: None = use the real date for grounding, a date to pin it, False to switch grounding off."""
        msgs = self._messages(prompt, messages, system, today)
        body = self._body(msgs, max_tokens, temperature, stop, extra)
        if stream:
            body["stream"] = True
            return self._stream(body)
        r = self._request("/v1/chat/completions", body)
        return r["choices"][0]["message"].get("content") or ""

    def _stream(self, body) -> Iterator[str]:
        resp = self._request("/v1/chat/completions", body, stream=True)
        with resp:
            for raw in resp:
                line = raw.decode("utf-8").strip()
                if not line.startswith("data: ") or line == "data: [DONE]":
                    continue
                d = json.loads(line[6:])
                for ch in d.get("choices", []):
                    piece = (ch.get("delta") or {}).get("content")
                    if piece:
                        yield piece

    def json(self, prompt: Optional[str] = None, schema: Optional[dict] = None, *, messages: Optional[Messages] = None,
             system: Optional[str] = None, max_tokens: int = 1024, temperature: float = 0.0, today=None, **extra) -> Any:
        """Structured output. With a JSON Schema the reply is grammar-constrained, so it always parses
        and has the required keys and types. Without a schema you get any valid JSON value."""
        msgs = self._messages(prompt, messages, system, today)
        body = self._body(msgs, max_tokens, temperature, None, extra)
        if schema is not None:
            body["response_format"] = {"type": "json_schema", "json_schema": {"name": "output", "schema": schema, "strict": True}}
        else:
            body["response_format"] = {"type": "json_object"}
        r = self._request("/v1/chat/completions", body)
        text = r["choices"][0]["message"].get("content") or ""
        try:
            return json.loads(text)
        except ValueError:
            if r["choices"][0].get("finish_reason") == "length":
                raise PIError(f"JSON reply was cut off at max_tokens={max_tokens}; raise max_tokens") from None
            raise PIError(f"model returned invalid JSON: {text[:200]}") from None

    def choose(self, question: str, options: Sequence[str], *, context: Optional[str] = None,
               system: Optional[str] = None) -> Choice:
        """Pick one of up to 26 options in a single forward pass (no text generation) and return a
        probability for every option. Use it for routing, classification and NPC decisions.
        ~20-30 ms on a GPU, ~150 ms on CPU."""
        if not 2 <= len(options) <= 26:
            raise PIError("choose() needs 2 to 26 options")
        opts = "\n".join(f"{LETTERS[i]}) {o}" for i, o in enumerate(options))
        user = (f"{context}\n\n" if context else "") + f"Question: {question}\nOptions:\n{opts}\n\nAnswer with the letter of the best option only."
        msgs = self._messages(user, None, system, None)
        prompt = self._request("/apply-template", {"messages": msgs, "chat_template_kwargs": {"enable_thinking": False}})["prompt"]
        r = self._request("/completion", {"prompt": prompt + "Answer:", "n_predict": 1, "n_probs": 40,
                                          "temperature": 0, "cache_prompt": True})
        cp = r["completion_probabilities"][0]
        top = cp.get("top_logprobs") or cp.get("probs") or []
        probs = [0.0] * len(options)
        for t in top:
            tok = (t.get("token") or t.get("tok_str") or "").strip().strip(")").upper()
            val = math.exp(t["logprob"]) if "logprob" in t else t.get("prob", 0.0)
            if len(tok) == 1 and tok in LETTERS[: len(options)]:
                probs[LETTERS.index(tok)] += val
        mass = sum(probs)
        if mass > 0:
            probs = [p / mass for p in probs]
        best = max(range(len(options)), key=lambda i: probs[i])
        return Choice(best, options[best], probs[best], probs, round(mass, 4))

    def answer(self, question: str, document: str, *, not_found: str = NOT_IN_DOCUMENT, strict: bool = True,
               system: Optional[str] = None, max_tokens: int = 400, detailed: bool = False):
        """Answer only from document. Returns not_found (exactly) when the document has no answer.

        strict=True also returns not_found when the model's quoted evidence is not actually in the
        document, which catches confident answers borrowed from a similar fact."""
        schema = {"type": "object", "properties": {
            "evidence": {"type": "string", "description": "exact sentence copied from the document, or empty"},
            "found": {"type": "boolean"},
            "answer": {"type": "string"}}, "required": ["evidence", "found", "answer"]}
        sys_text = ("Answer the question using only the document. First copy the exact sentence from the document "
                    "that contains the answer into 'evidence'. If the document does not contain the answer, set "
                    "found to false and leave evidence and answer empty.")
        if system:
            sys_text = system + "\n\n" + sys_text
        r = self.json(f"Document:\n\"\"\"\n{document}\n\"\"\"\n\nQuestion: {question}", schema, system=sys_text,
                      max_tokens=max_tokens)
        found = bool(r.get("found")) and bool(str(r.get("answer", "")).strip())
        if found and strict and not _contains(document, r.get("evidence", "")):
            found = False
        text = str(r.get("answer", "")).strip() if found else not_found
        return Answer(text, found, r.get("evidence", ""), r) if detailed else text

    def call_tools(self, prompt: Optional[str] = None, tools: Sequence[dict] = (), *, messages: Optional[Messages] = None,
                   system: Optional[str] = None, max_tokens: int = 512, today=None, required: bool = True, **extra) -> List[ToolCall]:
        """Let the model pick a function and its arguments. tools uses the OpenAI format
        ({"type": "function", "function": {"name", "description", "parameters"}}).
        Relative dates in the user's text are resolved to ISO dates before the model sees them."""
        msgs = self._messages(prompt, messages, system, today)
        body = self._body(msgs, max_tokens, 0.0, None, extra)
        body["tools"] = list(tools)
        body["tool_choice"] = "required" if required else "auto"
        r = self._request("/v1/chat/completions", body)
        out = []
        for c in r["choices"][0]["message"].get("tool_calls") or []:
            args = c["function"].get("arguments") or "{}"
            try:
                args = json.loads(args) if isinstance(args, str) else args
            except ValueError:
                args = {"_raw": args}
            out.append(ToolCall(c["function"]["name"], args, c.get("id")))
        return out

    def complete(self, prompt: str, **params) -> dict:
        """Raw access to llama-server's /completion endpoint (prompt is used as-is, no chat template)."""
        return self._request("/completion", {"prompt": prompt, **params})


def _norm(s):
    return re.sub(r"\W+", " ", s).strip().lower()


def _contains(document, evidence):
    ev = _norm(evidence)
    if len(ev) < 8:
        return False
    doc = _norm(document)
    if ev in doc:
        return True
    words = ev.split()  # tolerate small copying slips: 80% of 6-word windows must appear
    if len(words) < 6:
        return False
    windows = [" ".join(words[i:i + 6]) for i in range(len(words) - 5)]
    return sum(w in doc for w in windows) >= 0.8 * len(windows)
