import concurrent.futures
import contextlib
import contextvars
import select
import socket
import ssl
import threading
import time
import types
import typing

import truststore

from ..core.streams import Stream
from .base import BaseNetworkBackend, BaseNetworkServer, BaseNetworkStream

__all__ = ["NetworkBackend", "NetworkStream", "sleep", "timeout"]


class NetworkStream(BaseNetworkStream, Stream):
    def __init__(self, sock: socket.socket, address: tuple[str, int]) -> None:
        self._socket = sock
        self._address = address
        self._is_tls = False
        self._is_closed = False

    @property
    def host(self) -> str:
        return self._address[0]

    @property
    def port(self) -> int:
        return self._address[1]

    def read(self, size: int = -1) -> bytes:
        if size < 0:
            size = 64 * 1024
        timeout = get_current_timeout()
        self._socket.settimeout(timeout)
        content = self._socket.recv(size)
        return content

    def write(self, buffer: bytes) -> None:
        while buffer:
            timeout = get_current_timeout()
            self._socket.settimeout(timeout)
            n = self._socket.send(buffer)
            buffer = buffer[n:]

    def close(self) -> None:
        if not self._is_closed:
            self._is_closed = True
            try:
                self._socket.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            self._socket.close()

    def is_closed(self) -> bool:
        return self._is_closed

    def __repr__(self) -> str:
        description = ""
        description += " TLS" if self._is_tls else ""
        description += " CLOSED" if self._is_closed else ""
        return f"<NetworkStream [{self.host}:{self.port}{description}]>"

    def __enter__(self) -> typing.Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None = None,
        exc_value: BaseException | None = None,
        traceback: types.TracebackType | None = None,
    ) -> None:
        self.close()


class NetworkListener:
    def __init__(self, sock: socket.socket, address: tuple[str, int]) -> None:
        self._server_socket = sock
        self._address = address
        self._is_closed = False

    @property
    def host(self) -> str:
        return self._address[0]

    @property
    def port(self) -> int:
        return self._address[1]

    def accept(self) -> NetworkStream | None:
        """
        Blocks until an incoming connection is accepted, and returns the NetworkStream.
        Stops blocking and returns `None` once the listener is closed.
        """
        while not self._is_closed:
            r, _, _ = select.select([self._server_socket], [], [], 3)
            if r:
                sock, address = self._server_socket.accept()
                return NetworkStream(sock, address)
        return None

    def close(self) -> None:
        self._is_closed = True
        self._server_socket.close()

    def __enter__(self) -> typing.Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None = None,
        exc_value: BaseException | None = None,
        traceback: types.TracebackType | None = None,
    ) -> None:
        self.close()


class NetworkServer(BaseNetworkServer):
    def __init__(
        self, listener: NetworkListener, handler: typing.Callable[[NetworkStream], None]
    ) -> None:
        self.listener = listener
        self.handler = handler
        self._max_workers = 10
        self._executor: concurrent.futures.ThreadPoolExecutor | None = None
        self._streams: list[NetworkStream] = []

    @property
    def host(self) -> str:
        return self.listener.host

    @property
    def port(self) -> int:
        return self.listener.port

    def __enter__(self) -> typing.Self:
        self._executor = concurrent.futures.ThreadPoolExecutor(
            max_workers=self._max_workers
        )
        self._executor.submit(self._serve)
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None = None,
        exc_value: BaseException | None = None,
        traceback: types.TracebackType | None = None,
    ) -> None:
        executor = self._executor
        assert executor is not None

        self.listener.close()
        for stream in list(self._streams):
            stream.close()
        executor.shutdown(wait=True)

    def _serve(self) -> None:
        executor = self._executor
        assert executor is not None

        while stream := self.listener.accept():
            executor.submit(self._handler, stream)

    def _handler(self, stream: NetworkStream) -> None:
        try:
            self._streams.append(stream)
            self.handler(stream)
        finally:
            stream.close()
            self._streams.remove(stream)


class NetworkBackend(BaseNetworkBackend):
    def __init__(self, ssl_ctx: ssl.SSLContext | None = None) -> None:
        self._ssl_ctx = self.create_default_context() if ssl_ctx is None else ssl_ctx

    def create_default_context(self) -> ssl.SSLContext:
        return truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)

    def connect(self, host: str, port: int) -> BaseNetworkStream:
        """
        Connect to the given address, returning a NetworkStream instance.
        """
        address = (host, port)
        timeout = get_current_timeout()
        sock = socket.create_connection(address, timeout=timeout)
        return NetworkStream(sock, address)

    def connect_tls(
        self, host: str, port: int, hostname: str = ""
    ) -> BaseNetworkStream:
        """
        Connect to the given address, returning a NetworkStream instance.
        """
        address = (host, port)
        hostname = hostname or host
        timeout = get_current_timeout()
        sock = socket.create_connection(address, timeout=timeout)
        sock = self._ssl_ctx.wrap_socket(sock, server_hostname=hostname)
        return NetworkStream(sock, address)

    def listen(self, host: str, port: int) -> NetworkListener:
        """
        List on the given address, returning a NetworkListener instance.
        """
        address = (host, port)
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(address)
        address = sock.getsockname()
        sock.listen(5)
        sock.setblocking(False)
        return NetworkListener(sock, address)

    def serve(
        self,
        handler: typing.Callable[[BaseNetworkStream], None],
        host: str = "127.0.0.1",
        port: int = 0,
    ) -> BaseNetworkServer:
        listener = self.listen(host, port)
        return NetworkServer(listener, handler)

    def __repr__(self) -> str:
        return "<NetworkBackend [threaded]>"


Semaphore = threading.Semaphore
Lock = threading.Lock


# sleep / timeout

_timeout_stack: contextvars.ContextVar[tuple[float, ...]] = contextvars.ContextVar(
    "timeout_context", default=()
)


@contextlib.contextmanager
def timeout(duration: float) -> typing.Iterator[None]:
    """
    A context managed timeout API.

    with timeout(1.0):
        ...
    """
    now = time.monotonic()
    until = now + duration
    stack = (until, *_timeout_stack.get())
    token = _timeout_stack.set(stack)
    try:
        yield
    finally:
        _timeout_stack.reset(token)


def get_current_timeout() -> float | None:
    stack = _timeout_stack.get()
    if not stack:
        return None
    soonest = min(stack)
    now = time.monotonic()
    remaining = soonest - now
    if remaining <= 0.0:
        raise TimeoutError()
    return remaining


def sleep(dur: float) -> None:
    """
    A `sleep()` implementation that is aware of the current timeout context.
    """
    remaining = get_current_timeout()
    if remaining is not None and remaining <= dur:  # pragma: nocover
        time.sleep(remaining)
        raise TimeoutError()
    time.sleep(dur)
