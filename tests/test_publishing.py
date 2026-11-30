import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi import FastAPI
from fastapi.testclient import TestClient

from publishing import Publishing, PublishPlan, Destination, chunks, upload_host, protect, router


class PublishingTests(unittest.TestCase):
    def test_windows_token_storage_is_encrypted_and_authenticated(self):
        plain=b'{"token":"test-secret"}'
        encoded=protect(plain)
        self.assertNotIn(b'test-secret',encoded)
        self.assertEqual(protect(encoded,True),plain)
        with self.assertRaises(RuntimeError):protect(b'not a DPAPI blob',True)

    def test_chunk_boundaries_include_last_remainder(self):
        for size in [123,7*1024*1024,65*1024*1024+123]:
            chunk,ranges=chunks(size)
            self.assertEqual(ranges[0][0],0);self.assertEqual(ranges[-1][1],size)
            self.assertEqual(sum(b-a for a,b in ranges),size)
            self.assertEqual(len(ranges),max(1,size//chunk))
            for a,b in ranges[:-1]:self.assertTrue(5*1024*1024<=b-a<=64*1024*1024)

    def test_signed_upload_hosts_cannot_redirect_credentials(self):
        self.assertEqual(upload_host('https://upload.us.tiktokapis.com/video/?token=x','tiktok'),'https://upload.us.tiktokapis.com/video/?token=x')
        for url in ['http://rupload.facebook.com/x','https://rupload.facebook.com.evil.test/x','https://user@rupload.facebook.com/x','https://localhost/x']:
            with self.assertRaises(ValueError):upload_host(url,'instagram')

    def test_explicit_consent_and_direct_visibility_required(self):
        from pydantic import ValidationError
        for values in [dict(destinations=[dict(platform='instagram')]),dict(consent=False,destinations=[dict(platform='instagram')]),dict(consent=True,destinations=[dict(platform='tiktok',mode='direct')])]:
            with self.assertRaises(ValidationError):PublishPlan(**values)

    def test_tiktok_draft_is_transferred_and_not_reported_as_published(self):
        with tempfile.TemporaryDirectory() as temp:
            folder=Path(temp);media=folder/'video.mp4';media.write_bytes(b'test video bytes')
            pub=Publishing(folder,lambda pid:folder)
            calls=[]
            def handler(req):
                calls.append(req)
                if req.url.path.endswith('init/'):
                    body=json.loads(req.content);self.assertEqual(body['source_info']['video_size'],16)
                    return httpx.Response(200,json={'data':{'publish_id':'draft123','upload_url':'https://upload.us.tiktokapis.com/video/'},'error':{'code':'ok'}})
                if req.method=='PUT':
                    self.assertNotIn('authorization',req.headers)
                    self.assertEqual(req.headers['content-range'],'bytes 0-15/16')
                    return httpx.Response(201)
                return httpx.Response(200,json={'data':{'status':'SEND_TO_USER_INBOX'},'error':{'code':'ok'}})
            record=dict(id='a'*32,caption='Caption')
            with httpx.Client(transport=httpx.MockTransport(handler)) as client:
                pub.tiktok(client,record,Destination(platform='tiktok'),{'token':'secret'},media)
            self.assertEqual(record['state'],'draft_ready')
            self.assertEqual(len(calls),3)

    def test_instagram_local_binary_upload_then_publish(self):
        with tempfile.TemporaryDirectory() as temp:
            folder=Path(temp);media=folder/'video.mp4';media.write_bytes(b'local mp4')
            pub=Publishing(folder,lambda pid:folder);calls=[]
            def handler(req):
                calls.append(str(req.url))
                if req.url.path.endswith('/media'):
                    self.assertIn(b'upload_type=resumable',req.content)
                    return httpx.Response(200,json={'id':'container','uri':'https://rupload.facebook.com/ig-api-upload/container'})
                if req.url.host=='rupload.facebook.com':
                    self.assertEqual(req.content,b'local mp4');self.assertEqual(req.headers['offset'],'0')
                    return httpx.Response(200,json={'success':True})
                if req.url.path.endswith('/container'):return httpx.Response(200,json={'status_code':'FINISHED'})
                return httpx.Response(200,json={'id':'published-media'})
            record=dict(id='b'*32,caption='Caption')
            with httpx.Client(transport=httpx.MockTransport(handler)) as client:
                pub.instagram(client,record,dict(token='secret',version='v24.0',account_id='123'),media)
            self.assertEqual(record['state'],'published')
            self.assertEqual(record['published_id'],'published-media');self.assertEqual(len(calls),4)

    def test_duplicate_requests_do_not_publish_twice(self):
        with tempfile.TemporaryDirectory() as temp:
            folder=Path(temp);file='c'*32+'.mp4';(folder/file).write_bytes(b'video')
            (folder/'project.json').write_text(json.dumps({'exports':[file]}))
            pub=Publishing(folder,lambda pid:folder)
            plan=PublishPlan(destinations=[Destination(platform='instagram')],consent=True)
            with patch.object(pub,'accounts',return_value={'instagram':dict(token='secret',label='Creator',account_id='123')}),patch.object(pub.pool,'submit') as submit:
                first=pub.enqueue('d'*32,file,plan);second=pub.enqueue('d'*32,file,plan)
                self.assertEqual(first[0]['id'],second[0]['id']);submit.assert_called_once()
                with self.assertRaises(ValueError):pub.enqueue('d'*32,'source.mp4',plan)

    def test_routes_hide_tokens_and_require_same_origin_nonce(self):
        with tempfile.TemporaryDirectory() as temp:
            pub=Publishing(Path(temp),lambda pid:Path(temp));api=FastAPI();api.include_router(router(pub))
            with patch.object(pub,'accounts',return_value={'tiktok':dict(token='never-return-this',account_id='123',label='Creator')}),TestClient(api) as client:
                response=client.get('/api/publishing')
                self.assertNotIn('never-return-this',response.text)
                self.assertEqual(client.delete('/api/publishing/accounts/tiktok').status_code,403)
                self.assertEqual(client.delete('/api/publishing/accounts/tiktok',headers={'X-Publish-Token':pub.secret,'Origin':'https://evil.test'}).status_code,403)

    def test_interrupted_upload_requires_check_instead_of_automatic_retry(self):
        with tempfile.TemporaryDirectory() as temp:
            folder=Path(temp);(folder/'publishing').mkdir()
            (folder/'publishing/job-x.json').write_text(json.dumps(dict(id='x',state='processing')))
            pub=Publishing(folder,lambda pid:folder)
            self.assertEqual(pub.records['x']['state'],'check_required')
