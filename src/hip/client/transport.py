import types

from ..core.content import Binary, Content
from ..core.headers import Headers
from ..core.request import Method, Request
from ..core.response import Response, StatusCode
from ..core.streams import Stream
from ..core.urls import URL

__all__ = ["SendContext", "Transport"]


class SendContext(tuple[StatusCode, Headers, Stream]):
    def __enter__(self):
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None = None,
        exc_value: BaseException | None = None,
        traceback: types.TracebackType | None = None,
    ) -> None:
        _, _, stream = self
        stream.close()


class Transport:
    def send(self, request: Request) -> SendContext:
        raise NotImplementedError()

    def close(self):
        pass

    def request(
        self,
        method: Method | str,
        url: URL | str,
        headers: Headers | dict[str, str] | None = None,
        content: Content | None = None,
    ) -> Response:
        request = Request(method, url, headers=headers, content=content)
        with self.send(request) as (status, resp_headers, stream):
            body = stream.read()
        return Response(status, headers=resp_headers, content=Binary(body))
