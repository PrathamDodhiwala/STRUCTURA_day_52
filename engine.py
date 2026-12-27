"""STRUCTURA calculation engine, adapted from the supplied executable finance specification.
Inputs are the supplied synthetic pool and tranche definitions, not precomputed outputs."""
from pathlib import Path
from types import SimpleNamespace
from functools import lru_cache
import numpy as np, pandas as pd
from scipy.special import ndtri
from scipy.optimize import brentq
P=Path(__file__).parent/'finance'
def read(n):return pd.read_csv(P/(n+'.csv'))
pool=read('loan_pool')
tr=read('tranche_structure').sort_values('priority')
sc=read('stress_scenarios')
def validate_pool(p):
    if p.loan_id.duplicated().any() or p.facility_id.duplicated().any():raise ValueError('duplicate IDs')
    for k in ['principal_inr_m','annual_effective_rate','maturity_months','annual_pd','lgd','recovery_rate','annual_cpr']:
        if not np.isfinite(p[k]).all():raise ValueError('invalid '+k)
    if (p.principal_inr_m<=0).any() or (p.maturity_months<=0).any() or (p.maturity_months%1!=0).any() or (p.annual_effective_rate<=-1).any():raise ValueError('invalid principal, maturity or rate')
    for k in ['annual_pd','lgd','recovery_rate','annual_cpr']:
        if not p[k].between(0,1).all():raise ValueError('invalid '+k)
validate_pool(pool)
B=pool.principal_inr_m.sum();H=int(pool.maturity_months.max()+6)
names=tr.tranche.tolist();attach=tr.attachment.to_numpy();detach=tr.detachment.to_numpy()
init=B*(detach-attach);cp=tr.annual_coupon.to_numpy();reserve0=.01*B
if (init<=0).any() or init.sum()>B+1e-8 or (cp<0).any():raise ValueError('invalid tranche structure')
borrowers,bi=np.unique(pool.borrower_id,return_inverse=True)
def monthly(a):
    if np.any((np.asarray(a)<0)|(np.asarray(a)>1)): raise ValueError('rate outside [0,1]')
    return 1-(1-a)**(1/12)
def parameters(s):
    sel=(pool.sector==s.sector)|(pool.loan_type==s.sector)
    pdv=np.clip(pool.annual_pd.to_numpy()*s.pd_mult*np.where(sel,s.sector_pd_mult,1),0,1)
    rec=np.clip(pool.recovery_rate.to_numpy()*s.recovery_mult,0,1)
    cpr=np.clip(pool.annual_cpr.to_numpy()*s.cpr_mult,0,1)
    rate=np.maximum(pool.annual_effective_rate.to_numpy()+pool.floating.to_numpy()*s.rate_shift,0)
    return pdv,rec,cpr,rate
def asset_schedule(s,detail=False):
    pdv,rec,cpr,rate=parameters(s); b=pool.principal_inr_m.to_numpy().copy(); maturity=pool.maturity_months.to_numpy()
    mdr=monthly(pdv); smm=monthly(cpr); im=(1+rate)**(1/12)-1
    queue=np.zeros((H+7,len(b))); rows=[]; loanrows=[]
    for m in range(1,H+1):
        op=b.copy(); pending_open=queue[m:].sum()
        sched=np.where(m<=maturity,op/np.maximum(maturity-m+1,1),0); rem=np.maximum(op-sched,0)
        default=rem*mdr; prepay=(rem-default)*smm; b=np.maximum(rem-default-prepay,0); interest=op*im
        future=default*rec; loss=default-future; queue[m+6]=future; recovery=queue[m]; pending=queue[m+1:].sum()
        cols=dict(opening=op,scheduled=sched,defaults=default,prepayments=prepay,interest=interest,recovery=recovery,new_recovery=future,net_loss=loss,closing=b)
        rows.append(dict(scenario=s.scenario,month=m,**{k:float(v.sum()) for k,v in cols.items()},pending_open=float(pending_open),pending_close=float(pending),principal_cash=float((sched+prepay+recovery).sum())))
        if detail:
            d=pd.DataFrame(cols); d.insert(0,'month',m);d.insert(0,'loan_id',pool.loan_id);loanrows.append(d)
    return pd.DataFrame(rows),pd.concat(loanrows,ignore_index=True) if detail else None
def allocation(cash,bal,mode):
    if cash<=0 or bal.sum()<=0:return np.zeros(4)
    if mode=='pro-rata':return bal*min(cash/bal.sum(),1)
    out=np.zeros(4)
    for j in range(4): out[j]=min(cash,bal[j]);cash-=out[j]
    return out
