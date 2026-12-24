import asyncio
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from aiohttp import web, ClientSession, DummyCookieJar
from app.quark302.library import Library, ACCOUNT
from app.quark302.tv import TVBridge, TVDrive, TV_ACCOUNT, MOUNT, MARKER
from app.quark302.proxy import gateway

class TVIntegration(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.row=None; self.extra={}; self.calls=[]; self.emby_paths=['/strm']; self.refreshes=0; self.scan_confirmed=False
        self.http=ClientSession(cookie_jar=DummyCookieJar(), trust_env=False)
        self.addAsyncCleanup(self.http.close)
        async def serve(handler):
            app=web.Application(); app.router.add_route('*','/{tail:.*}',handler)
            runner=web.AppRunner(app); await runner.setup(); self.addAsyncCleanup(runner.cleanup)
            site=web.TCPSite(runner,'127.0.0.1',0); await site.start()
            return f'http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}'
        async def upstream(req):
            self.calls.append(req.path)
            def ok(data=None): return web.json_response({'code':200,'data':data})
            if req.path=='/api/auth/login':
                assert (await req.json())=={'username':'admin','password':'test-only'}
                return ok({'token':'private-test-token'})
            if req.path=='/Library/PhysicalPaths':
                assert req.headers.get('X-Emby-Token')=='mock-key'
                return web.json_response(self.emby_paths)
            if req.path=='/Library/Refresh':
                assert req.method=='POST' and req.headers.get('X-Emby-Token')=='mock-key'
                self.refreshes+=1;return web.Response(status=204)
            assert req.headers.get('Authorization')=='private-test-token'
            if req.path=='/api/admin/storage/list': return ok({'content':([self.row] if self.row else [])+list(self.extra.values())})
            if req.path=='/api/admin/storage/create':
                data=await req.json(); assert data['driver']=='QuarkTV' and not data['web_proxy']
                row={'id':7 if data['mount_path']==MOUNT else 8+len(self.extra),'mount_path':data['mount_path'],'driver':'QuarkTV','remark':data['remark'],'status':'scan data:image/png;base64,'+'a'*40,'disabled':False,'addition':'{"query_token":"PRIVATE"}'}
                if data['mount_path']==MOUNT: self.row=row
                else: self.extra[row['id']]=row
                return web.json_response({'code':500,'message':'qr pending','data':{'id':row['id']}})
            if req.path=='/api/admin/storage/update':
                import json
                data=await req.json(); assert json.loads(data['addition'])['query_token']==''
                self.row.update(data); self.row['status']='scan data:image/png;base64,'+'b'*40
                return web.json_response({'code':500,'message':'qr pending'})
            if req.path=='/api/admin/storage/disable':
                sid=int(req.query['id']); row=self.row if sid==7 else self.extra[sid];row['disabled']=True; return ok()
            if req.path=='/api/admin/storage/enable':
                sid=int(req.query['id']); row=self.row if sid==7 else self.extra[sid];row['disabled']=False
                if self.scan_confirmed: row['status']='work'
                return ok()
            if req.path=='/api/fs/list':
                data=await req.json()
                mounts=[MOUNT]+[r['mount_path'] for r in self.extra.values()]
                if data['path'] in mounts: return ok({'content':[{'name':'movie','is_dir':True}],'total':1})
                if data['path'] not in [m+'/movie' for m in mounts]: return web.json_response({'code':500,'message':'failed get dir: object not found'})
                return ok({'content':[{'name':'Test.mp4','is_dir':False}],'total':1})
            if req.path=='/api/fs/get':
                path=(await req.json())['path'];assert path in [MOUNT+'/movie/Test.mp4']+[r['mount_path']+'/movie/Test.mp4' for r in self.extra.values()]
                return ok({'raw_url':'https://video-play-p-zb.drive.quark.cn/'+('signed-test' if path.startswith(MOUNT+'/') else 'signed-other')})
            raise web.HTTPNotFound()
        addr=await serve(upstream);self.emby_addr=addr
        with patch.dict('os.environ',Q302_TV_URL=addr,Q302_TV_PASSWORD='test-only'):
            path=Path(self.temp.name); self.lib=Library(path/'db',path/'strm',self.http,'')
        self.addCleanup(self.lib.db.close)
        self.lib.config=self.lib.validate({'enabled':True,'tv_enabled':True,'mode':'direct','base':'http://127.0.0.1:8099','mount':'/strm'},'')
        self.lib.refresh('')
        self.proxy=await serve(lambda req:gateway(req,self.lib,'emby'))

    async def test_scan_and_redirect_without_mobile_or_cookie(self):
        self.assertNotIn(ACCOUNT,self.lib.clients)
        self.assertIn(TV_ACCOUNT,self.lib.clients)
        self.assertEqual((await self.lib.tv.status())['state'],'unbound')
        state=await self.lib.tv.start()
        self.assertEqual(state['state'],'scan')
        self.assertTrue(state['qr'].startswith('data:image/png;'))
        self.assertNotIn('PRIVATE',str(state))
        self.scan_confirmed=True
        self.assertEqual((await self.lib.tv.confirm())['state'],'ready')
        self.lib.enqueue('/movie',aid=TV_ACCOUNT)
        await self.lib.run_next()
        row=self.lib.db.execute('SELECT aid,fid,path FROM files').fetchone()
        self.assertEqual(row[0],TV_ACCOUNT)
        self.assertEqual(row[2],'QuarkTV/movie/Test.mp4.strm')
        uri=self.lib.output.joinpath(row[2]).read_text().strip()
        self.assertTrue(uri.startswith('http://127.0.0.1:8099/q302/play/quarktv/'))
        url=self.proxy+uri.split(':8099',1)[1]
        async with self.http.get(url,allow_redirects=False) as r:
            self.assertEqual(r.status,302)
            self.assertEqual(r.headers['Location'],'https://video-play-p-zb.drive.quark.cn/signed-test')
        self.assertEqual(self.lib.stats['bytes'],0)
        async with self.http.get(url.replace(row[1],'invalid'),allow_redirects=False) as r:
            self.assertEqual(r.status,404)
        self.lib.config['rules']={'Chrome':'proxy'}
        async with self.http.get(url,headers={'User-Agent':'Chrome'},allow_redirects=False) as r:
            self.assertEqual(r.status,302)
        self.assertEqual(self.lib.stats['proxy'],0)

    async def test_expired_qr_can_be_regenerated(self):
        await self.lib.tv.start()
        self.row['status']='expired'
        self.assertEqual((await self.lib.tv.status())['state'],'expired')
        state=await self.lib.tv.start()
        self.assertEqual(state['state'],'scan')
        self.assertTrue(state['qr'].endswith('b'*40))
        self.row['status']='expired'
        self.assertEqual((await self.lib.tv.confirm())['state'],'scan')
        self.row['addition']='{"refresh_token":"PRIVATE"}'
        self.row['status']='expired'
        with self.assertRaises(Exception):
            await self.lib.tv.start()

    async def test_terminal_auth_error_requires_explicit_reset(self):
        await self.lib.tv.start()
        self.row['status']='refresh token is empty'
        self.row['addition']='{"refresh_token":"PRIVATE","query_token":"OLD"}'
        before=self.calls.count('/api/admin/storage/enable')
        for call in (self.lib.tv.status,self.lib.tv.confirm,self.lib.tv.start):
            self.assertEqual((await call())['state'],'token_invalid')
        self.assertEqual(self.calls.count('/api/admin/storage/enable'),before)
        s=await self.lib.tv.reset_failed()
        self.assertEqual(s['state'],'scan')
        self.assertNotIn('PRIVATE',self.row['addition'])
        self.row['status']='设备数超限'
        self.assertEqual((await self.lib.tv.confirm())['state'],'device_limit')

    async def test_browse_and_preflight_missing_folder(self):
        await self.lib.tv.start()
        self.scan_confirmed=True
        await self.lib.tv.confirm()
        self.assertEqual((await self.lib.tv.folders('/'))['folders'],[{'name':'movie','path':'/movie'}])
        self.assertEqual(await self.lib.tv.preflight('/movie'),'/movie')
        with self.assertRaisesRegex(Exception,'目录不存在'):
            await self.lib.tv.preflight('/missing')
        self.assertEqual(self.lib.db.execute('SELECT count(*) FROM tv_paths').fetchone()[0],0)

    async def test_multi_storage_and_scheduled_tasks(self):
        await self.lib.tv.start();self.scan_confirmed=True;await self.lib.tv.confirm()
        mgr=self.lib.storage_tasks;second=mgr.add('Second');aid=second['aid'];bridge=mgr.bridge(aid)
        self.assertEqual((await bridge.start())['state'],'scan')
        self.assertEqual((await bridge.confirm())['state'],'ready')
        self.assertNotEqual(await bridge.ready_id(),await self.lib.tv.ready_id())
        self.assertEqual(len(await mgr.storages()),2)
        data=dict(name='daily',aid=TV_ACCOUNT,remote='/movie',target='primary/movie',daily='02:00',enabled=True)
        t=await mgr.save(data);t2=await mgr.save(dict(data,aid=aid,target='secondary/movie'))
        mgr.request(t);self.assertTrue(await mgr.run_due());self.assertIn('完成',mgr.tasks()[0]['last_status'])
        # Simulate a daily due time, not another manual request.
        self.lib.db.execute('UPDATE tv_tasks SET next_due=0 WHERE id=?',(t2,));self.lib.db.commit();self.assertTrue(await mgr.run_due())
        files=self.lib.db.execute('SELECT aid,path FROM files ORDER BY path').fetchall();self.assertEqual(len(files),2)
        self.assertEqual({x[0] for x in files},{TV_ACCOUNT,aid})
        for account,path in files:
            uri=(self.lib.output/path).read_text().strip();url=self.proxy+uri.split(':8099',1)[1]
            async with self.http.get(url,allow_redirects=False) as r:
                self.assertEqual(r.status,302);self.assertTrue(r.headers['Location'].endswith('signed-test' if account==TV_ACCOUNT else 'signed-other'))
        self.assertEqual(self.lib.stats['bytes'],0)
        with self.assertRaises(Exception): await mgr.save(dict(data,aid=aid,target='primary/movie/child'))
        mgr.delete(t2);self.assertEqual(len(mgr.tasks()),1);self.assertTrue((self.lib.output/'secondary/movie/Test.mp4.strm').exists())

    async def test_transfer_to_tv_task_then_emby_scan(self):
        from types import SimpleNamespace
        from app.services.strm_service import after_transfer
        from app.quark302.runtime import runtime
        await self.lib.tv.start();self.scan_confirmed=True;await self.lib.tv.confirm()
        # Prepare a single transfer account; separate TV authorization is explicitly acknowledged.
        cookie='cookie=test'
        raw=dict(self.lib.config,emby=self.emby_addr,emby_refresh=True,emby_key='mock-key',transfer_tv_aid=TV_ACCOUNT)
        with self.assertRaisesRegex(Exception,'同一个夸克账号'):
            self.lib.validate(raw,cookie)
        self.lib.config=self.lib.validate(dict(raw,confirm_transfer_account=True),cookie);self.lib.refresh(cookie)
        self.assertFalse(self.lib.public()['emby_key']);self.assertTrue(self.lib.public()['has_emby_key']);self.assertFalse(self.lib.public()['transfer_cookie_binding'])
        mgr=self.lib.storage_tasks
        task=await mgr.save(dict(name='transfer',aid=TV_ACCOUNT,remote='/movie',target='QuarkTV/movie',daily='02:00',enabled=True))
        other=mgr.add('Other');b=mgr.bridge(other['aid']);await b.start();await b.confirm()
        other_task=await mgr.save(dict(name='other',aid=other['aid'],remote='/movie',target='Other/movie',daily='02:00',enabled=True))
        settings=SimpleNamespace(quark=SimpleNamespace(cookie=cookie))
        with patch.object(runtime,'lib',self.lib):
            result=await after_transfer(settings,'/movie/episode','tv','unused',{'pending':False});self.assertTrue(result['queued'])
            result=await after_transfer(SimpleNamespace(quark=SimpleNamespace(cookie='changed=1')),'/movie/episode','tv','unused',{})
            self.assertFalse(result['ok'])
        self.assertEqual(self.lib.db.execute('SELECT requested FROM tv_tasks WHERE id=?',(other_task,)).fetchone()[0],0)
        self.lib.db.execute('UPDATE tv_tasks SET request_due=0 WHERE id=?',(task,));self.lib.db.commit()
        self.assertTrue(await mgr.run_due());self.assertTrue(self.lib.emby_sync.snapshot()['pending'])
        self.lib.db.execute('UPDATE emby_refresh_state SET due=1');self.lib.db.commit()
        self.assertTrue(await self.lib.emby_sync.run_due());self.assertEqual(self.refreshes,1)
        mgr.request(task);await mgr.run_due();self.assertFalse(self.lib.emby_sync.snapshot()['pending']);self.assertEqual(self.refreshes,1)
        # A mismatched container/media library path must not cause a scan.
        self.emby_paths=['/different'];self.lib.emby_sync.queue(manual=True);await self.lib.emby_sync.run_due();self.assertEqual(self.refreshes,1)
        # Changing the backend address never reuses a previously stored API key.
        with self.assertRaisesRegex(Exception,'API Key'):
            self.lib.validate(dict(self.lib.public(),emby='http://127.0.0.1:2'),cookie)
