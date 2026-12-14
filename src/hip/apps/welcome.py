from importlib.resources import files
import pathlib

from ..core import File, Request, Response

HOME = pathlib.Path(__file__).parent.joinpath("welcome.html")
NOT_FOUND = pathlib.Path(__file__).parent.joinpath("404.html")


def app(request: Request) -> Response:
    if request.url.path != "/":
        return Response(404, content=File(NOT_FOUND))
    return Response(200, content=File(HOME))
