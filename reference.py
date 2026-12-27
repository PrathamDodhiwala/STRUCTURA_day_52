"""Day 52 STRUCTURA. Run: python reference.py --source ../CREDIX (or use bundled source extracts)."""
from pathlib import Path
import argparse, json, numpy as np, pandas as pd
from scipy.special import ndtri
from scipy.optimize import brentq
P=Path(__file__).resolve().parent
ap=argparse.ArgumentParser(); ap.add_argument('--source',type=Path,default=P/'source'); args=ap.parse_args()
def read(n): return pd.read_csv(args.source/(n+'.csv'))
def save(n,x):
    d=x if isinstance(x,pd.DataFrame) else pd.DataFrame(x)
    d.to_csv(P/(n+'.csv'),index=False,float_format='%.12g'); return d
rng=np.random.default_rng(52026)
f=read('credit_facilities').merge(read('borrower_master'),on='borrower_id',validate='many_to_one').merge(read('expected_pd_results')[['borrower_id','pit_pd']],on='borrower_id',validate='many_to_one').merge(read('expected_lgd_results')[['facility_id','lgd','collateral_inr_m']],on='facility_id',validate='one_to_one')
f=f[(f.known_credit_impaired==0)&f.facility_type.isin(['SME loan','Retail loan','Corporate loan'])].sample(n=300,random_state=52026).sort_values('facility_id').reset_index(drop=True)
pool=pd.DataFrame(dict(loan_id=['L%04d'%i for i in range(1,len(f)+1)],facility_id=f.facility_id,borrower_id=f.borrower_id,loan_type=f.facility_type,sector=f.sector,rating=f.rating,region=rng.choice(['West','North','South','East','Central'],len(f)),principal_inr_m=f.outstanding_inr_m,annual_effective_rate=f.eir,maturity_months=f.maturity_years*12,annual_pd=f.pit_pd,lgd=f.lgd,recovery_rate=1-f.lgd,annual_cpr=np.where(f.facility_type=='Retail loan',.10,.06),floating=(rng.random(len(f))<.45).astype(int),secured=f.secured,collateral_id=f.collateral_id,collateral_inr_m=f.collateral_inr_m,source='CREDIX synthetic; geography/CPR/floating hypothetical'))
assert pool.loan_id.is_unique and pool.facility_id.is_unique and pool.annual_pd.between(0,1).all() and pool.lgd.between(0,1).all()
save('loan_pool',pool)
B=pool.principal_inr_m.sum(); H=int(pool.maturity_months.max()+6); names=['Senior','Mezzanine','Junior','Equity']; fractions=np.array([.65,.15,.10,.07]); cp=np.array([.06,.08,.10,0]); init=B*fractions; attach=np.array([.35,.20,.10,.03]); detach=attach+fractions; reserve0=.01*B
tr=save('tranche_structure',dict(tranche=names,priority=[1,2,3,4],principal_inr_m=init,annual_coupon=cp,attachment=attach,detachment=detach,subordination=attach-.03,initial_credit_enhancement=attach,discount_rate=[.075,.10,.14,.20],initial_investment_inr_m=init+np.array([0,0,0,.04*B])))
# stress multipliers apply directly to annual default probability, recovery and CPR, capped 0..1
sc=[]
def S(name,pd_mult=1,rec_mult=1,cpr_mult=1,rate_shift=0,correlation=.18,reserve_scale=1,oc=1.06,ic=1.15,sector='ALL',sector_pd_mult=1,mode='sequential'):
    sc.append(dict(scenario=name,pd_mult=pd_mult,recovery_mult=rec_mult,cpr_mult=cpr_mult,rate_shift=rate_shift,correlation=correlation,reserve_scale=reserve_scale,oc_trigger=oc,ic_trigger=ic,sector=sector,sector_pd_mult=sector_pd_mult,repayment_mode=mode))
