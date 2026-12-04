from __future__ import annotations

import types
import typing


class AsyncNetworkStream:
    async def read(self, size: int = -1) -> bytes:
        raise NotImplementedError()  # pragma: nocover

    async def write(self, data: bytes) -> None:
        raise NotImplementedError()  # pragma: nocover

    async def aclose(self) -> None:
        raise NotImplementedError()  # pragma: nocover

    async def __aenter__(self) -> typing.Self:
        raise NotImplementedError()  # pragma: nocover

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None = None,
        exc_value: BaseException | None = None,
        traceback: types.TracebackType | None = None,
    ) -> None:
        raise NotImplementedError()  # pragma: nocover


AsyncStreamT = typing.TypeVar("AsyncStreamT", bound=AsyncNetworkStream)


class AsyncServer:
    host: str
    port: int

    async def __aenter__(self) -> typing.Self:
        raise NotImplementedError  # pragma: nocover

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None = None,
        exc_value: BaseException | None = None,
        traceback: types.TracebackType | None = None,
    ) -> bool | None:
        raise NotImplementedError  # pragma: nocover


class AsyncNetworkBackend(typing.Generic[AsyncStreamT]):
    async def connect(
        self,
        host: str,
        port: int,
    ) -> AsyncStreamT:
        raise NotImplementedError()  # pragma: nocover

    async def connect_tls(
        self, host: str, port: int, hostname: str = ""
    ) -> AsyncStreamT:
        raise NotImplementedError()  # pragma: nocover

    def serve(
        self,
        handler: typing.Callable[[AsyncStreamT], typing.Awaitable[None]],
        host: str = "127.0.0.1",
        port: int = 0,
    ) -> AsyncServer:
        raise NotImplementedError()  # pragma: nocover


class BaseNetworkStream:
    def read(self, size: int = -1) -> bytes:
        raise NotImplementedError()  # pragma: nocover

    def write(self, data: bytes) -> None:
        raise NotImplementedError()  # pragma: nocover

    def close(self) -> None:
        raise NotImplementedError()  # pragma: nocover

    def __enter__(self) -> typing.Self:
        raise NotImplementedError()  # pragma: nocover

    def __exit__(
        self,
        exc_type: type[BaseException] | None = None,
        exc_value: BaseException | None = None,
        traceback: types.TracebackType | None = None,
    ) -> None:
        raise NotImplementedError()  # pragma: nocover


class BaseNetworkBackend:
    def connect(self, host: str, port: int) -> BaseNetworkStream:
        raise NotImplementedError()  # pragma: nocover

    def connect_tls(
        self, host: str, port: int, hostname: str = ""
    ) -> BaseNetworkStream:
        raise NotImplementedError()  # pragma: nocover

    def serve(
        self,
        handler: typing.Callable[[BaseNetworkStream], None],
        host: str = "127.0.0.1",
        port: int = 0,
    ) -> BaseNetworkServer:
        raise NotImplementedError()  # pragma: nocover


class BaseNetworkServer:
    @property
    def host(self) -> str:
        raise NotImplementedError()  # pragma: nocover

    @property
    def port(self) -> int:
        raise NotImplementedError()  # pragma: nocover

    def __enter__(self) -> typing.Self:
        raise NotImplementedError()  # pragma: nocover

    def __exit__(
        self,
        exc_type: type[BaseException] | None = None,
        exc_value: BaseException | None = None,
        traceback: types.TracebackType | None = None,
    ) -> None:
        raise NotImplementedError()  # pragma: nocover
