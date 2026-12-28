import pytest

import hip


def test_response():
    r = hip.Response(200)

    assert repr(r) == "<Response [200 OK]>"
    assert r.status_code == 200
    assert repr(r.status_code) == "<StatusCode [200 OK]>"
    assert r.status_code.is_2xx_success()
    assert r.headers == {}
    assert r.content is None


def test_response_204():
    r = hip.Response(204)

    assert repr(r) == "<Response [204 No Content]>"
    assert r.status_code == 204
    assert r.headers == {}
    assert r.content is None


def test_response_continue():
    r = hip.Response(100)

    assert r.status_code.is_1xx_informational()


def test_response_redirect():
    r = hip.Response(302)

    assert r.status_code.is_3xx_redirect()


def test_response_client_error():
    r = hip.Response(404)

    assert r.status_code.is_4xx_client_error()


def test_response_server_error():
    r = hip.Response(500)

    assert r.status_code.is_5xx_server_error()


def test_response_bytes():
    content = hip.Binary(b"Hello, world")
    r = hip.Response(200, content=content)

    assert repr(r) == "<Response [200 OK]>"
    assert repr(r.content) == "<Binary b'Hello, world'>"
    assert r.headers == {
        "Content-Length": "12",
    }
    assert r.content == hip.Binary(b"Hello, world")


def test_response_json():
    data = hip.JSON({"msg": "Hello, world"})
    r = hip.Response(200, content=data)

    assert repr(r) == "<Response [200 OK]>"
    assert r.headers == {
        "Content-Length": "22",
        "Content-Type": "application/json",
    }
    assert r.content == hip.JSON({"msg": "Hello, world"})


def test_response_with_invalid_code():
    with pytest.raises(ValueError, match="Invalid status code 80"):
        hip.Response(80)
