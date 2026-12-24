from types import SimpleNamespace
import json
import unittest
from aiohttp import web, ClientSession
from app.quark302.proxy import gateway

class ProxyBodyTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.http = ClientSession()
        self.addAsyncCleanup(self.http.close)
        async def echo(req):
            data = await req.read()
            return web.json_response({'body':data.decode(), 'content_length':req.content_length,
                                      'transfer_encoding':req.headers.get('Transfer-Encoding'),
                                      'content_type':req.headers.get('Content-Type'),
                                      'auth':req.headers.get('X-Emby-Authorization')})
        async def serve(handler):
            app = web.Application(handler_args={'auto_decompress': False})
            app.router.add_route('*','/{path:.*}',handler)
            runner = web.AppRunner(app); await runner.setup()
            self.addAsyncCleanup(runner.cleanup)
            site = web.TCPSite(runner,'127.0.0.1',0); await site.start()
            return f'http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}'
        upstream = await serve(echo)
        lib = SimpleNamespace(config={'emby':upstream}, http=self.http, clients={})
        async def handle(req): return await gateway(req,lib,'emby')
        self.proxy = await serve(handle)

    async def test_json_auth_has_length(self):
        body = json.dumps({'Username':'fictional','Pw':'test-only'}).encode()
        async with self.http.post(self.proxy+'/emby/Users/AuthenticateByName',data=body,
                                  headers={'Content-Type':'application/json','X-Emby-Authorization':'MediaBrowser Client="test"'}) as r:
            got = await r.json()
        self.assertEqual(got['body'],body.decode())
        self.assertEqual(got['content_length'],len(body))
        self.assertIsNone(got['transfer_encoding'])
        self.assertEqual(got['auth'],'MediaBrowser Client="test"')

    async def test_chunked_json_auth_has_length(self):
        body = b'{"Username":"fictional","Pw":"test-only"}'
        async def chunks():
            yield body[:13]; yield body[13:]
        async with self.http.post(self.proxy+'/Users/AuthenticateByName',data=chunks(),
                                  headers={'Content-Type':'application/json'}) as r:
            got = await r.json()
        self.assertEqual(got['body'],body.decode())
        self.assertEqual(got['content_length'],len(body))
        self.assertIsNone(got['transfer_encoding'])

    async def test_normal_binary_stream(self):
        body=b'unchanged test data'
        async with self.http.post(self.proxy+'/Items/test/Images/Primary',data=body,
                                  headers={'Content-Type':'application/octet-stream'}) as r:
            got = await r.json()
        self.assertEqual(got['body'],body.decode())
        self.assertEqual(got['content_length'],len(body))
        self.assertIsNone(got['transfer_encoding'])
