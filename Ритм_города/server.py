"""Local educational API. A and B are release candidates, not reference answers."""
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
from threading import RLock
from copy import deepcopy
import json
ROOT=Path(__file__).resolve().parent
class Festival:
 def __init__(self): self.lock=RLock(); self.reset()
 def reset(self):
  self.rows={101:dict(id=101,title='Северный ветер',stage='river',start=1080,duration=40,status='draft',version=1),102:dict(id=102,title='Медные птицы',stage='river',start=1130,duration=30,status='published',version=1),103:dict(id=103,title='Тихий берег',stage='park',start=1080,duration=30,status='draft',version=1)};self.receipts={};self.audit=[]
 def call(self,method,path,headers=None,body=None):
  with self.lock: return self._call(method,path,headers or {},body)
 def _call(self,method,path,h,b):
  def out(s,d):return s,deepcopy(d)
  build=h.get('x-build','A')
  if build not in ('A','B'): return out(400,{'code':'BAD_BUILD'})
  if path=='/api/reset' and method=='POST': self.reset(); return out(200,{'reset':True})
  if path=='/api/shows' and method=='GET':return out(200,list(self.rows.values()))
  if path=='/api/audit' and method=='GET':return out(200,self.audit)
  try: prefix,ident=path.rsplit('/',1); ident=int(ident)
  except (ValueError,AttributeError):return out(404,{'code':'NOT_FOUND'})
  if prefix!='/api/shows' or ident not in self.rows:return out(404,{'code':'NOT_FOUND'})
  row=self.rows[ident]
  if method=='GET':return out(200,row)
  if method!='PATCH':return out(405,{'code':'METHOD_NOT_ALLOWED'})
  key=h.get('idempotency-key');ver=h.get('if-match')
  if not key or ver is None:return out(400,{'code':'MISSING_HEADER'})
  if not isinstance(b,dict) or not b or set(b)-{'start','duration','stage','status'}:return out(400,{'code':'BAD_BODY'})
  fingerprint=json.dumps([path,ver,b],sort_keys=True)
  if key in self.receipts:
   oldfp,receipt=self.receipts[key]
   if oldfp!=fingerprint:return out(409,{'code':'KEY_REUSED'})
   if build=='B':return out(200,receipt)
  if build=='A' and key not in self.receipts and ver!=str(row['version']):return out(412,{'code':'STALE_VERSION'})
  candidate={**row,**b}
  if candidate['stage'] not in ('river','park') or type(candidate['start']) is not int or not 0<=candidate['start']<=1439 or type(candidate['duration']) is not int or not 1<=candidate['duration']<=180 or candidate['start']+candidate['duration']>1440 or candidate['status'] not in ('draft','published','cancelled'):return out(400,{'code':'BAD_VALUE'})
  allowed={'draft':{'draft','published','cancelled'},'published':{'published','cancelled'},'cancelled':{'cancelled'}}
  if candidate['status'] not in allowed[row['status']]:return out(409,{'code':'BAD_TRANSITION'})
  clash=any(x['id']!=ident and x['status']!='cancelled' and candidate['status']!='cancelled' and x['stage']==candidate['stage'] and candidate['start']<x['start']+x['duration'] and x['start']<candidate['start']+candidate['duration'] for x in self.rows.values())
  if clash:
   if build=='A':self.rows[ident]=candidate
   return out(409,{'code':'OVERLAP'})
  candidate['version']=row['version']+1;self.rows[ident]=candidate
  self.audit.append({'seq':len(self.audit)+1,'show':ident,'version':candidate['version'],'key':key})
  self.receipts[key]=(fingerprint,deepcopy(candidate))
  return out(200,candidate)
APP=Festival()
class Handler(SimpleHTTPRequestHandler):
 def __init__(self,*args,**kwargs):super().__init__(*args,directory=str(ROOT),**kwargs)
 def api(self):
  try:
   n=int(self.headers.get('Content-Length','0'))
   if n>16384:raise ValueError()
   body=json.loads(self.rfile.read(n)) if n else None
  except (ValueError,UnicodeError):status,data=400,{'code':'BAD_JSON'}
  else:status,data=APP.call(self.command,self.path,{k.lower():v for k,v in self.headers.items()},body)
  raw=json.dumps(data,ensure_ascii=False).encode(); self.send_response(status);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Cache-Control','no-store');self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw)
 def do_GET(self):
  if self.path.startswith('/api/'):self.api()
  else:super().do_GET()
 def do_POST(self):self.api()
 def do_PATCH(self):self.api()
 def do_DELETE(self):self.api()
if __name__=='__main__':
 print('Откройте http://127.0.0.1:8766/START.html ; остановка Ctrl+C')
 ThreadingHTTPServer(('127.0.0.1',8766),Handler).serve_forever()
