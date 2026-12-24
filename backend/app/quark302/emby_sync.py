"""Debounced, durable Emby library refresh after locally committed STRM writes."""
import time
from aiohttp import ClientTimeout
from .drive import Problem


def path_match(a,b):
    a=a.replace('\\','/').rstrip('/'); b=b.replace('\\','/').rstrip('/')
    if not a or not b: return False
    if len(a)>1 and a[1]==':' or len(b)>1 and b[1]==':': a,b=a.casefold(),b.casefold()
    return a==b or a.startswith(b+'/') or b.startswith(a+'/')


class EmbySync:
    def __init__(self,lib):
        self.lib,self.db=lib,lib.db
        self.db.execute('CREATE TABLE IF NOT EXISTS emby_refresh_state(id INTEGER PRIMARY KEY CHECK(id=1), due REAL NOT NULL, attempt INTEGER NOT NULL, last_status TEXT NOT NULL)')
        self.db.execute('INSERT OR IGNORE INTO emby_refresh_state VALUES(1,0,0,\'尚未请求扫描\')');self.db.commit()

    def snapshot(self):
        row=self.db.execute('SELECT due,attempt,last_status FROM emby_refresh_state WHERE id=1').fetchone()
        return dict(pending=bool(row[0]),last_status=row[2])

    def queue(self, *, manual=False):
        cfg=self.lib.config
        if not cfg.get('emby_refresh') or not cfg.get('emby_key'):
            if manual: raise Problem('请先保存 Emby 自动扫描配置和 API Key')
            return False
        self.db.execute('UPDATE emby_refresh_state SET due=?,attempt=0,last_status=? WHERE id=1',(time.time()+(0 if manual else 8),'等待通知 Emby'));self.db.commit();return True

    async def _request(self, path, method='GET'):
        cfg=self.lib.config; url=cfg.get('emby'); key=cfg.get('emby_key')
        if not url or not key: raise Problem('未配置 Emby 后端地址或 API Key')
        async with self.lib.http.request(method,url+path,headers={'X-Emby-Token':key},allow_redirects=False,timeout=ClientTimeout(total=12)) as r:
            if r.status in (401,403): raise Problem('Emby 拒绝授权，请检查 API Key 权限')
            if not 200<=r.status<300: raise Problem(f'Emby HTTP {r.status}')
            if method=='GET': return await r.json(content_type=None)

    async def check(self):
        paths=await self._request('/Library/PhysicalPaths')
        if not isinstance(paths,list) or not all(isinstance(x,str) for x in paths): raise Problem('Emby 媒体库路径响应格式异常')
        mount=self.lib.config['mount']
        if not any(path_match(mount,p) for p in paths):
            raise Problem('Emby 尚未添加与 STRM 映射对应的媒体库目录，请检查容器挂载和 Emby 路径')
        return {'ok':True,'message':'API Key 有效，Emby 媒体库路径与 STRM 映射匹配'}

    async def run_due(self):
        due,attempt,_=self.db.execute('SELECT due,attempt,last_status FROM emby_refresh_state WHERE id=1').fetchone()
        if not due or due>time.time() or self.lib.job['busy']: return False
        if not self.lib.config.get('emby_refresh'):
            self.db.execute('UPDATE emby_refresh_state SET due=0,last_status=? WHERE id=1',('已关闭自动扫描',));self.db.commit();return True
        try:
            await self.check()
            await self._request('/Library/Refresh','POST')
            status='Emby 已接受扫描请求';next_due=0
            self.lib.event('sync','Emby 媒体库',status)
        except Exception as e:
            status=str(e) if isinstance(e,Problem) else 'Emby 连接失败，稍后重试'
            next_due=time.time()+[30,120,300][attempt] if attempt<3 and not isinstance(e,Problem) else 0
            self.lib.event('error','Emby 媒体库',status)
        self.db.execute('UPDATE emby_refresh_state SET due=?,attempt=?,last_status=? WHERE id=1',(next_due,attempt+1,status));self.db.commit();return True
