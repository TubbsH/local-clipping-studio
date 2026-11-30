"""Opt-in official publishing APIs. Credentials never leave Windows DPAPI storage."""
import ctypes
import json
import os
import re
import secrets
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

import httpx
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, SecretStr, model_validator


class Destination(BaseModel):
    platform: Literal['tiktok','instagram']
    mode: Literal['draft','direct'] = 'draft'
    privacy: str | None = None
    allow_comments: bool = False
    allow_duet: bool = False
    allow_stitch: bool = False
    branded: bool = False
    own_brand: bool = False
    ai_generated: bool = False


class PublishPlan(BaseModel):
    caption: str = Field(default='',max_length=2200)
    destinations: list[Destination] = Field(min_length=1,max_length=2)
    consent: Literal[True]

    @model_validator(mode='after')
    def unique(self):
        if len(self.caption.encode('utf-16-le'))//2>2200:
            raise ValueError('Caption exceeds TikTok’s 2,200 UTF-16 character limit')
        if len({d.platform for d in self.destinations})!=len(self.destinations):
            raise ValueError('Choose each platform once')
        for d in self.destinations:
            if d.platform=='tiktok' and d.mode=='direct' and not d.privacy:
                raise ValueError('Choose TikTok visibility explicitly')
        return self


def protect(data, decrypt=False):
    if os.name!='nt':
        raise RuntimeError('Credential storage requires Windows DPAPI')
    from ctypes import wintypes
    class Blob(ctypes.Structure):
        _fields_=[('size',wintypes.DWORD),('data',ctypes.POINTER(ctypes.c_ubyte))]
    buffer=ctypes.create_string_buffer(data)
    source=Blob(len(data),ctypes.cast(buffer,ctypes.POINTER(ctypes.c_ubyte)));target=Blob()
    crypt=ctypes.WinDLL('crypt32',use_last_error=True)
    function=crypt.CryptUnprotectData if decrypt else crypt.CryptProtectData
    function.argtypes=[ctypes.POINTER(Blob),ctypes.c_void_p,ctypes.c_void_p,ctypes.c_void_p,ctypes.c_void_p,wintypes.DWORD,ctypes.POINTER(Blob)]
    function.restype=wintypes.BOOL
    if not function(ctypes.byref(source),None,None,None,None,1,ctypes.byref(target)):
        raise RuntimeError('Windows could not access saved publishing credentials')
    free=ctypes.WinDLL('kernel32').LocalFree;free.argtypes=[ctypes.c_void_p];free.restype=ctypes.c_void_p
    try:return ctypes.string_at(target.data,target.size)
    finally:free(target.data)


def upload_host(url,platform):
    p=urlsplit(url);host=(p.hostname or '').lower()
    allowed=(host=='rupload.facebook.com') if platform=='instagram' else (host=='tiktokapis.com' or host.endswith('.tiktokapis.com'))
    if p.scheme!='https' or not allowed or p.username or p.password or p.port not in (None,443):
        raise ValueError('The platform returned an unexpected upload address')
    return url


