"""印象冰淇淋。仅使用 Python 3 标准库。"""
import json
import io
import os
import re
import sqlite3
import secrets
import socket
import ipaddress
import sys
import time
import threading
import webbrowser
import zipfile
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from xml.sax.saxutils import escape
from datetime import datetime

ROOT = Path(__file__).resolve().parent
BANK = json.loads((ROOT/'bank.json').read_text(encoding='utf8'))
DB = Path(os.getenv('SCOOP_DB', ROOT/'data'/'survey.sqlite3'))
PORT = int(os.getenv('SCOOP_PORT', '8826'))
LAN = '--lan' in sys.argv
IPS = [s for s in socket.gethostbyname_ex(socket.gethostname())[2]
       if ipaddress.ip_address(s).is_private and not s.startswith(('127.', '169.254.'))] if LAN else []
ADDRESSES = ['127.0.0.1'] + list(dict.fromkeys(IPS))
HOSTS = {f'{h}:{PORT}' for h in ADDRESSES+['localhost']}
RANGES = [range(1,16),range(16,28),range(28,46)]
DB.parent.mkdir(parents=True, exist_ok=True)
def connect():
    return sqlite3.connect(DB, timeout=8)

with closing(connect()) as db, db:
    db.executescript("""
        CREATE TABLE IF NOT EXISTS draws (ticket TEXT PRIMARY KEY, ids TEXT NOT NULL, created INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS responses (
           id INTEGER PRIMARY KEY, ticket TEXT UNIQUE NOT NULL, nickname TEXT NOT NULL, submitted TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS answers (
           response_id INTEGER NOT NULL REFERENCES responses(id),
           position INTEGER NOT NULL, item INTEGER NOT NULL, trait INTEGER NOT NULL,
           PRIMARY KEY(response_id,position), UNIQUE(response_id,item));
    """)

def draw():
    ids = [n for group in RANGES for n in secrets.SystemRandom().sample(group,5)]
    ticket = secrets.token_urlsafe(24)
    with closing(connect()) as db, db:
        now = int(time.time())
        db.execute("DELETE FROM draws WHERE created < ?",(now-7*86400,))
        db.execute("INSERT INTO draws VALUES(?,?,?)",(ticket,json.dumps(ids),now))
    return {'ticket':ticket,'ids':ids,**BANK}

