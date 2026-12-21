"""Loopback only. Run with python -B -m pipeline.desk."""
import argparse, json, secrets, threading, webbrowser, re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit
from . import jobs, drafts, voiceflow as wf

from .environment import Settings
HOST='127.0.0.1'
PORT=18262

def serve(queue,port):
    token=secrets.token_hex(24)
    class Handler(Settings,BaseHTTPRequestHandler):
        def log_message(self,*_):pass
        def host(self):
            return HOST+':'+str(self.server.server_port)
        def headers_out(self,code,typ,size):
            self.send_response(code)
            self.send_header('Content-Type',typ)
            self.send_header('Content-Length',str(size))
            self.send_header('X-Content-Type-Options','nosniff')
            self.send_header('Cache-Control','no-store')
            self.send_header('Content-Security-Policy',"default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; object-src 'none'")
        def reply(self,x,code=200):
            data=wf.encode(x).encode('utf8')
            self.headers_out(code,'application/json; charset=utf-8',len(data))
            self.end_headers()
            self.wfile.write(data)
        def stream(self,name,key,kind,download):
            path=queue.artifact(name,key,kind,validate=download)
            size=path.stat().st_size
            start,end=0,size-1
            partial=self.headers.get('Range')
            if partial:
                m=re.fullmatch(r'bytes=(\d+)-(\d*)',partial)
                if not m:return self.reply({},416)
                start=int(m[1]);end=min(end,int(m[2])) if m[2] else end
                if not 0<=start<=end:return self.reply({},416)
            count=end-start+1
            self.headers_out(206 if partial else 200,'video/mp4' if kind=='mp4' else 'text/plain; charset=utf-8',count)
            self.send_header('Accept-Ranges','bytes')
            if partial:self.send_header('Content-Range',f'bytes {start}-{end}/{size}')
            if download:self.send_header('Content-Disposition',f'attachment; filename="{name}-{key[:8]}.'+('mp4' if kind=='mp4' else kind+'.srt')+'"')
            self.end_headers()
            with path.open('rb') as f:
                f.seek(start)
                while count:
                    chunk=f.read(min(262144,count))
                    if not chunk:return
                    self.wfile.write(chunk);count-=len(chunk)
        def do_GET(self):
            if self.settings(token):return
            if self.headers.get('Host')!=self.host():return self.reply({},403)
            path=urlsplit(self.path).path
            if path=='/':
                html=(wf.HOME/'desk.html').read_text('utf-8-sig').replace('__TOKEN__',token).encode('utf8')
                self.headers_out(200,'text/html; charset=utf-8',len(html));self.end_headers()
                self.wfile.write(html);return
            if path=='/api/assets':return self.reply(drafts.catalog())
            if path.startswith('/asset/'):
                try:typ,data=drafts.thumbnail(path[7:])
                except (ValueError,KeyError,OSError):return self.reply({},404)
                self.headers_out(200,typ,len(data));self.end_headers()
                self.wfile.write(data);return
            if path=='/api/state':
                return self.reply(dict(queue.view(),instance=token[:16]))
            if path=='/api/sources':
                return self.reply({k:dict(shots=v.meta['shots'],lines=v.meta['cues'],frames=v.meta['frames']) for k,v in queue.sources.items()})
            match=re.fullmatch(r'/(media|download)/(lantern|quiz)/(original|[a-f0-9]{24})/(mp4|zh|en)',path)
            if not match:return self.reply({},404)
            kind,name,key,file=match.groups()
            try:self.stream(name,key,file,kind=='download')
            except (ConnectionAbortedError,ConnectionResetError,BrokenPipeError):pass
            except (KeyError,OSError,ValueError):self.reply(dict(error='素材缺失或版本错误'),404)
        def do_POST(self):
            if self.settings(token):return
            if (self.headers.get('Host')!=self.host() or self.headers.get('Origin')!='http://'+self.host()
                or self.headers.get('X-P2-Token')!=token or self.headers.get_content_type()!='application/json'):
                return self.reply({},403)
            try:
                size=int(self.headers.get('Content-Length','0'))
                jobs.check(0<size<=131072,'请求过大或为空')
                body=json.loads(self.rfile.read(size).decode('utf-8-sig'))
                jobs.check(isinstance(body,dict) and self.path.startswith('/api/'),'无效请求')
                self.reply(queue.action(self.path[5:],body))
            except (ValueError,KeyError,TypeError,OverflowError,RecursionError) as exc:
                self.reply(dict(error=str(exc)[:160]),400)
            except OSError:self.reply(dict(error='本地文件无法读取或保存，当前交付仍保留'),409)
    return ThreadingHTTPServer((HOST,port),Handler)

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--open',action='store_true')
    args=ap.parse_args()
    url=f'http://{HOST}:{PORT}/'
    if args.open:
        from http.client import HTTPConnection
        conn=HTTPConnection(HOST,PORT,timeout=3)
        try:
            conn.request("GET","/api/state")
            resp=conn.getresponse()
            if resp.status==200 and set(json.loads(resp.read())['projects'])==set(jobs.NAMES):
                webbrowser.open(url)
                return
        except (OSError,ValueError,KeyError):pass
        finally:conn.close()
    with wf.exclusive(drafts.ROOT):
        q=drafts.Queue()
        with serve(q,PORT) as server:
            q.start()
            print(url,flush=True)
            if args.open:webbrowser.open(url)
            try:server.serve_forever()
            except KeyboardInterrupt:pass
            finally:q.close()
if __name__=='__main__':main()

