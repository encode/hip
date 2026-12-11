import datetime
import logging
import traceback

from .. import Headers, Request, Response, Text, parsers
from ..backends.trio import TrioBackend
from .base import Application
from .welcome import welcome_app

__all__ = ["Server"]

logger = logging.getLogger("hip.server")

BUFFER_SIZE = 64 * 1024


class HTTPConnection:
    def __init__(self, stream, endpoint):
        self._stream = stream
        self._endpoint = endpoint
        self._parser = parsers.HTTPServer()

    # API entry points...
    async def handle_requests(self):
        while self._parser.keep_alive():
            # Check for clean keep-alive timeouts and client disconnects.
            try:
                if (eof := self._parser.maybe_read_eof()) is None:
                    data = await self._stream.read(BUFFER_SIZE)
                    self._parser.feed(data)
            except TimeoutError:
                break
            if eof is True:
                break

            # Receive the HTTP request.
            while (line := self._parser.recv_request_line()) is None:
                data = await self._stream.read(BUFFER_SIZE)
                self._parser.feed(data)
            method, url, _ = line

            while (headers := self._parser.recv_request_headers()) is None:
                data = await self._stream.read(BUFFER_SIZE)
                self._parser.feed(data)

            parts = []
            while (part := self._parser.recv_request_body()) != b"":
                if part is None:
                    data = await self._stream.read(BUFFER_SIZE)
                    self._parser.feed(data)
                else:
                    parts.append(part)
            body = b"".join(parts)

            request = Request(
                method=method.decode("ascii"),
                url=url.decode("ascii"),
                headers=[(k.decode("ascii"), v.decode("ascii")) for k, v in headers],
                content=body,
            )
            try:
                response = self._endpoint(request)
            except Exception:  # noqa
                traceback.print_exc()
                content = Text("Internal Server Error")
                response = Response(500, content=content)

            status_line = (
                f"{request.method} {request.url.target} [{response.status_code}]"
            )
            logger.info(status_line)

            now = datetime.datetime.now(datetime.UTC)
            date = now.strftime("%a, %d %b %Y, %H:%M:%S GMT")
            headers = Headers(
                {"Server": "hip/dev", "Connection": "keep-alive", "Date": date}
            ).copy_update(response.headers)

            # Send the HTTP response.
            data = self._parser.send_response_line(
                b"HTTP/1.1",
                response.status_code.value,
                response.status_code.reason_phrase.encode("ascii"),
            )
            data += self._parser.send_response_headers(headers.as_byte_pairs())
            await self._stream.write(data)
            with response.content.open() as stream:
                while body := stream.read(BUFFER_SIZE):
                    data = self._parser.send_response_body(body)
                    await self._stream.write(data)
                data = self._parser.send_response_body(b"")
                await self._stream.write(data)

        await self._stream.aclose()


class Server:
    def __init__(
        self,
        app: Application | None = None,
        host: str = "127.0.0.1",
        port: int = 8080,
    ) -> None:
        self.app = welcome_app if app is None else app
        self.host = host
        self.port = port
        self.backend = TrioBackend()
        self.url = f"http://{host}:{port}/"

        logging.basicConfig(
            format="%(levelname)s [%(asctime)s] %(name)s - %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
            level=logging.DEBUG,
        )

    async def __aenter__(self):
        self._tcp_server = self.backend.serve(
            self.handle_stream, host=self.host, port=self.port
        )
        await self._tcp_server.__aenter__()
        logger.info(f"Serving on http://{self.host}:{self.port} (Press CTRL+C to quit)")
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self._tcp_server.__aexit__(exc_type, exc_val, exc_tb)

    async def until_interrupt(self):  # pragma: no cover
        """Keep a context-managed server alive until Ctrl+C is pressed."""
        import trio

        try:
            while True:
                await trio.sleep(1)
        except KeyboardInterrupt:
            pass

    async def handle_stream(self, stream):
        connection = HTTPConnection(stream, self.app)
        await connection.handle_requests()
