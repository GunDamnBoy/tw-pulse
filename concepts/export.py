"""輸出縮圖。用法：python3 export.py，或只輸出一案 python3 export.py b。需要 playwright、Pillow 與 Google Chrome。"""
import functools,http.server,json,os,sys,threading,time
from pathlib import Path
from PIL import Image,ImageDraw
from playwright.sync_api import sync_playwright
HERE=Path(__file__).resolve().parent;OUT=HERE/'shots';OUT.mkdir(exist_ok=True)
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*a):pass
srv=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Quiet,directory=str(HERE)));threading.Thread(target=srv.serve_forever,daemon=True).start()
NAME=dict(a='jia',b='yi',c='bing');SIZE=dict(desktop=(1440,900,1),mobile=(390,844,2))
CHECK='''()=>{const R=s=>[...document.querySelectorAll(s)].map(e=>{const r=e.getBoundingClientRect();return [e.textContent.slice(0,14),r.left,r.top,r.right,r.bottom]}).filter(r=>r[3]>r[1]);
const text=()=>[...document.querySelectorAll('h1 span,.copy,.mark,nav a,.num,.big p,.upd')].map(e=>{const g=document.createRange();g.selectNodeContents(e);const r=g.getBoundingClientRect();return [e.textContent.slice(0,14),r.left,r.top,r.right,r.bottom]});
const L=R('.lab'),T=text(),hit=[];const o=(a,b)=>Math.min(a[3],b[3])-Math.max(a[1],b[1])>2&&Math.min(a[4],b[4])-Math.max(a[2],b[2])>2;
L.forEach((a,i)=>{T.forEach(b=>o(a,b)&&hit.push([a[0],b[0]]));L.slice(i+1).forEach(b=>o(a,b)&&hit.push([a[0],b[0]]))});
return {hit,out:L.filter(a=>a[1]<0||a[3]>innerWidth||a[2]<0).map(a=>a[0]),lines:document.querySelectorAll('h1 span').length,wrap:[...document.querySelectorAll('h1 span')].some(e=>{const g=document.createRange();g.selectNodeContents(e);return g.getClientRects().length>1}),scroll:document.documentElement.scrollWidth>innerWidth}}'''
with sync_playwright() as p:
    px=os.environ.get('HTTPS_PROXY');kw=dict(proxy={'server':px,'bypass':'127.0.0.1'}) if px else {}
    b=p.chromium.launch(channel='chrome',args=['--no-sandbox','--use-angle=swiftshader','--enable-unsafe-swiftshader','--ignore-gpu-blocklist'],**kw)
    for v,n in NAME.items():
        if sys.argv[1:] and v not in sys.argv[1:]:continue
        for kind,size,flip in (('desktop','desktop',0),('mobile','mobile',0),('opposite','desktop',1),('opposite-mobile','mobile',1)):
            w,h,s=SIZE[size];pg=b.new_page(viewport=dict(width=w,height=h),device_scale_factor=s);err=[];pg.on('pageerror',lambda e:err.append(str(e)))
            t=time.time();pg.goto(f'http://127.0.0.1:{srv.server_port}/?view={v}'+('&flip' if flip else ''));pg.wait_for_function("document.documentElement.dataset.ready==='yes'",timeout=600000);pg.wait_for_timeout(300)
            pg.screenshot(path=OUT/f'{n}-{kind}.png');print(n,kind,round(time.time()-t),'秒',json.dumps(pg.evaluate(CHECK),ensure_ascii=False),err);pg.close()
    b.close()
def sheet(name,kinds):
    im=Image.new('RGB',(1440+416+30,3*900+60),'#ffffff')
    for i,n in enumerate(NAME.values()):
        y=i*930;im.paste(Image.open(OUT/f'{n}-{kinds[0]}.png').convert('RGB'),(0,y));im.paste(Image.open(OUT/f'{n}-{kinds[1]}.png').convert('RGB').resize((416,900),Image.LANCZOS),(1470,y))
    im.save(OUT/name,quality=90)
sheet('compare.jpg',('desktop','mobile'));sheet('compare-opposite.jpg',('opposite','opposite-mobile'))