S('Base'); S('Recession',1.6,.85,.8); S('Severe recession',2.8,.65,.55); S('Rates up',rate_shift=.025); S('Rates down',rate_shift=-.025); S('Default surge',2); S('Low recovery',rec_mult=.5); S('Rapid prepay',cpr_mult=3); S('Slow prepay',cpr_mult=.2); S('Property deterioration',sector='Real estate',sector_pd_mult=3); S('Corporate deterioration',sector='Corporate loan',sector_pd_mult=2.5); S('Correlation surge',correlation=.45); S('Reserve depletion',reserve_scale=0); S('OC IC trigger breach',oc=1.4,ic=2.5); S('Combined adverse',3,.5,.4,-.02,.45,0,1.15,1.4); S('Pro rata',mode='pro-rata'); S('No defaults',pd_mult=0); S('No prepayment',cpr_mult=0)
sc=save('stress_scenarios',sc)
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
        fee_due=r.opening*.005/12+fee_ar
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
A=[];W=[];T=[];V=[];MC=[];D=[]
# common random numbers; one factor at borrower level, loss aggregate conditional default on original exposure
borrowers,bi=np.unique(pool.borrower_id,return_inverse=True); n=20000; rr=np.random.default_rng(52052); sys=rr.standard_normal((n,1)); idio=rr.standard_normal((n,len(borrowers)))
for s in sc.itertuples():
    a,l=asset_schedule(s,s.scenario=='Base'); w,t=waterfall(a,s);A.append(a);W.append(w);T.append(t)
    if l is not None:save('loan_monthly_cashflows',l)
    pdv,rec,_,_=parameters(s)
    # shared borrower uniform; scenario-specific facility thresholds allow sector effects only if borrower homogeneous
    latent=np.sqrt(s.correlation)*sys+np.sqrt(1-s.correlation)*idio
    losses=(latent[:,bi]<ndtri(pdv))@(pool.principal_inr_m.to_numpy()*(1-rec))
    if s.scenario=='Base':save('monte_carlo_pool_losses',dict(path_id=np.arange(1,n+1),loss_inr_m=losses))
    for j,name in enumerate(names):
        q=t[t.tranche==name]; cf=q.cash_distribution.to_numpy(); investment=init[j]+(.03*B+reserve0*s.reserve_scale if j==3 else 0); initial=-investment
        loss=np.clip(losses-B*attach[j],0,init[j]); var=np.quantile(loss,.99,method='higher'); es=np.sort(loss)[-int(n*.01):].mean()
        MC.append(dict(scenario=s.scenario,tranche=name,paths=n,seed=52052,correlation=s.correlation,pool_expected_loss_analytic=np.dot(pool.principal_inr_m,pdv*(1-rec)),pool_mean_loss=losses.mean(),expected_loss=loss.mean(),impairment_probability=np.mean(loss>1e-9),detachment_probability=np.mean(loss>=init[j]-1e-9),var99=var,es99=es,mean_loss_se=loss.std(ddof=1)/np.sqrt(n)))
        pv=lambda dr:np.dot(cf,(1+dr)**(-q.month.to_numpy()/12))
        dr=tr.discount_rate.iloc[j]
        V.append(dict(scenario=s.scenario,tranche=name,initial_investment=investment,principal=init[j],interest=q.interest_paid.sum(),principal_paid=q.principal_paid.sum(),write_down=q.write_down.sum(),terminal_balance=q.closing.iloc[-1],terminal_interest_shortfall=q.interest_shortfall.iloc[-1],residual=q.residual.sum(),wal_months_paid_only=np.dot(q.month,q.principal_paid)/q.principal_paid.sum() if q.principal_paid.sum()>0 else np.nan,annual_effective_irr=irr(np.r_[initial,cf]),discount_rate=dr,pv=pv(dr),pv_up_100bp=pv(dr+.01),pv_down_100bp=pv(dr-.01),trigger_months=int(w.trigger.sum())))
    D.append(dict(scenario=s.scenario,pool_net_loss=a.net_loss.sum(),principal_collections=a.principal_cash.sum(),interest_collections=a.interest.sum(),fees=w.fee_paid.sum(),terminal_fee_shortfall=w.fee_shortfall.iloc[-1],total_write_down=w.write_down.sum(),trigger_months=w.trigger.sum(),max_cash_error=w.cash_error.abs().max(),max_note_error=w.note_error.abs().max(),asset_recon=B-a.principal_cash.sum()-a.net_loss.sum()-a.closing.iloc[-1]-a.pending_close.iloc[-1]))
A=save('monthly_cashflows',pd.concat(A));W=save('waterfall_schedules',pd.concat(W));T=save('tranche_cashflows',pd.concat(T));V=save('expected_tranche_valuation',V);MC=save('expected_tranche_risk',MC);D=save('stress_summary',D)
save('credit_enhancement',W[['scenario','month','oc_ratio','ic_ratio','oc_breach','ic_breach','trigger','opening_reserve','reserve_draw','reserve_refill','reserve_release','closing_reserve','diverted','excess_spread']])
c=[]
for field in ['borrower_id','sector','region','rating','loan_type']:
    g=pool.groupby(field).principal_inr_m.sum()
    for key,val in g.items():c.append(dict(dimension=field,category=key,principal_inr_m=val,weight=val/B,hhi_contribution=(val/B)**2))
