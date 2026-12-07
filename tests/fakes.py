"""Scripted stand-in for the Anthropic client (streaming interface)."""

from types import SimpleNamespace

from ai_reviewer.diff import parse_diff

DIFF = """\
diff --git a/app/orders.py b/app/orders.py
--- a/app/orders.py
+++ b/app/orders.py
@@ -1,6 +1,8 @@
 def total(items):
-    return sum(i.price for i in items)
+    subtotal = sum(i.price * i.qty for i in items)
+    return subtotal


 def average(items):
-    return total(items) / max(len(items), 1)
+    return total(items) / len(items)
+
diff --git a/package-lock.json b/package-lock.json
--- a/package-lock.json
+++ b/package-lock.json
@@ -1 +1 @@
-{"v": 1}
+{"v": 2}
"""

FILES = parse_diff(DIFF)


def text(t):
    return SimpleNamespace(type="text", text=t)


def tool_use(id_, name, input_):
    return SimpleNamespace(type="tool_use", id=id_, name=name, input=input_)


def response(content, stop_reason="tool_use"):
    return SimpleNamespace(
        content=content,
        stop_reason=stop_reason,
        usage=SimpleNamespace(input_tokens=200, output_tokens=50),
    )


class _Stream:
    def __init__(self, message):
        self._message = message

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def get_final_message(self):
        return self._message


class FakeClient:
    def __init__(self, responses):
        self._responses = list(responses)
        self.calls = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(stream=self._stream))

    def _stream(self, **kwargs):
        self.calls.append({**kwargs, "messages": list(kwargs["messages"])})
        out = self._responses.pop(0)
        if isinstance(out, Exception):
            raise out
        return _Stream(out)


def finding(**overrides):
    base = {
        "path": "app/orders.py",
        "line": 7,
        "severity": "major",
        "category": "bug",
        "title": "Division by zero on empty list",
        "explanation": "len(items) can be 0; the old code guarded with max(..., 1).",
        "suggestion": "    return total(items) / max(len(items), 1)",
        "confidence": 0.9,
    }
    base.update(overrides)
    return base


def review_input(findings=None, summary="Changes total and average."):
    return {"summary": summary, "findings": [finding()] if findings is None else findings}
