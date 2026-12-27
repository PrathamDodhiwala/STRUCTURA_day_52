"""Local API smoke and full deterministic/reference MC comparison."""
import json,subprocess,sys,time,urllib.request,urllib.error
from pathlib import Path
from engine import *
from validate import run
p=subprocess.Popen([sys.executable,'app.py','--no-browser','--port','8064'],cwd=Path(__file__).parent,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
url='http://127.0.0.1:8064'
try:
    for _ in range(120):
        try:
            with urllib.request.urlopen(url,timeout=.5) as r:assert b'STRUCTURA' in r.read()
            break
        except OSError:time.sleep(.25)
    else:raise RuntimeError('Server failed to start')
    def get(path):
        with urllib.request.urlopen(url+path,timeout=120) as r:return r.read()
    def call(op,v):
        req=urllib.request.Request(url+'/api/'+op,data=json.dumps(v).encode(),headers={'Content-Type':'application/json'})
        with urllib.request.urlopen(req,timeout=120) as r:return json.load(r)
    assert b'function waterfall' in get('/app.js') and b'--burg' in get('/style.css')
    d=json.loads(get('/api/data'));assert d['metrics']['loans']==300 and len(d['stress'])==18
    assert len(d['validation'])==934 and all(r['status']=='PASS' for r in d['validation'])
    assert len(call('loan',{'id':'L0001'}))==66
    base=d['base']['summary'];ad=call('deal',{'scenario':'Combined adverse'})
    assert ad['summary']['pool_net_loss']>base['pool_net_loss']
    assert ad['summary']['max_cash_error']<1e-8
    pro=call('deal',{'scenario':'Pro rata'});assert pro['summary']['trigger_months']!=base['trigger_months']
    pv=call('deal',{'discount':{'Senior':.12}});assert pv['valuation'][0]['pv']<d['base']['valuation'][0]['pv']
    rr=call('risk',{'scenario':'Base','paths':5000,'seed':7,'overrides':{'correlation':.45}});assert rr['paths']==5000 and rr['correlation']==.45
    try:call('deal',{'overrides':{'correlation':1.1}})
    except urllib.error.HTTPError as e:assert e.code==422
    else:raise AssertionError('invalid input accepted')
    print('All HTTP smoke checks passed.')
finally:p.terminate();p.wait()
ref=read('expected_tranche_valuation');ref_r=read('expected_tranche_risk')
checks=[]
for name in sc.scenario:
    *_,v,s,l=baseline(name)
    expected=ref[ref.scenario==name]
    for col in ['principal','principal_paid','write_down','annual_effective_irr','pv','wal_months_paid_only']:
        np.testing.assert_allclose(v[col],expected[col],atol=2e-8,rtol=1e-10,equal_nan=True)
    r=pd.DataFrame(risk(assumptions(name))['tranches'])
    ex=ref_r[ref_r.scenario==name]
    for col in ['expected_loss','impairment_probability','detachment_probability','var99','es99']:
        np.testing.assert_allclose(r[col],ex[col],atol=2e-8,rtol=1e-10)
    checks.append(name)
print(f'{len(checks)} scenarios: valuation and seeded risk outputs reconciled.')