def irr(cf):
    if not (cf[0]<0 and np.any(cf[1:]>0)):return np.nan
    t=np.arange(len(cf)); fn=lambda x:np.dot(cf,(1+x)**(-t))
    try:return (1+brentq(fn,-.95,5))**12-1
    except ValueError:return np.nan
def waterfall(a,s):
    bal=init.copy(); reserve=reserve0*s.reserve_scale; arrears=np.zeros(3); fee_ar=0; rows=[]; detail=[]
    for r in a.itertuples():
        op=bal.copy(); rs=reserve; prior_ar=arrears.copy(); fee_prior=fee_ar
        # collateral value inclusive of current principal receipts; recoverable defaults carry at assumed recovery
        collateral=r.closing+r.pending_close+r.principal_cash
        deficiency=max(0,op.sum()-collateral); wd=np.zeros(4)
        for j in range(3,-1,-1):wd[j]=min(deficiency,bal[j]);bal[j]-=wd[j];deficiency-=wd[j]
        coupons=bal[:3]*cp[:3]/12; due=coupons+arrears
        fee_due=r.opening*s.fee_rate/12+fee_ar
        # reserve only used to cover fees and contractual interest; no principal credit support
        draw=min(reserve,max(0,fee_due+due.sum()-r.interest));reserve-=draw
        money=r.interest+draw; fee=min(fee_due,money);fee_ar=fee_due-fee;money-=fee
        paid=np.zeros(3)
        for j in range(3):paid[j]=min(money,due[j]);money-=paid[j]
        arrears=due-paid
        debt=bal[:3].sum(); oc=collateral/debt if debt>1e-9 else np.nan
        ic=max(0,r.interest-fee_due)/due.sum() if due.sum()>1e-9 else np.nan
        trigger=bool((np.isfinite(oc) and oc<s.oc_trigger) or (np.isfinite(ic) and ic<s.ic_trigger))
        target=reserve0*s.reserve_scale if r.closing+r.pending_close>1e-9 else 0
        refill=min(money,max(0,target-reserve));reserve+=refill;money-=refill
        divert=min(money,bal.sum()) if trigger else 0;money-=divert
        prin=allocation(r.principal_cash+divert,bal,'sequential' if trigger else s.repayment_mode);bal-=prin
        excess=max(0,r.principal_cash+divert-prin.sum());release=reserve if target==0 else 0;reserve-=release
        equity=money+excess+release
        cash_error=r.interest+r.principal_cash+rs-fee-paid.sum()-prin.sum()-equity-reserve
        rows.append(dict(scenario=s.scenario,month=r.month,opening_reserve=rs,fee_due=fee_due,fee_paid=fee,fee_shortfall=fee_ar,interest_collected=r.interest,principal_cash=r.principal_cash,reserve_draw=draw,reserve_refill=refill,reserve_release=release,closing_reserve=reserve,oc_ratio=oc,ic_ratio=ic,oc_breach=int(np.isfinite(oc) and oc<s.oc_trigger),ic_breach=int(np.isfinite(ic) and ic<s.ic_trigger),trigger=int(trigger),interest_due=due.sum(),interest_paid=paid.sum(),interest_shortfall=arrears.sum(),excess_spread=money+divert+refill,diverted=divert,principal_paid=prin.sum(),write_down=wd.sum(),equity_residual=equity,closing_notes=bal.sum(),collateral=collateral,cash_error=cash_error,note_error=op.sum()-wd.sum()-prin.sum()-bal.sum()))
        for j,tranche in enumerate(names):
            detail.append(dict(scenario=s.scenario,month=r.month,tranche=tranche,opening=op[j],write_down=wd[j],coupon_due=coupons[j] if j<3 else 0,interest_due=due[j] if j<3 else 0,interest_paid=paid[j] if j<3 else 0,interest_shortfall=arrears[j] if j<3 else 0,principal_paid=prin[j],residual=equity if j==3 else 0,closing=bal[j],cash_distribution=prin[j]+(paid[j] if j<3 else equity)))
    return pd.DataFrame(rows),pd.DataFrame(detail)
