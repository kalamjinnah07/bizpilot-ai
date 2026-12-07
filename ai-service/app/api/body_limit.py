import json


class RequestBodyTooLarge(Exception):
    pass


class BodySizeLimitMiddleware:
    """Stops reading a POST body for one path once it exceeds ``max_bytes``.

    Starlette spools a whole multipart body to a temp file before a handler runs, so
    a limit inside the handler alone does not bound what the server receives.
    """

    def __init__(self, app, *, path: str, max_bytes: int) -> None:
        self.app = app
        self.path = path
        self.max_bytes = max_bytes

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http" or scope["method"] != "POST" or scope["path"] != self.path:
            await self.app(scope, receive, send)
            return

        for name, value in scope["headers"]:
            if name == b"content-length":
                try:
                    if int(value) > self.max_bytes:
                        await self._reject(send)
                        return
                except ValueError:
                    pass

        total = 0
        exceeded = False

        async def limited_receive():
            nonlocal total, exceeded
            message = await receive()
            if message["type"] == "http.request":
                total += len(message.get("body", b""))
                if total > self.max_bytes:
                    exceeded = True
                    raise RequestBodyTooLarge
            return message

        async def guarded_send(message) -> None:
            if not exceeded:  # frameworks may turn the aborted read into their own error response
                await send(message)

        try:
            await self.app(scope, limited_receive, guarded_send)
        except Exception:
            if not exceeded:
                raise
        if exceeded:
            await self._reject(send)

    @staticmethod
    async def _reject(send) -> None:
        body = json.dumps(
            {"detail": {"code": "too_large", "message": "The uploaded file exceeds the maximum allowed size."}}
        ).encode()
        await send(
            {
                "type": "http.response.start",
                "status": 413,
                "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())],
            }
        )
        await send({"type": "http.response.body", "body": body})
