"""Persistent TV storages and per-directory STRM schedules. No remote writes."""
import asyncio
from datetime import datetime, timedelta
import re
import secrets
import time
from .drive import Problem, Quark
from .cookie_stores import browse_quark_folders
from .tv import TV_ACCOUNT, TVBridge, TVDrive, tv_path


def target_path(value):
    value = value.strip().replace('\\', '/')
    parts = value.split('/')
    if not value or value.startswith('/') or any(not p or p in ('.','..') or p != p.strip(' .') or re.search(r'[:*?"<>|\x00-\x1f]', p) for p in parts):
        raise Problem('STRM 输出目录必须是挂载根目录下的相对文件夹，例如 QuarkTV/电影')
    if len(value) > 512:
        raise Problem('输出目录过长')
    return value


def next_daily(hhmm):
    if not re.fullmatch(r'(?:[01][0-9]|2[0-3]):[0-5][0-9]', hhmm or ''):
        raise Problem('定时格式应为 HH:MM')
    hour, minute = map(int, hhmm.split(':'))
    now = datetime.now()
    due = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if due <= now:
        due += timedelta(days=1)
    return due.timestamp()


class StorageTasks:
    def __init__(self, lib):
        self.lib, self.db = lib, lib.db
        self.active_task = None
        self.db.executescript('''
            CREATE TABLE IF NOT EXISTS tv_storages(aid TEXT PRIMARY KEY, name TEXT NOT NULL UNIQUE);
            CREATE TABLE IF NOT EXISTS tv_tasks(id TEXT PRIMARY KEY, name TEXT NOT NULL, aid TEXT NOT NULL,
                remote TEXT NOT NULL, target TEXT NOT NULL, daily TEXT NOT NULL, enabled INTEGER NOT NULL,
                next_due REAL NOT NULL, requested INTEGER NOT NULL DEFAULT 0,
                last_run REAL NOT NULL DEFAULT 0, last_status TEXT NOT NULL DEFAULT '',
                UNIQUE(aid,remote), UNIQUE(target));
        ''')
        if 'request_due' not in {r[1] for r in self.db.execute('PRAGMA table_info(tv_tasks)')}:
            self.db.execute('ALTER TABLE tv_tasks ADD COLUMN request_due REAL NOT NULL DEFAULT 0')
        self.db.execute('INSERT OR IGNORE INTO tv_storages VALUES (?,?)', (TV_ACCOUNT,'夸克 TV 账号 1'))
        self.db.commit()

    def load_bridges(self):
        for aid, in self.db.execute('SELECT aid FROM tv_storages'):
            if aid != TV_ACCOUNT:
                self.lib.tv_bridges[aid] = TVBridge(self.lib.http,self.db,aid=aid,url=self.lib.tv.url,password=self.lib.tv.password)

    def bridge(self, aid):
        if aid not in self.lib.tv_bridges:
            raise Problem('存储不存在')
        return self.lib.tv_bridges[aid]

    async def storages(self):
        rows=self.db.execute('SELECT aid,name FROM tv_storages ORDER BY rowid').fetchall()
        async def status(aid,name):
            try:
                state=(await self.bridge(aid).status())['state'] if self.bridge(aid).available else 'unavailable'
            except Exception:
                state='unavailable'
            return dict(aid=aid,name=name,state=state,type='quark_tv')
        return await asyncio.gather(*(status(aid,name) for aid,name in rows))

    def add(self, name):
        name=name.strip()
        if not name or len(name)>40: raise Problem('请输入 1–40 字的存储名称')
        if not self.lib.tv.available: raise Problem('未部署 TV 授权组件')
        if self.db.execute('SELECT count(*) FROM tv_storages').fetchone()[0]>=20: raise Problem('最多 20 个存储')
        if self.db.execute('SELECT 1 FROM tv_storages WHERE name=?',(name,)).fetchone(): raise Problem('存储名称已存在')
        aid='tv_'+secrets.token_hex(8)
        self.db.execute('INSERT INTO tv_storages VALUES (?,?)',(aid,name)); self.db.commit()
        bridge=TVBridge(self.lib.http,self.db,aid=aid,url=self.lib.tv.url,password=self.lib.tv.password)
        self.lib.tv_bridges[aid]=bridge
        if self.lib.config['enabled'] and self.lib.config['tv_enabled']:
            self.lib.clients[aid]=TVDrive(bridge)
        return dict(aid=aid,name=name,state='unbound')

    def rename(self, aid, name):
        self.bridge(aid); name=name.strip()
        if not name or len(name)>40: raise Problem('请输入 1–40 字的存储名称')
        if self.db.execute('SELECT 1 FROM tv_storages WHERE name=? AND aid!=?',(name,aid)).fetchone(): raise Problem('存储名称已存在')
        self.db.execute('UPDATE tv_storages SET name=? WHERE aid=?',(name,aid));self.db.commit()

    def tasks(self):
        cols=('id','name','aid','remote','target','daily','enabled','next_due','requested','last_run','last_status')
        return [dict(zip(cols,row),running=row[0]==self.active_task) for row in self.db.execute('SELECT '+','.join(cols)+' FROM tv_tasks ORDER BY rowid')]

    def is_cookie_account(self, aid):
        return aid == 'cineflow' or (isinstance(aid, str) and aid.startswith('ck_'))

    def cookie_drive(self, aid):
        if aid == 'cineflow':
            if not self.lib.configured_cookie:
                raise Problem('请先在「设置 → 存储账号」配置主夸克 Cookie')
            return Quark(self.lib.http, {**self.lib.config, 'cookie': self.lib.configured_cookie})
        return self.lib.cookie_stores.drive(aid)

    async def folders(self, aid, path, page=1):
        if self.is_cookie_account(aid):
            return await browse_quark_folders(self.cookie_drive(aid), path, page)
        return await self.bridge(aid).folders(path, page)

    async def preflight(self, aid, path):
        path = tv_path(path)
        if path == '/':
            raise Problem('请选择具体影视目录，不要同步整个网盘')
        if self.is_cookie_account(aid):
            await self.cookie_drive(aid).folder(path)
            return path
        return await self.bridge(aid).preflight(path)

    def primary_public(self):
        has_ck = bool(self.lib.configured_cookie)
        has_mb = bool(self.lib.config.get('mobile'))
        state = 'unbound' if not has_ck else ('ready' if has_mb else 'no_mobile')
        return {
            'aid': 'cineflow',
            'name': (self.lib.config.get('primary_name') or '主存储账号（设置页）').strip() or '主存储账号（设置页）',
            'state': state,
            'type': 'quark_cookie_primary',
            'has_cookie': has_ck,
            'has_mobile': has_mb,
            'enabled': True,
        }

    async def all_storages(self, *, include_tv=True):
        items = [self.primary_public(), *self.lib.cookie_stores.public_list()]
        if include_tv and self.lib.tv.available:
            items.extend(await self.storages())
        return items

    async def save(self, payload, task_id=None):
        aid=payload['aid']
        if self.is_cookie_account(aid):
            if aid not in self.lib.clients: raise Problem('请先启用内置 302 播放并确认该 Cookie 账号已配置且启用')
        else:
            self.bridge(aid)
            if aid not in self.lib.clients: raise Problem('请先启用 TV 播放功能')
        name=payload['name'].strip(); remote=tv_path(payload['remote']); target=target_path(payload['target'])
        daily=payload['daily']; enabled=bool(payload['enabled']); due=next_daily(daily)
        if not name or len(name)>80: raise Problem('请输入任务名称')
        if task_id:
            prior=self.db.execute('SELECT aid,remote,target FROM tv_tasks WHERE id=?',(task_id,)).fetchone()
            if not prior: raise Problem('任务不存在')
            if task_id==self.active_task: raise Problem('任务执行中，请稍后修改')
            if prior!=(aid,remote,target): raise Problem('为保护现有 STRM，账户和目录不可在原任务上改动，请新建任务')
        for other,oa,src,dst in self.db.execute('SELECT id,aid,remote,target FROM tv_tasks'):
            if other==task_id: continue
            if target.casefold()==dst.casefold() or target.casefold().startswith(dst.casefold()+'/') or dst.casefold().startswith(target.casefold()+'/'):
                raise Problem('STRM 输出目录与其他任务重叠')
            if oa==aid and (remote==src or remote.startswith(src+'/') or src.startswith(remote+'/')):
                raise Problem('同一个账号的源目录不能重复或重叠')
        await self.preflight(aid, remote)
        if task_id:
            self.db.execute('UPDATE tv_tasks SET name=?,daily=?,enabled=?,next_due=?,requested=CASE WHEN ?=0 THEN 0 ELSE requested END WHERE id=?',(name,daily,enabled,due,enabled,task_id))
        else:
            task_id=secrets.token_hex(8)
            self.db.execute('INSERT INTO tv_tasks(id,name,aid,remote,target,daily,enabled,next_due) VALUES (?,?,?,?,?,?,?,?)',(task_id,name,aid,remote,target,daily,enabled,due))
        self.db.commit();return task_id

    def request(self, task_id, delay=0, *, allow_running=False):
        if task_id==self.active_task and not allow_running: raise Problem('任务正在运行')
        if not self.db.execute('SELECT 1 FROM tv_tasks WHERE id=?',(task_id,)).fetchone(): raise Problem('任务不存在')
        self.db.execute('UPDATE tv_tasks SET requested=1,request_due=? WHERE id=?',(time.time()+delay,task_id));self.db.commit()

    def request_all(self):
        ids=[r[0] for r in self.db.execute('SELECT id FROM tv_tasks WHERE enabled=1 ORDER BY rowid')]
        count=0
        for tid in ids:
            if tid!=self.active_task:
                self.request(tid)
                count+=1
        return count

    def request_transfer(self, aid, path, *, pending=False):
        path=tv_path(path)
        matches=[(task,src) for task,src in self.db.execute('SELECT id,remote FROM tv_tasks WHERE aid=? AND enabled=1',(aid,)) if path==src or path.startswith(src+'/')]
        if not matches:
            raise Problem('转存成功，但未找到覆盖转存目录的已启用 STRM 任务，请在播放页配置')
        for task,_ in matches:
            self.request(task, delay=45 if pending else 5, allow_running=True)
        return len(matches)

    def delete(self, task_id):
        if task_id==self.active_task: raise Problem('任务正在运行')
        self.db.execute('DELETE FROM tv_tasks WHERE id=?',(task_id,)); self.db.commit()

    async def run_due(self):
        if self.lib.job['busy'] or not self.lib.clients: return False
        row=self.db.execute('SELECT id,aid,remote,target,daily FROM tv_tasks WHERE (requested=1 AND request_due<=?) OR (enabled=1 AND next_due<=?) ORDER BY requested DESC,next_due LIMIT 1',(time.time(),time.time())).fetchone()
        if not row: return False
        task,aid,remote,target,daily=row
        self.active_task=task
        self.db.execute('UPDATE tv_tasks SET requested=0,last_run=?,next_due=?,last_status=? WHERE id=?',(time.time(),next_daily(daily),'同步中',task));self.db.commit()
        lib=self.lib;lib.job=dict(busy=True,status='同步中',path=target,scanned=0,written=0)
        try:
            if aid not in lib.clients: raise Problem('对应播放账号未启用')
            await self.preflight(aid, remote)
            await lib.scan(remote,'',aid,target=target)
            status=f"完成：扫描 {lib.job['scanned']}，新增或更新 {lib.job['written']}"
            lib.event('sync',target,status)
        except Exception as e:
            status=str(e) if isinstance(e,Problem) else '同步异常，请检查存储状态'
            lib.event('error',target,status)
        finally:
            lib.job.update(status=status,busy=False)
            self.db.execute('UPDATE tv_tasks SET last_status=? WHERE id=?',(status,task));self.db.commit();self.active_task=None
            if lib.job['written']: lib.emby_sync.queue()
        return True
