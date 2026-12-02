import datetime
import io
import logging

from ..backends.sync import NetworkBackend, sleep
from ..core.content import Text
from ..core.headers import Headers
from ..core.request import Request
from ..core.response import Response
from ..core.streams import Stream
from .. import parsers

__all__ = ["Server"]

logger = logging.getLogger("hip.server")

SOCKET_BUFFER_SIZE = 65536


class HTTPConnection:
    def __init__(self, stream, endpoint):
        self._stream = stream
        self._endpoint = endpoint
        self._parser = parsers.HTTPServer()

    # API entry points...
    def handle_requests(self):
        while self._parser.keep_alive():
            # Check for clean keep-alive timeouts and client disconnects.
            try:
                if (eof := self._parser.maybe_read_eof()) is None:
                    data = self._stream.read(SOCKET_BUFFER_SIZE)
                    self._parser.feed(data)
            except TimeoutError:
                break
            if eof is True:
                break

            # Receive the HTTP request.
            while (line := self._parser.recv_request_line()) is None:
                data = self._stream.read(SOCKET_BUFFER_SIZE)
                self._parser.feed(data)
            method, url, _ = line

            while (headers := self._parser.recv_request_headers()) is None:
                data = self._stream.read(SOCKET_BUFFER_SIZE)
                self._parser.feed(data)

            parts = []
            while (part := self._parser.recv_request_body()) != b'':
                if part is None:
                    data = self._stream.read(SOCKET_BUFFER_SIZE)
                    self._parser.feed(data)
                else:
                    parts.append(part)
            body = b''.join(parts)

            request = Request(
                method=method.decode('ascii'),
                url=url.decode('ascii'),
                headers=[(k.decode('ascii'), v.decode('ascii')) for k, v in headers],
                content=body
            )
            try:
                response = self._endpoint(request)
                status_line = f"{request.method} {request.url.target} [{response.status_code}]"
                logger.info(status_line)
            except Exception:
                import traceback
                traceback.print_exc()
                raise
            else:
                now = datetime.datetime.now(datetime.UTC)
                date = now.strftime("%a, %d %b %Y, %H:%M:%S GMT")
                headers = Headers({
                    "Server": "hip/dev",
                    "Connection": "keep-alive",
                    "Date": date
                }).copy_update(response.headers)

                # Send the HTTP response.
                data = self._parser.send_response_line(
                    b'HTTP/1.1',
                    response.status_code.value,
                    response.status_code.reason_phrase.encode('ascii'),
                )
                data += self._parser.send_response_headers(
                    headers.as_byte_pairs()
                )
                self._stream.write(data)
                with response.content.open() as stream:
                    body = stream.read(SOCKET_BUFFER_SIZE)
                    data = self._parser.send_response_body(body)
                    self._stream.write(data)


class Server:
    def __init__(self, app, host="127.0.0.1", port=8080):
        self.app = app
        self.host = host
        self.port = port
        self.backend = NetworkBackend()
        self.url = f"http://{host}:{port}/"

        logging.basicConfig(
            format="%(levelname)s [%(asctime)s] %(name)s - %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
            level=logging.DEBUG,
        )

    def __enter__(self):
        self._tcp_server = self.backend.serve(self.host, self.port, self.handle_stream)
        self._tcp_server.__enter__()
        logger.info(f"Serving on http://{self.host}:{self.port} (Press CTRL+C to quit)")
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self._tcp_server.__exit__(exc_type, exc_val, exc_tb)

    def until_interrupt(self):  # pragma: no cover
        """Keep a context-managed server alive until Ctrl+C is pressed."""
        try:
            while True:
                sleep(1)
        except KeyboardInterrupt:
            pass

    def handle_stream(self, stream):
        connection = HTTPConnection(stream, self.app)
        connection.handle_requests()
