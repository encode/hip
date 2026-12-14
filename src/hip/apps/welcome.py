from importlib.resources import files

from ..core import File, Request, Response

HOME = files(__package__).joinpath("welcome.html")
NOT_FOUND = files(__package__).joinpath("404.html")


def app(request: Request) -> Response:
    if request.url.path != "/":
        return Response(404, content=File(NOT_FOUND))
    return Response(200, content=File(HOME))
