"""Reject DNS rebinding and browser writes from pages outside this local app."""
from urllib.parse import urlsplit

from starlette.responses import JSONResponse


class LocalOnlyMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http':
            return await self.app(scope, receive, send)
        headers = dict(scope.get('headers', []))
        host = headers.get(b'host', b'').decode('latin1')
        try:
            hostname = urlsplit('//'+host).hostname
        except ValueError:
            hostname = None
        if hostname not in ('127.0.0.1', 'localhost', '::1'):
            return await JSONResponse({'detail': 'This app accepts localhost requests only.'}, 400)(scope, receive, send)
        origin = headers.get(b'origin')
        if scope['method'] not in ('GET', 'HEAD', 'OPTIONS'):
            if headers.get(b'sec-fetch-site') == b'cross-site' or (origin and origin.decode('latin1') != 'http://'+host):
                return await JSONResponse({'detail': 'Requests must come from this local app window.'}, 403)(scope, receive, send)
        await self.app(scope, receive, send)