def submit(data):
    if not isinstance(data,dict): raise ValueError
    name, ticket, votes = (data.get(k) for k in ('name','ticket','votes'))
    if not isinstance(name,str) or not isinstance(ticket,str) or len(ticket)!=32:raise ValueError
    name = name.strip()
    if not (1<=len(name)<=24) or any(not ch.isprintable() and ch not in '\u200d\u3000' for ch in name):raise ValueError
    if not isinstance(votes,list) or len(votes)!=15 or any(type(v)!=int or not 0<=v<10 for v in votes):
        raise ValueError
    with closing(connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        saved=db.execute('SELECT id FROM responses WHERE ticket=?',(ticket,)).fetchone()
        if saved: return {'ok':True}
        row=db.execute('SELECT ids FROM draws WHERE ticket=?',(ticket,)).fetchone()
        if not row:return {'expired':True}
        ids=json.loads(row[0])
        stamp=datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        rid=db.execute("INSERT INTO responses(ticket,nickname,submitted) VALUES(?,?,?)",(ticket,name,stamp)).lastrowid
        db.executemany("INSERT INTO answers VALUES(?,?,?,?)",
                       [(rid,i+1,item,votes[i]) for i,item in enumerate(ids)])
        db.execute('DELETE FROM draws WHERE ticket=?',(ticket,))
    return {'ok':True}

def report():
    rows=[]
    counts=[[0]*10 for _ in range(45)]
    with closing(connect()) as db:
        for rid,name,stamp,item,trait in db.execute("""
          SELECT r.id,nickname,submitted,item,trait FROM responses r
          JOIN answers a ON r.id=a.response_id ORDER BY r.id DESC,a.position"""):
            if not rows or rid!=rows[-1]['id']:
                rows.append({'id':rid,'name':name,'time':stamp,'answers':[]})
            rows[-1]['answers'].append([item,trait])
            counts[item-1][trait]+=1
    return {**BANK,'rows':rows,'counts':counts,'links':[f'http://{ip}:{PORT}/' for ip in IPS]}

def column(n):
    s=''
    while n:
        n,j=divmod(n-1,26)
        s=chr(65+j)+s
    return s

def excel(data):
    items,traits,groups = (data[k] for k in ('items','traits','categories'))
    def cat(n):return groups[0 if n<=15 else 1 if n<=27 else 2]
    def wide():
        for r in data['rows']:
            votes=dict(r['answers'])
            yield [r['id'],r['name'],r['time']]+[traits[votes[n]] if n in votes else None for n in range(1,46)]
    def detail():
        for r in data['rows']:
            for i,(n,t) in enumerate(r['answers']):
                yield [r['id'],r['name'],r['time'],i+1,cat(n),n,items[n-1],traits[t]]
    def totals():
        for n,row in enumerate(data['counts'],1):
            best='、'.join(traits[i] for i,v in enumerate(row) if v and v==max(row))
            yield [n,cat(n),items[n-1],sum(row),best]+row
    # Insert only data rows in the three pre-formatted sheets. Treat all user text as literal strings.
    def sheet(xml,rows,width):
        buf=io.StringIO()
        end=1
        for end,vals in enumerate(rows,2):
            buf.write(f'<x:row r="{end}" ht="21" customHeight="1">')
            for j,val in enumerate(vals,1):
                if val is None:continue
                addr=column(j)+str(end)
                if type(val)==int:buf.write(f'<x:c r="{addr}"><x:v>{val}</x:v></x:c>')
                else:
                    literal=re.sub(r'_(?=x[0-9a-fA-F]{4}_)','_x005F_',str(val))
                    buf.write(f'<x:c r="{addr}" t="inlineStr"><x:is><x:t>{escape(literal)}</x:t></x:is></x:c>')
            buf.write('</x:row>')
        buf.write(f'</x:sheetData><x:autoFilter ref="A1:{column(width)}{end}"/>')
        return xml.replace(b'</x:sheetData>',buf.getvalue().encode('utf8'))
    output=io.BytesIO()
    sheets={f'xl/worksheets/sheet{i}.xml':args for i,args in enumerate([(wide(),48),(detail(),8),(totals(),15)],1)}
    with zipfile.ZipFile(ROOT/'table.xlsx') as src,zipfile.ZipFile(output,'w',zipfile.ZIP_DEFLATED) as dest:
        for f in src.namelist():
            b=src.read(f)
            dest.writestr(f,sheet(b,*sheets[f]) if f in sheets else b)
    return output.getvalue()

class Page(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def reply(self,value,status=200,mime='application/json; charset=utf-8',download=False):
        b=value if isinstance(value,bytes) else json.dumps(value,ensure_ascii=False).encode('utf8')
        self.send_response(status)
        self.send_header('Content-Type',mime)
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Length',str(len(b)))
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Content-Security-Policy',"default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        if download:self.send_header('Content-Disposition','attachment; filename="icecream-'+datetime.now().strftime('%Y%m%d-%H%M%S')+'.xlsx"')
        self.end_headers()
        self.wfile.write(b)
    def route(self):
        host=self.headers.get('Host','')
        if host not in HOSTS:return self.reply({},403)
        local=self.client_address[0]=='127.0.0.1' and host.split(':')[0] in ('127.0.0.1','localhost')
        path=self.path.partition('?')[0]
        if self.command=='POST':
            if self.headers.get('Origin') not in (None,'http://'+host):return self.reply({},403)
            if self.headers.get_content_type()!='application/json':return self.reply({},415)
            size=int(self.headers.get('Content-Length','0'))
            if not 0<=size<=4096:return self.reply({},413)
            body=json.loads(self.rfile.read(size) or b'{}')
            if path=='/api/draw':return self.reply(draw())
            if path=='/api/submit':return self.reply(submit(body))
            return self.reply({},404)
        if path.startswith(('/admin','/api/report','/export')):
            if not local:return self.reply({},403)
            if path=='/api/report':return self.reply(report())
            if path=='/export.xlsx':return self.reply(excel(report()),200,'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',True)
        file={'/':'index.html','/admin':'admin.html','/admin/':'admin.html','/admin.js':'admin.js',
              '/app.js':'app.js','/style.css':'style.css'}.get(path)
        if not file or not (ROOT/'static'/file).is_file():return self.reply({},404)
        mime={'html':'text/html; charset=utf-8','js':'text/javascript; charset=utf-8','css':'text/css'}
        self.reply((ROOT/'static'/file).read_bytes(),200,mime[file.split('.')[-1]])
    def do_GET(self):
        self.connection.settimeout(15)
        try:self.route()
        except (ValueError,UnicodeError,RecursionError):self.reply({},400)
        except (sqlite3.Error,OSError):self.reply({},503)
    do_POST=do_GET

if __name__=='__main__':
    url=f'http://127.0.0.1:{PORT}/'
    servers=[]
    try:
        servers.append(ThreadingHTTPServer(('127.0.0.1',PORT),Page))
    except OSError:
        print('本机端口已占用，请查看已启动的问卷。')
        if '--open' in sys.argv:webbrowser.open(url+'admin')
        raise
    for ip in IPS[:]:
        try:servers.append(ThreadingHTTPServer((ip,PORT),Page))
        except OSError:IPS.remove(ip)
    for server in servers[1:]:
        threading.Thread(target=server.serve_forever,daemon=True).start()
    print('本机答题',url,'\n本机后台',url+'admin',flush=True)
    for ip in IPS:print('同网答题',f'http://{ip}:{PORT}/',flush=True)
    if '--open' in sys.argv:webbrowser.open(url+'admin')
    try:servers[0].serve_forever()
    except KeyboardInterrupt:pass
    finally:
        for server in servers:server.server_close()
