"""Bounded per-process budgets. At multiple replicas use an upstream shared limiter."""

from collections import OrderedDict
from time import monotonic
from starlette.responses import JSONResponse


class RequestLimits:
    def __init__(self, app):
        self.app = app
        self.windows = OrderedDict()

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        limit = 5 * 1024 * 1024 if scope["path"].endswith("/media") else 32768
        source = (scope.get("client") or ("local",))[0]
        read = scope["method"] in ("GET", "OPTIONS", "HEAD")
        key = (source, read)
        now = monotonic()
        start, count = self.windows.pop(key, (now, 0))
        if now - start >= 60:
            start, count = now, 0
        self.windows[key] = (start, count + 1)
        if len(self.windows) > 10000:
            self.windows.popitem(last=False)

        def reject(status, code, msg):
            return JSONResponse(
                {
                    "error": {
                        "request_id": scope.get("state", {}).get("request_id"),
                        "code": code,
                        "message": msg,
                    }
                },
                status_code=status,
            )

        if count >= (240 if read else 90):
            response = reject(429, "RATE_LIMITED", "Please retry in one minute")
            response.headers["Retry-After"] = "60"
            return await response(scope, receive, send)
        if read:
            return await self.app(scope, receive, send)
        chunks = []
        size = 0
        while True:
            frame = await receive()
            if frame["type"] != "http.request":
                return
            size += len(frame.get("body", b""))
            if size > limit:
                return await reject(
                    413, "REQUEST_TOO_LARGE", "Request exceeds size limit"
                )(scope, receive, send)
            chunks.append(frame.get("body", b""))
            if not frame.get("more_body"):
                break
        payload = b"".join(chunks)
        delivered = False

        async def replay():
            nonlocal delivered
            if delivered:
                return await receive()
            delivered = True
            return {"type": "http.request", "body": payload, "more_body": False}

        await self.app(scope, replay, send)
