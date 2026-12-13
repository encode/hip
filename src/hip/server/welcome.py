from importlib.resources import files

from .. import HTML, Request, Response

WELCOME_PAGE = files(__package__).joinpath("welcome.html").read_text(encoding="utf-8")


def welcome_app(request: Request) -> Response:
    if request.url.path != "/":
        return Response(
            404, content=HTML("<html><body><h1>Not Found</h1></body></html>")
        )
    return Response(200, content=HTML(WELCOME_PAGE))
