"""Stops a request body over the limit even when it is sent in chunks, with no Content-Length."""
from starlette.responses import JSONResponse


class _TooLarge(Exception):
    pass


class BodyLimitMiddleware:
    def __init__(self, app, limit):
        self.app, self.limit = app, limit          # limit: callable, so settings are read per request

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        seen, over, started = 0, False, False

        async def counted():
            nonlocal seen, over
            message = await receive()
            if message["type"] == "http.request":
                seen += len(message.get("body", b""))
                if seen > self.limit():
                    over = True
                    raise _TooLarge()
            return message

        async def guarded(message):
            nonlocal started
            if over:
                return                              # whatever the app made of the cut body is replaced by the 413
            started = True
            await send(message)

        try:
            await self.app(scope, counted, guarded)
        except Exception:
            if not over:
                raise
        if over and not started:
            await JSONResponse({"detail": "Request body too large."}, status_code=413)(scope, receive, send)
