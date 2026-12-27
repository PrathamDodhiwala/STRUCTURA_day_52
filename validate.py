from engine import *
import json
def execute(c,x):
    if c in ['annual monthly','invalid rate']:return float(monthly(x['annual']))
    if c=='monthly annual':return 1-(1-x['monthly'])**12
    if c=='static tranche loss':return min(x['pool']*(x['detachment']-x['attachment']),max(0,x['loss']-x['attachment']*x['pool']))
    if c=='invalid input':
        k,v=next(iter(x.items()))
        if k=='invalid correlation':assumptions(overrides={'correlation':v})
        else:
            p=pool.copy();p.loc[0,{'negative principal':'principal_inr_m','zero maturity':'maturity_months','invalid LGD':'lgd'}[k]]=v;validate_pool(p)
        return None
    a,w,t,val,_,_=baseline(x.get('scenario','Base'))
    if c=='asset rollforward':return a.loc[a.month==x['month'],'closing'].iloc[0]
    if c=='recovery queue':return a.loc[a.month==x['month'],'pending_close'].iloc[0]
    if c=='cash conservation':return w.loc[w.month==x['month'],'cash_error'].iloc[0]
    if c=='tranche rollforward':return t.loc[(t.month==x['month'])&(t.tranche==x['tranche']),'closing'].iloc[0]
    if c=='lifetime tranche reconciliation':return val.loc[val.tranche==x['tranche'],'terminal_balance'].iloc[0]
    raise ValueError('unknown case')
@lru_cache
def run():
    rows=[]
    for r in read('validation_cases').itertuples():
        actual=None;ok=False
        try:
            actual=execute(r.category,json.loads(r.inputs));ok=pd.isna(r.expected_error) and abs(actual-float(r.expected))<=r.tolerance
        except ValueError:
            actual='ValueError';ok=not pd.isna(r.expected_error) and 'ValueError' in r.expected_error
        rows.append(dict(test_id=r.test_id,category=r.category,expected=r.expected if pd.isna(r.expected_error) else r.expected_error,actual=actual,tolerance=r.tolerance,status='PASS' if ok else 'FAIL'))
    return pd.DataFrame(rows)
if __name__=='__main__':
    r=run();r.to_csv('validation_results.csv',index=False);print(r.status.value_counts());print(r[r.status=='FAIL'].head(10))