def chunks(size):
    if size<=0:raise ValueError('Video is empty')
    chunk=min(size,10*1024*1024)
    count=max(1,size//chunk)
    if count>1000:raise ValueError('Video is too large for TikTok upload')
    return chunk,[(i*chunk,size if i==count-1 else (i+1)*chunk) for i in range(count)]


class Publishing:
    def __init__(self,data,project):
        self.data=Path(data);self.project=project
        self.secret=secrets.token_urlsafe(32)
        self.lock=threading.RLock();self.pool=ThreadPoolExecutor(max_workers=1)
        self.folder=self.data/'publishing';self.folder.mkdir(exist_ok=True)
        self.credentials=self.folder/'accounts.dpapi'
        self.records={}
        for path in self.folder.glob('job-*.json'):
            record=json.loads(path.read_text(encoding='utf-8'))
            if record['state'] in ('queued','uploading','processing'):
                record.update(state='check_required',message='App stopped during upload. Check the platform before retrying to avoid duplicates.')
            self.records[record['id']]=record

    def accounts(self):
        if not self.credentials.is_file():return {}
        return json.loads(protect(self.credentials.read_bytes(),True))

    def save_accounts(self,accounts):
        target=self.credentials.with_suffix('.tmp')
        target.write_bytes(protect(json.dumps(accounts).encode()))
        target.replace(self.credentials)

    def guard(self,request):
        origin=request.headers.get('origin')
        if origin and origin!=f'{request.url.scheme}://{request.url.netloc}':
            raise HTTPException(403,'Use publishing from the app window')
        if not secrets.compare_digest(request.headers.get('x-publish-token',''),self.secret):
            raise HTTPException(403,'Reload publishing settings before continuing')

    def busy(self):
        with self.lock:return any(r['state'] in ('queued','uploading','processing') for r in self.records.values())

    def update(self,record,**fields):
        with self.lock:
            record.update(fields)
            target=self.folder/f"job-{record['id']}.json"
            temporary=target.with_suffix('.tmp');temporary.write_text(json.dumps(record),encoding='utf-8');temporary.replace(target)

    def client(self):return httpx.Client(timeout=httpx.Timeout(120,connect=20),follow_redirects=False)

    def call(self,client,method,url,token,**kwargs):
        response=client.request(method,url,headers={'Authorization':f'Bearer {token}'},**kwargs)
        try:result=response.json()
        except ValueError:raise ValueError('Platform returned an unreadable response; check account status before retrying') from None
        error=result.get('error')
        if response.is_error or error and error.get('code') not in (None,'ok'):
            message=str(error.get('message') or error.get('code')) if isinstance(error,dict) else 'Platform request failed'
            raise ValueError(message.replace(token,'[redacted]')[:500])
        return result

    def connect(self,platform,token,account_id,version):
        with self.client() as client:
            if platform=='instagram':
                if not re.fullmatch(r'\d+',account_id or ''):raise ValueError('Enter the Instagram professional account ID')
                if not re.fullmatch(r'v\d+\.\d+',version):raise ValueError('Use a Graph API version such as v24.0')
                info=self.call(client,'GET',f'https://graph.facebook.com/{version}/{account_id}',token,params={'fields':'id,username'})
                label=info.get('username') or info['id']
            else:
                info=self.call(client,'GET','https://open.tiktokapis.com/v2/user/info/',token,params={'fields':'open_id,display_name'})
                user=info['data']['user'];label=user.get('display_name') or user['open_id'];account_id=user['open_id']
        with self.lock:
            accounts=self.accounts();accounts[platform]=dict(token=token,account_id=account_id,version=version,label=label)
            self.save_accounts(accounts)
        return dict(label=label,account_id=account_id)

    def enqueue(self,pid,file,plan):
        folder=self.project(pid)
        p=json.loads((folder/'project.json').read_text(encoding='utf-8'))
        if file not in p.get('exports',[]) or not re.fullmatch(r'[a-f0-9]{32}\.mp4',file):
            raise ValueError('Publish a completed MP4 export, not a preview or source video')
        if not (folder/file).is_file():raise ValueError('Export file is missing')
        accounts=self.accounts()
        for dest in plan.destinations:
            if dest.platform not in accounts:raise ValueError(f'Connect {dest.platform} in Publishing setup first')
        result=[]
        with self.lock:
            # Deletion shares this lock. Recheck after acquiring it so an export
            # cannot be queued using a path that has just moved to project trash.
            folder=self.project(pid)
            if not (folder/file).is_file():raise ValueError('Export file is missing')
            for dest in plan.destinations:
                account=accounts[dest.platform]
                existing=next((r for r in self.records.values() if (r['pid'],r['file'],r['platform'],r['account_id'])==(pid,file,dest.platform,account['account_id'])),None)
                if existing:
                    result.append(existing);continue
                record=dict(id=uuid.uuid4().hex,pid=pid,file=file,platform=dest.platform,account_id=account['account_id'],account=account['label'],state='queued',message='Queued',caption=plan.caption)
                self.records[record['id']]=record;self.update(record)
                self.pool.submit(self.run,record,dest,account)
                result.append(record)
        return result

    def run(self,record,dest,account):
        try:
            self.update(record,state='uploading',message='Uploading the selected export…')
            with self.client() as client:
                path=self.project(record['pid'])/record['file']
                if dest.platform=='tiktok':self.tiktok(client,record,dest,account,path)
                else:self.instagram(client,record,account,path)
        except Exception as exc:
            # Do not log HTTP exceptions containing signed upload URLs or access tokens.
            message=str(exc).replace(account['token'],'[redacted]') if isinstance(exc,ValueError) else 'Network or platform error. Check the platform before retrying; the post may have been accepted.'
            self.update(record,state='check_required',message=message[:500])

    def tiktok(self,client,record,dest,account,path):
        token=account['token'];size=path.stat().st_size;chunk,ranges=chunks(size)
        source=dict(source='FILE_UPLOAD',video_size=size,chunk_size=chunk,total_chunk_count=len(ranges))
        body={'source_info':source}
        endpoint='inbox/video/init/'
        if dest.mode=='direct':
            info=self.call(client,'POST','https://open.tiktokapis.com/v2/post/publish/creator_info/query/',token,json={})['data']
            if dest.privacy not in info['privacy_level_options']:raise ValueError('TikTok visibility changed. Reload creator settings and choose visibility again.')
            import av
            with av.open(str(path)) as video:duration=video.duration/av.time_base
            if duration>info['max_video_post_duration_sec']:raise ValueError('This clip exceeds your TikTok account duration limit')
            if dest.branded and dest.privacy=='SELF_ONLY':raise ValueError('TikTok does not allow branded content with Only me visibility')
            body['post_info']=dict(title=record['caption'],privacy_level=dest.privacy,
                disable_comment=not dest.allow_comments or info.get('comment_disabled',False),
                disable_duet=not dest.allow_duet or info.get('duet_disabled',False),
                disable_stitch=not dest.allow_stitch or info.get('stitch_disabled',False),
                brand_content_toggle=dest.branded,brand_organic_toggle=dest.own_brand,is_aigc=dest.ai_generated)
            endpoint='video/init/'
        initialized=self.call(client,'POST','https://open.tiktokapis.com/v2/post/publish/'+endpoint,token,json=body)['data']
        self.update(record,remote_id=initialized['publish_id'])
        url=upload_host(initialized['upload_url'],'tiktok')
        with path.open('rb') as media:
            for start,end in ranges:
                media.seek(start);block=media.read(end-start)
                response=client.put(url,content=block,headers={'Content-Type':'video/mp4','Content-Length':str(len(block)),'Content-Range':f'bytes {start}-{end-1}/{size}'})
                if response.status_code not in (201,206):raise ValueError('TikTok video transfer failed. Check TikTok before retrying.')
                self.update(record,message=f'Uploaded {int(end/size*100)}%')
        self.update(record,state='processing',message='TikTok is processing the upload…')
        for _ in range(60):
            status=self.call(client,'POST','https://open.tiktokapis.com/v2/post/publish/status/fetch/',token,json={'publish_id':record['remote_id']})['data']
            if status['status']=='PUBLISH_COMPLETE':
                self.update(record,state='published',message='TikTok confirmed publication');return
            if status['status']=='SEND_TO_USER_INBOX':
                self.update(record,state='draft_ready',message='Uploaded to TikTok inbox. Open TikTok to finish editing and publish. The API draft does not carry this caption.');return
            if status['status']=='FAILED':raise ValueError('TikTok rejected the upload: '+str(status.get('fail_reason','unknown')))
            time.sleep(5)
        self.update(record,state='check_required',message='TikTok is still processing. Check your account before submitting again.')

    def instagram(self,client,record,account,path):
        token=account['token'];base=f"https://graph.facebook.com/{account['version']}";uid=account['account_id']
        created=self.call(client,'POST',f'{base}/{uid}/media',token,data={'media_type':'REELS','upload_type':'resumable','caption':record['caption']})
        self.update(record,remote_id=created['id'])
        url=upload_host(created['uri'],'instagram');size=path.stat().st_size
        def stream():
            with path.open('rb') as file:
                while block:=file.read(1024*1024):yield block
        response=client.post(url,content=stream(),headers={'Authorization':f'OAuth {token}','offset':'0','file_size':str(size),'Content-Length':str(size),'Content-Type':'application/octet-stream'})
        if not 200<=response.status_code<300:raise ValueError('Instagram video transfer failed. Check account status before retrying.')
        if response.json().get('success') is False:raise ValueError('Instagram did not accept the video transfer. Check account status before retrying.')
        self.update(record,state='processing',message='Instagram is preparing the Reel…')
        for _ in range(5):
            status=self.call(client,'GET',f"{base}/{created['id']}",token,params={'fields':'status_code,status'})
            if status['status_code']=='FINISHED':break
            if status['status_code'] in ('ERROR','EXPIRED'):raise ValueError('Instagram rejected the video: '+str(status.get('status','unknown')))
            if status['status_code']=='PUBLISHED':self.update(record,state='published',message='Instagram confirmed publication');return
            time.sleep(60)
        else:raise ValueError('Instagram is still processing. Check the container before retrying.')
        published=self.call(client,'POST',f'{base}/{uid}/media_publish',token,data={'creation_id':created['id']})
        self.update(record,state='published',published_id=published['id'],message='Instagram confirmed Reel publication')


def router(publisher):
    route=APIRouter()
    class Connection(BaseModel):
        platform: Literal['tiktok','instagram']
        token: SecretStr = Field(min_length=1,max_length=10000)
        account_id: str = ''
        version: str = 'v24.0'
    @route.get('/api/publishing')
    def status():
        with publisher.lock:
            return dict(csrf=publisher.secret,accounts={k:{'label':v['label'],'account_id':v['account_id']} for k,v in publisher.accounts().items()},jobs=list(publisher.records.values()))
    @route.post('/api/publishing/connect')
    def connect(options:Connection,request:Request):
        publisher.guard(request)
        try:return publisher.connect(options.platform,options.token.get_secret_value(),options.account_id,options.version)
        except Exception as exc:
            raise HTTPException(400,str(exc).replace(options.token.get_secret_value(),'[redacted]')[:500] if isinstance(exc,ValueError) else 'Connection failed. Check the token, permissions, and account ID.') from None
    @route.delete('/api/publishing/accounts/{platform}')
    def disconnect(platform:str,request:Request):
        publisher.guard(request)
        with publisher.lock:
            if publisher.busy():raise HTTPException(409,'Wait for uploads to finish before disconnecting')
            accounts=publisher.accounts();accounts.pop(platform,None);publisher.save_accounts(accounts)
        return {'ok':True}
    @route.post('/api/publishing/creator')
    def creator(request:Request):
        publisher.guard(request)
        account=publisher.accounts().get('tiktok')
        if not account:raise HTTPException(400,'Connect TikTok first')
        try:
            with publisher.client() as client:return publisher.call(client,'POST','https://open.tiktokapis.com/v2/post/publish/creator_info/query/',account['token'],json={})['data']
        except Exception:raise HTTPException(400,'Could not fetch TikTok creator settings. Check video.publish permission and token expiry.') from None
    @route.post('/api/projects/{pid}/publish/{file}')
    def publish(pid:str,file:str,plan:PublishPlan,request:Request):
        publisher.guard(request)
        try:return publisher.enqueue(pid,file,plan)
        except ValueError as exc:raise HTTPException(400,str(exc)) from None
    return route
