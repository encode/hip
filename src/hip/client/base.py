import types
import typing

from ..core.content import HTML, JSON, Binary, Content, Text, select_media
from ..core.headers import Headers
from ..core.request import Method, Request
from ..core.response import Response
from ..core.urls import URL
from .pool import ConnectionPool
from .transport import Transport

__all__ = ["Client"]


Application = typing.Callable[[Request], Response]


class Client:
    def __init__(
        self,
        url: URL | str | None = None,
        headers: Headers | typing.Mapping[str, str] | None = None,
    ):
        if url is None:
            url = ""
        if headers is None:
            headers = {
                "User-Agent": "hip/dev",
                "Accept-Encoding": "gzip",
            }
        self.headers = Headers(headers)
        self.transport = ConnectionPool()
        self.url = URL(url)
        self.app = RedirectMiddleware(Parser(self.transport))

    def request(
        self,
        method: Method | str,
        url: URL | str,
        headers: Headers | dict[str, str] | None = None,
        content: Content | None = None,
    ) -> Response:
        request = Request(
            method=method,
            url=self.url.join(url),
            headers=self.headers.copy_update(headers),
            content=content,
        )
        return self.app(request)

    def get(
        self,
        url: URL | str,
        headers: Headers | dict[str, str] | None = None,
    ):
        return self.request("GET", url, headers=headers)

    def post(
        self,
        url: URL | str,
        headers: Headers | dict[str, str] | None = None,
        content: Content | None = None,
    ):
        return self.request("POST", url, headers=headers, content=content)

    def put(
        self,
        url: URL | str,
        headers: Headers | dict[str, str] | None = None,
        content: Content | None = None,
    ):
        return self.request("PUT", url, headers=headers, content=content)

    def patch(
        self,
        url: URL | str,
        headers: Headers | dict[str, str] | None = None,
        content: Content | None = None,
    ):
        return self.request("PATCH", url, headers=headers, content=content)

    def delete(
        self,
        url: URL | str,
        headers: Headers | dict[str, str] | None = None,
    ):
        return self.request("DELETE", url, headers=headers)

    def close(self):
        self.transport.close()

    def __enter__(self):
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None = None,
        exc_value: BaseException | None = None,
        traceback: types.TracebackType | None = None,
    ):
        self.close()

    def __repr__(self):
        return f"<Client [{self.transport.description()}]>"


class RedirectMiddleware:
    def __init__(self, app: Application) -> None:
        self._app = app

    def maybe_redirect(self, request: Request, response: Response) -> Request | None:
        # Not a redirect unless the response has a redirect status codes...
        if response.status_code not in (301, 302, 303, 307, 308):
            return None

        # Not a redirect unless the response has a valid location header...
        try:
            location = URL(response.headers["Location"])
        except (KeyError, ValueError):
            return None

        # Instantiate a redirect request...
        method = request.method
        url = request.url.join(location)
        headers = request.headers
        content = request.content

        return Request(method, url, headers, content)

    def __call__(self, request: Request) -> Response:
        response = self._app(request)

        while (redirect := self.maybe_redirect(request, response)) is not None:
            response = self._app(redirect)

        return response


class Parser:
    def __init__(self, transport: Transport) -> None:
        self._transport = transport
        self._media = {
            "application/json": JSON,
            "text/html": HTML,
            "text/*": Text,
            "*/*": Binary,
        }

    def __call__(self, request: Request) -> Response:
        with self._transport.send(request) as (status, headers, stream):
            ct = headers.get("Content-Type", "application/octet-stream")
            cls = select_media(self._media, ct)
            content = cls.parse(stream)
        return Response(status, headers=headers, content=content)
