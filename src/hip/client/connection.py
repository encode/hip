import io
import types
import typing
import zlib

from .. import parsers
from ..backends.base import BaseNetworkStream
from ..backends.sync import NetworkBackend
from ..core.content import Binary, Content
from ..core.headers import Headers
from ..core.request import Method, Request
from ..core.response import Response, StatusCode
from ..core.streams import Stream
from ..core.urls import URL
from .transport import SendContext, Transport

__all__ = ["Connection", "GZipStream", "open_connection"]


class Connection(Transport):
    def __init__(self, stream: BaseNetworkStream, origin: URL | str):
        self._stream = stream
        self._origin = URL(origin) if not isinstance(origin, URL) else origin
        # self._request_lock = Lock()
        self._parser = parsers.HTTPClient()

    # API for connection pool management...
    def origin(self) -> URL:
        return self._origin

    def is_idle(self) -> bool:
        return self._parser.is_idle()

    def is_expired(self) -> bool:
        # TODO: RequestStream needs to set expiry on the connection.
        return False

    def is_closed(self) -> bool:
        # TODO: We probably want this on the parser.
        # There are essentioally three pool states... idle, active, closed.
        return self._stream.is_closed()

    def description(self) -> str:
        return "closed" if self.is_closed() else "idle" if self.is_idle() else "active"

    # API entry points...
    def send(self, request: Request) -> SendContext:
        # async with self._request_lock:
        #    try:
        self._send_head(request)
        self._send_body(request)
        code, headers = self._recv_head()
        stream = self._recv_body(headers)
        return SendContext((code, headers, stream))

    def close(self) -> None:
        # with self._request_lock:
        self._stream.close()

    # Top-level API for working directly with a connection.
    def request(
        self,
        method: Method | str,
        url: URL | str,
        headers: Headers | dict[str, str] | None = None,
        content: Content | None = None,
    ) -> Response:
        url = self._origin.join(url)
        request = Request(method, url, headers=headers, content=content)
        with self.send(request) as (status_code, resp_headers, stream):
            body = stream.read()
        return Response(
            status_code, headers=resp_headers, content=Binary(body) if body else None
        )

    # Send the request...
    def _send_head(self, request: Request) -> None:
        method = bytes(request.method)
        target = request.url.target.encode("ascii")
        protocol = b"HTTP/1.1"
        data = self._parser.send_request_line(method, target, protocol)
        headers = request.headers.as_byte_pairs()
        data += self._parser.send_request_headers(headers)
        self._stream.write(data)

    def _send_body(self, request: Request) -> None:
        if request.content is not None:
            with request.content.open() as stream:
                while body := stream.read(64 * 1024):
                    data = self._parser.send_request_body(body)
                    self._stream.write(data)
        data = self._parser.send_request_body(b"")
        self._stream.write(data)

    # Receive the response...
    def _recv_head(self) -> tuple[StatusCode, Headers]:
        while (line := self._parser.recv_response_line()) is None:
            data = self._stream.read(64 * 1024)
            self._parser.feed(data)

        _, code, _ = line

        while (headers := self._parser.recv_response_headers()) is None:
            data = self._stream.read(64 * 1024)
            self._parser.feed(data)

        s = StatusCode(code)
        h = Headers([(k.decode("ascii"), v.decode("ascii")) for k, v in headers])
        return s, h

    def _recv_body(self, headers) -> Stream:
        stream: Stream = ResponseStream(self._stream, self._parser)
        content_encoding = headers.get("Content-Encoding", "")
        if content_encoding.lower() == "gzip":
            stream = GZipStream(stream)
        return stream

    # Request/response cycle complete...
    # def _close(self) -> None:
    #     self._parser.close()

    # Builtins...
    def __repr__(self) -> str:
        return f"<Connection [{self._origin} {self.description()}]>"

    def __enter__(self) -> typing.Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None = None,
        exc_value: BaseException | None = None,
        traceback: types.TracebackType | None = None,
    ):
        self.close()


def open_connection(
    url: URL | str,
    hostname: str = "",
    backend: NetworkBackend | None = None,
) -> Connection:

    if isinstance(url, str):
        url = URL(url)

    if url.scheme not in ("http", "https"):
        raise ValueError("URL scheme must be 'http://' or 'https://'.")
    if backend is None:
        backend = NetworkBackend()

    host = url.host
    port = url.port or {"http": 80, "https": 443}[url.scheme]

    if url.scheme == "https":
        stream = backend.connect_tls(host, port, hostname)
    else:
        stream = backend.connect(host, port)

    return Connection(stream, url)


class GZipStream(Stream):
    def __init__(self, stream: Stream):
        self._stream = stream
        # Adding 16 enables gzip header and trailer handling.
        self._decoder = zlib.decompressobj(wbits=16 + zlib.MAX_WBITS)
        self._finished = False
        self._buffer = bytearray()

    def read(self, size=-1) -> bytes:
        while (size < 0 or len(self._buffer) < size) and not self._finished:
            compressed = self._stream.read(8192)

            try:
                if compressed:
                    decoded = self._decoder.decompress(compressed)
                else:
                    decoded = self._decoder.flush()
            except zlib.error as exc:
                raise ValueError("Invalid gzip response content.") from exc

            if not compressed:
                if not self._decoder.eof:
                    raise ValueError("Invalid gzip response content.")
                self._finished = True

            self._buffer.extend(decoded)
        if size < 0:
            output = bytes(self._buffer)
            self._buffer.clear()
        else:
            output = bytes(self._buffer[:size])
            del self._buffer[:size]

        return output

    def close(self) -> None:
        self._stream.close()


class ResponseStream(Stream):
    def __init__(self, stream: Stream, parser: parsers.HTTPClient):
        self._stream = stream
        self._parser = parser
        self._buffer = io.BytesIO()
        self._finished = False

    def read(self, size=-1) -> bytes:
        if self._finished:
            return b""

        sections = []
        length = 0

        # If we have any data in the buffer read that and clear the buffer.
        buffered = self._buffer.read()
        if buffered:
            sections.append(buffered)
            length += len(buffered)
            self._buffer.seek(0)
            self._buffer.truncate(0)

        # Read each chunk in turn.
        while (size < 0) or (length < size):
            while (section := self._parser.recv_response_body()) is None:
                data = self._stream.read(64 * 1024)
                self._parser.feed(data)

            sections.append(section)
            length += len(section)
            if section == b"":
                self._finished = True
                break

        # If we've more data than requested, then push some back into the buffer.
        output = b"".join(sections)
        if size > -1 and len(output) > size:
            output, remainder = output[:size], output[size:]
            self._buffer.write(remainder)
            self._buffer.seek(0)

        return output

    def close(self) -> None:
        self._buffer.close()
        if not self._parser.keep_alive():
            self._stream.close()
        # self._parser.complete()
