from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from functools import lru_cache
from pathlib import Path
import json,argparse,threading,webbrowser
from engine import *
from validate import run
def clean(v):
    if isinstance(v,dict):return {str(k):clean(x) for k,x in v.items()}
    if isinstance(v,(list,tuple,np.ndarray)):return [clean(x) for x in v]
    if isinstance(v,np.generic):v=v.item()
    if isinstance(v,float) and not np.isfinite(v):return None
    return v
@lru_cache
def data():
    a,w,t,v,s,l=baseline()
    concentration={}
    for k in ['sector','region','rating','loan_type','borrower_id']:
        g=pool.groupby(k).principal_inr_m.sum().sort_values(ascending=False);concentration[k]=[dict(category=i,principal=x,weight=x/B) for i,x in g.items()]
    stress=[]
    for name in sc.scenario:
        _,_,_,z,su,_=baseline(name)
        stress.append(dict(**su,valuation=records(z)))
    return dict(pool=records(pool),capital=records(tr),metrics=dict(principal=B,loans=len(pool),borrowers=len(borrowers),horizon=H,pd=np.dot(pool.principal_inr_m,pool.annual_pd)/B,lgd=np.dot(pool.principal_inr_m,pool.lgd)/B,rate=np.dot(pool.principal_inr_m,pool.annual_effective_rate)/B,reserve=reserve0,oc=.03*B),scenarios=records(sc),base=dict(assets=records(a),waterfall=records(w),tranches=records(t),valuation=records(v),summary=s),risk=risk(assumptions()),stress=stress,concentration=concentration,validation=records(run()))
def endpoint(op,p):
    if op=='deal':return result(assumptions(p.get('scenario','Base'),p.get('overrides')),p.get('discount'))
    if op=='risk':return risk(assumptions(p.get('scenario','Base'),p.get('overrides')),p.get('paths',20000),p.get('seed',52052))
    if op=='loan':
        if p['id'] not in pool.loan_id.values:raise ValueError('unknown loan')
        return records(baseline()[5][baseline()[5].loan_id==p['id']])
    raise ValueError('unknown endpoint')
class Handler(SimpleHTTPRequestHandler):
    def __init__(self,*a,**kw):super().__init__(*a,directory=str(Path(__file__).parent/'web'),**kw)
    def send(self,x,status=200):
        b=json.dumps(clean(x),allow_nan=False).encode();self.send_response(status);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(b)));self.end_headers();self.wfile.write(b)
    def do_GET(self):
        if self.path=='/api/data':
            try:self.send(data())
            except Exception as e:self.send({'error':str(e)},500)
        else:super().do_GET()
    def do_POST(self):
        try:
            n=int(self.headers.get('Content-Length',0))
            if n>1000000:raise ValueError('request too large')
            self.send(endpoint(self.path[5:],json.loads(self.rfile.read(n))))
        except Exception as e:self.send({'error':str(e)},422)
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--port',type=int,default=8050);a.add_argument('--no-browser',action='store_true');p=a.parse_args()
    server=ThreadingHTTPServer(('127.0.0.1',p.port),Handler);url=f'http://127.0.0.1:{p.port}';print('STRUCTURA — '+url,flush=True)
    if not p.no_browser:threading.Timer(.8,lambda:webbrowser.open(url)).start()
    try:server.serve_forever()
    except KeyboardInterrupt:server.server_close()
