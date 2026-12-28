import copy
import json
import typing

from .headers import Headers
from .streams import ByteStream, Stream

__all__ = [
    "HTML",
    "JSON",
    "Binary",
    "Content",
    "Text",
]


class Content:
    def open(self) -> Stream:
        raise NotImplementedError()

    def headers(self) -> Headers:
        raise NotImplementedError()

    @classmethod
    def can_handle(self, content_type: str) -> bool:
        raise NotImplementedError()

    @classmethod
    def parse(self, stream: Stream) -> "Content":
        raise NotImplementedError()


class JSON(Content):
    def __init__(self, data: typing.Any, source: bytes | None = None) -> None:
        self._data = data
        self._content = (
            json.dumps(
                self._data, ensure_ascii=False, separators=(",", ":"), allow_nan=False
            ).encode("utf-8")
            if source is None
            else source
        )

    def open(self) -> Stream:
        return ByteStream(self._content)

    def headers(self) -> Headers:
        content_type = "application/json"
        content_length = len(self._content)
        return Headers(
            {
                "Content-Type": f"{content_type}",
                "Content-Length": f"{content_length}",
            }
        )

    @classmethod
    def can_handle(self, content_type: str) -> bool:
        media = content_type.split(";")[0]
        return media == "application/json" or (
            media.startswith("application/") and media.endswith("+json")
        )

    @classmethod
    def parse(self, stream: Stream) -> "Content":
        source = stream.read()
        data = json.loads(source)
        return JSON(data, source)

    # Return the underlying data. Copied to ensure immutability.
    @property
    def value(self) -> typing.Any:
        return copy.deepcopy(self._data)

    # dict and list style accessors, eg. for casting.
    def keys(self) -> typing.KeysView[str]:
        return typing.cast(typing.KeysView[str], self._data.keys())

    def __len__(self) -> int:
        return len(self._data)

    def __getitem__(self, key: typing.Any) -> typing.Any:
        return copy.deepcopy(self._data[key])

    # Built-ins.
    def __eq__(self, other: object) -> bool:
        return isinstance(other, JSON) and self._data == other._data

    def __str__(self) -> str:
        return self._content.decode("utf-8")

    def __bytes__(self) -> bytes:
        return self._content

    def __repr__(self) -> str:
        return f"<JSON {self._data!r}>"


class Text(Content):
    def __init__(self, text: str, source: bytes | None = None) -> None:
        self._text = text
        self._content = self._text.encode("utf-8") if source is None else source

    def open(self) -> Stream:
        return ByteStream(self._content)

    def headers(self) -> Headers:
        content_type = "text/plain; charset='utf-8'"
        content_length = len(self._content)
        return Headers(
            {
                "Content-Type": f"{content_type}",
                "Content-Length": f"{content_length}",
            }
        )

    @classmethod
    def can_handle(self, content_type: str) -> bool:
        media = content_type.split(";")[0]
        return media.startswith("text/")

    @classmethod
    def parse(self, stream: Stream) -> Content:
        source = stream.read()
        text = source.decode("utf-8")
        return Text(text, source)

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Text) and self._text == other._text

    def __str__(self) -> str:
        return self._text

    def __bytes__(self) -> bytes:
        return self._content

    def __repr__(self) -> str:
        return f"<Text {self._text!r}>"


class HTML(Content):
    def __init__(self, text: str, source: bytes | None = None) -> None:
        self._text = text
        self._content = self._text.encode("utf-8") if source is None else source

    def open(self) -> Stream:
        return ByteStream(self._content)

    def headers(self) -> Headers:
        content_type = "text/html; charset='utf-8'"
        content_length = len(self._content)
        return Headers(
            {
                "Content-Type": f"{content_type}",
                "Content-Length": f"{content_length}",
            }
        )

    @classmethod
    def can_handle(self, content_type: str) -> bool:
        media = content_type.split(";")[0]
        return media == "text/html"

    @classmethod
    def parse(self, stream: Stream) -> Content:
        source = stream.read()
        text = source.decode("utf-8")
        return HTML(text, source)

    def __str__(self) -> str:
        return self._text

    def __bytes__(self) -> bytes:
        return self._content

    def __repr__(self) -> str:
        return f"<HTML {self._text!r}>"


class Binary(Content):
    def __init__(self, content: bytes | None) -> None:
        self._content = b"" if (content is None) else content

    def open(self) -> Stream:
        return ByteStream(self._content)

    def headers(self) -> Headers:
        content_length = len(self._content)
        return Headers({"Content-Length": f"{content_length}"})

    @classmethod
    def can_handle(self, content_type: str) -> bool:
        return True

    @classmethod
    def parse(self, stream: Stream) -> Content:
        source = stream.read()
        return Binary(source)

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Binary) and self._content == other._content

    def __bytes__(self) -> bytes:
        return self._content

    def __repr__(self) -> str:
        return f"<Binary {self._content!r}>"


def parse(
    headers: Headers, stream: Stream, media: list[type[Content]]
) -> Content | None:
    """
    Parse request or response data into a content type.

    * If the request or response does not include content return None.
    * If no media type can handle the content, return None.
    """
    cl = headers.get("Content-Length")
    te = headers.get("Transfer-Encoding")

    if (cl is None) and (te is None):
        return None

    ct = headers.get("Content-Type")

    for cls in media:
        if cls.can_handle(ct):
            return cls.parse(stream)

    return None