def assumptions(name='Base', overrides=None):
    z=sc[sc.scenario==name]
    if z.empty:raise ValueError('unknown scenario')
    d=z.iloc[0].to_dict();d['fee_rate']=.005
    for k,v in (overrides or {}).items():
        if k not in d or k=='scenario':raise ValueError('unknown assumption '+k)
        d[k]=v
    for k in ['pd_mult','recovery_mult','cpr_mult','reserve_scale','oc_trigger','ic_trigger','sector_pd_mult','fee_rate','correlation','rate_shift']:
        d[k]=float(d[k])
        if not np.isfinite(d[k]) or (k!='rate_shift' and d[k]<0):raise ValueError('invalid '+k)
    if d['correlation']>1 or d['repayment_mode'] not in ['sequential','pro-rata']:raise ValueError('invalid correlation or repayment mode')
    if d['sector'] not in ['ALL',*pool.sector.unique(),*pool.loan_type.unique()]:raise ValueError('invalid sector')
    return SimpleNamespace(**d)
def valuation(t,w,s,discount=None):
    rows=[]
    for j,name in enumerate(names):
        q=t[t.tranche==name];cf=q.cash_distribution.to_numpy();investment=init[j]+(.03*B+reserve0*s.reserve_scale if j==3 else 0)
        dr=float((discount or {}).get(name,tr.discount_rate.iloc[j]))
        if not np.isfinite(dr) or dr<=-.99:raise ValueError('invalid discount rate')
        pv=lambda r:np.dot(cf,(1+r)**(-q.month.to_numpy()/12))
        paid=q.principal_paid.sum()
        rows.append(dict(tranche=name,principal=init[j],initial_investment=investment,interest=q.interest_paid.sum(),principal_paid=paid,write_down=q.write_down.sum(),terminal_balance=q.closing.iloc[-1],residual=q.residual.sum(),wal_months_paid_only=np.dot(q.month,q.principal_paid)/paid if paid>0 else np.nan,annual_effective_irr=irr(np.r_[-investment,cf]),discount_rate=dr,pv=pv(dr),pv_up_100bp=pv(dr+.01),pv_down_100bp=pv(dr-.01),trigger_months=int(w.trigger.sum())))
    return pd.DataFrame(rows)
def deal(s,detail=False,discount=None):
    a,l=asset_schedule(s,detail);w,t=waterfall(a,s);v=valuation(t,w,s,discount)
    summary=dict(scenario=s.scenario,pool_net_loss=a.net_loss.sum(),principal_collections=a.principal_cash.sum(),interest_collections=a.interest.sum(),fees=w.fee_paid.sum(),total_write_down=w.write_down.sum(),trigger_months=int(w.trigger.sum()),max_cash_error=w.cash_error.abs().max(),max_note_error=w.note_error.abs().max(),asset_recon=B-a.principal_cash.sum()-a.net_loss.sum()-a.closing.iloc[-1]-a.pending_close.iloc[-1])
    return a,w,t,v,summary,l
@lru_cache
def baseline(name='Base'):return deal(assumptions(name),name=='Base')
def risk(s,paths=20000,seed=52052):
    paths=int(paths);seed=int(seed)
    if not 1000<=paths<=50000 or seed<0:raise ValueError('paths must be 1000–50000 and nonnegative seed')
    pdv,rec,_,_=parameters(s);rng=np.random.default_rng(seed)
    sys=rng.standard_normal((paths,1));idio=rng.standard_normal((paths,len(borrowers)))
    latent=np.sqrt(s.correlation)*sys+np.sqrt(1-s.correlation)*idio
    loss=(latent[:,bi]<ndtri(pdv))@(pool.principal_inr_m.to_numpy()*(1-rec))
    tail=max(1,int(paths*.01))
    rows=[]
    for j,name in enumerate(names):
        z=np.clip(loss-B*attach[j],0,init[j]);rows.append(dict(tranche=name,expected_loss=z.mean(),impairment_probability=np.mean(z>1e-9),detachment_probability=np.mean(z>=init[j]-1e-9),var99=np.quantile(z,.99,method='higher'),es99=np.sort(z)[-tail:].mean(),mean_loss_se=z.std(ddof=1)/np.sqrt(paths)))
    counts,edges=np.histogram(loss,bins=40)
    return dict(paths=paths,seed=seed,correlation=s.correlation,analytic=np.dot(pool.principal_inr_m,pdv*(1-rec)),mean=loss.mean(),se=loss.std(ddof=1)/np.sqrt(paths),var99=np.quantile(loss,.99,method='higher'),es99=np.sort(loss)[-tail:].mean(),zero_mass=np.mean(loss<=1e-9),tranches=rows,counts=counts,edges=edges)
def records(d):return d.to_dict('records')
def result(s,discount=None):
    a,w,t,v,summary,_=deal(s,discount=discount)
    return dict(assets=records(a),waterfall=records(w),tranches=records(t),valuation=records(v),summary=summary)
