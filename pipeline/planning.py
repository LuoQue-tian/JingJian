"""Loopback interface for inspecting and explicitly saving plans. No execute route."""
import argparse,json,secrets,webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from http.client import HTTPConnection
from . import planner as pl,voiceflow as wf

from .environment import Settings
HOST='127.0.0.1'
PORT=18263

def serve(store,port):
    token=secrets.token_hex(24)
    class Handler(Settings,BaseHTTPRequestHandler):
        def log_message(self,*_):pass
        def host(self):return f'{HOST}:{self.server.server_port}'
        def reply(self,data,status=200,html=False):
            raw=(data if html else wf.encode(data)).encode('utf8')
            self.send_response(status)
            self.send_header('Content-Type',('text/html' if html else 'application/json')+'; charset=utf-8')
            self.send_header('Content-Length',str(len(raw)))
            self.send_header('X-Content-Type-Options','nosniff')
            self.send_header('Cache-Control','no-store')
            self.send_header('Content-Security-Policy',"default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'nonce-"+token+"'; frame-ancestors 'none'; base-uri 'none'; object-src 'none'; form-action 'none'")
            self.end_headers()
            self.wfile.write(raw)
        def do_GET(self):
            if self.settings(token):return
            if self.headers.get('Host')!=self.host():return self.reply({},403)
            if self.path=='/':
                return self.reply((wf.HOME/'planning.html').read_text('utf-8-sig').replace('__TOKEN__',token),html=True)
            if self.path=='/api/init':
                return self.reply(dict(format=pl.FORMAT,examples=pl.examples(),assets=pl.catalog(),saved=store.list()))
            return self.reply({},404)
        def do_POST(self):
            if self.settings(token):return
            if (self.headers.get('Host')!=self.host() or self.headers.get('Origin')!='http://'+self.host()
                or self.headers.get('X-P2-Token')!=token or self.headers.get_content_type()!='application/json'):
                return self.reply({},403)
            if self.path not in ('/api/preview','/api/save','/api/open'):return self.reply({},404)
            try:
                n=int(self.headers.get('Content-Length','0'))
                if not 0<n<=131072:raise ValueError('请求大小错误')
                d=json.loads(self.rfile.read(n).decode('utf8'))
                if not isinstance(d,dict):raise ValueError('请求格式错误')
                if self.path=='/api/open':p=store.reopen(d['id'])
                elif self.path=='/api/save':p=store.save(d['brief'],d['id'])
                else:p=pl.compile_plan(d['brief'])
                previous=d.get('previous')
                diff=pl.change(store.read(previous),p) if self.path=='/api/preview' and previous and p['ready'] else None
                return self.reply(dict(plan=p,saved=store.list(),diff=diff))
            except (ValueError,KeyError,TypeError,OverflowError,RecursionError) as exc:
                return self.reply(dict(error=str(exc)[:140]),400)
            except OSError:return self.reply(dict(error='本机文件不可用，请核对后重试'),409)
    return ThreadingHTTPServer((HOST,port),Handler)

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--open',action='store_true')
    args=ap.parse_args()
    url=f'http://{HOST}:{PORT}/'
    if args.open:
        conn=HTTPConnection(HOST,PORT,timeout=2)
        try:
            conn.request('GET','/api/init')
            res=conn.getresponse()
            if res.status==200 and json.loads(res.read()).get('format')==pl.FORMAT:
                webbrowser.open(url)
                return
        except (OSError,ValueError):pass
        finally:conn.close()
    with serve(pl.Plans(),PORT) as server:
        print(url,flush=True)
        if args.open:webbrowser.open(url)
        try:server.serve_forever()
        except KeyboardInterrupt:pass
if __name__=='__main__':main()
