import trio

from hip.server.trio import Server


def test_trio_server_default_welcome_page():
    async def run():
        async with (
            Server(port=0) as server,
            await trio.open_tcp_stream(server.host, server._tcp_server.port) as stream,
        ):
            await stream.send_all(
                b"GET / HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n\r\n"
            )
            response = bytearray()
            while chunk := await stream.receive_some(4096):
                response.extend(chunk)

        assert response.startswith(b"HTTP/1.1 200 OK\r\n")
        assert b"The internet is yours." in response
        assert b"<svg" in response

    trio.run(run)


def test_trio_server_default_welcome_page_not_found():
    async def run():
        async with (
            Server(port=0) as server,
            await trio.open_tcp_stream(server.host, server._tcp_server.port) as stream,
        ):
            await stream.send_all(
                b"GET /missing HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n\r\n"
            )
            response = bytearray()
            while chunk := await stream.receive_some(4096):
                response.extend(chunk)

        assert response.startswith(b"HTTP/1.1 404 Not Found\r\n")

    trio.run(run)