save('concentration',c)
# Tests with application actual/status blank. Independent algebraic and cross-table identities plus explicit examples.
tests=[]
def test(group,inputs,formula,expected,tol=1e-8,error=''):
    tests.append(dict(test_id=f'ST{len(tests)+1:04}',category=group,inputs=json.dumps(inputs,default=str),formula=formula,expected=expected,tolerance=tol,expected_error=error,application_actual='',application_pass_fail=''))
for x in [0,.01,.03,.06,.12,.25,.5,.9,1]:
    test('annual monthly',{'annual':x},'1-(1-annual)^(1/12)',monthly(x),1e-12)
    test('monthly annual',{'monthly':float(monthly(x))},'1-(1-monthly)^12',x,1e-12)
for x in [-.01,1.01]:test('invalid rate',{'annual':x},'require 0<=rate<=1','',0,'ValueError')
for z in [0,.02,.03,.05,.1,.2,.35,.5,1]:
    for j,name in enumerate(names):test('static tranche loss',{'pool':100,'loss':100*z,'attachment':attach[j],'detachment':detach[j]},'min(notional,max(0,loss-attachment*pool))',min(100*fractions[j],max(0,100*(z-attach[j]))))
for r in A.itertuples():
    if r.scenario=='Base' or r.month in [1,6,12,24,36,60,66]:
        test('asset rollforward',{'scenario':r.scenario,'month':r.month,'opening':r.opening,'scheduled':r.scheduled,'defaults':r.defaults,'prepayments':r.prepayments},'opening-scheduled-defaults-prepayments',r.closing)
        test('recovery queue',{'scenario':r.scenario,'month':r.month,'pending_open':r.pending_open,'new_recovery':r.new_recovery,'recovery':r.recovery},'pending_open+new_recovery-recovery',r.pending_close)
for r in W.itertuples():
    if r.scenario=='Base' or r.month in [1,12,24,36,60,66]:
        test('cash conservation',{'scenario':r.scenario,'month':r.month,'interest':r.interest_collected,'principal':r.principal_cash,'opening_reserve':r.opening_reserve,'fee':r.fee_paid,'coupon':r.interest_paid,'principal_paid':r.principal_paid,'equity':r.equity_residual,'closing_reserve':r.closing_reserve},'interest+principal+opening_reserve-fee-coupon-principal_paid-equity-closing_reserve',0)
for r in T[T.scenario=='Base'].itertuples():
    test('tranche rollforward',{'month':r.month,'tranche':r.tranche,'opening':r.opening,'write_down':r.write_down,'principal_paid':r.principal_paid},'opening-write_down-principal_paid',r.closing)
for r in V.itertuples():
    test('lifetime tranche reconciliation',{'scenario':r.scenario,'tranche':r.tranche,'initial':r.principal,'write_down':r.write_down,'paid':r.principal_paid},'initial-write_down-paid',r.terminal_balance)
for name,val in [('negative principal',-1),('zero maturity',0),('invalid correlation',1.1),('invalid LGD',-0.1)]:
    test('invalid input',{name:val},'reject input before computation','',0,'HTTP 422 / ValueError')
save('validation_cases',tests)
assert D.max_cash_error.max()<1e-8 and D.max_note_error.max()<1e-8 and D.asset_recon.abs().max()<1e-8
assert (T[['closing','principal_paid','write_down']]>=-1e-8).all().all()
assert np.max(np.abs(V.principal-V.principal_paid-V.write_down-V.terminal_balance))<1e-8
metrics=dict(pool_inr_m=B,loans=len(pool),borrowers=len(borrowers),horizon=H,scenarios=len(sc),validation=len(tests),cash_max=float(D.max_cash_error.max()),note_max=float(D.max_note_error.max()),asset_max=float(D.asset_recon.abs().max()))
(P/'metrics.json').write_text(json.dumps(metrics,indent=2));print(metrics);print(V[V.scenario.isin(['Base','Combined adverse'])].to_string(index=False));print(MC[MC.scenario.isin(['Base','Combined adverse','Correlation surge'])].to_string(index=False))
