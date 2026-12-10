import asyncio

import pytest

from hip.backends.asyncio import AsyncIOBackend, AsyncIOStream


def test_connect_serve_context_managers():
    async def send_hello(stream: AsyncIOStream) -> None:
        await stream.write(b"hello")

    async def run() -> None:
        backend = AsyncIOBackend()
        assert repr(backend) == "<AsyncIOBackend>"

        async with backend.serve(send_hello) as server:
            stream: AsyncIOStream = await backend.connect(server.host, server.port)

            async with stream:
                await stream.write(b"")

                with pytest.raises(ValueError, match="Size must be greater than zero"):
                    await stream.read(0)

                received = b""
                while chunk := await stream.read():
                    received += chunk
                assert received == b"hello"

            assert "CLOSED" in repr(stream)

    asyncio.run(run())
