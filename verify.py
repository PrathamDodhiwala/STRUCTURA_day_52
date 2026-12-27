"""Independent saved-file checks, not application certification."""
from pathlib import Path
import pandas as pd,numpy as np,json
from openpyxl import load_workbook
P=Path(__file__).parent
def d(s):return pd.read_csv(P/(s+'.csv'))
m=json.loads((P/'metrics.json').read_text());pool=d('loan_pool');a=d('monthly_cashflows');w=d('waterfall_schedules');t=d('tranche_cashflows');v=d('expected_tranche_valuation');ris=d('expected_tranche_risk');l=d('loan_monthly_cashflows');sc=d('stress_scenarios');tc=d('validation_cases')
checks=[]
def check(name,value,condition=True):
 assert condition,name
 checks.append((name,value))
for f in sorted(P.rglob('*.csv')):
 z=pd.read_csv(f);check(f'CSV {f.relative_to(P)}',f'{len(z)} rows × {len(z.columns)} columns; parsed',not z.columns.duplicated().any())
for data,key in [(pool,['loan_id']),(a,['scenario','month']),(w,['scenario','month']),(t,['scenario','month','tranche']),(l,['loan_id','month']),(v,['scenario','tranche']),(ris,['scenario','tranche']),(tc,['test_id']),(sc,['scenario'])]:
 check('Unique keys '+','.join(key),len(data),not data.duplicated(key).any())
def error(name,vals,tol=1e-8):
 err=float(np.max(np.abs(vals)));check(name,err,err<tol)
error('Asset rollforward saved CSV',a.opening-a.scheduled-a.defaults-a.prepayments-a.closing)
error('Recovery rollforward saved CSV',a.pending_open+a.new_recovery-a.recovery-a.pending_close)
error('Cash rollforward saved CSV',w.interest_collected+w.principal_cash+w.opening_reserve-w.fee_paid-w.interest_paid-w.principal_paid-w.equity_residual-w.closing_reserve)
error('Tranche rollforward saved CSV',t.opening-t.write_down-t.principal_paid-t.closing)
error('Lifetime tranche rollforward',v.principal-v.principal_paid-v.write_down-v.terminal_balance)
for k in ['opening','scheduled','defaults','prepayments','interest','recovery','new_recovery','net_loss','closing']:
 error('Loan detail aggregate '+k,l.groupby('month')[k].sum().to_numpy()-a[a.scenario=='Base'][k].to_numpy())
check('Application test fields pending',len(tc),tc.application_actual.isna().all() and tc.application_pass_fail.isna().all())
loss=d('monte_carlo_pool_losses').loss_inr_m.to_numpy(); analytic=(pool.principal_inr_m*pool.annual_pd*pool.lgd).sum(); se=loss.std(ddof=1)/np.sqrt(len(loss)); z=(loss.mean()-analytic)/se
check('Baseline MC mean vs analytical, z-score',z,abs(z)<4)
for r in ris[ris.scenario=='Base'].itertuples():
 tr=d('tranche_structure').set_index('tranche').loc[r.tranche]; x=np.clip(loss-m['pool_inr_m']*tr.attachment,0,tr.principal_inr_m)
 error('MC tranche mean '+r.tranche,x.mean()-r.expected_loss)
 error('MC tranche ES '+r.tranche,np.sort(x)[-200:].mean()-r.es99)
for f in ['financial_model','financial_validation','data_dictionary']:
 book=load_workbook(P/(f+'.xlsx'),read_only=True,data_only=True)
 formula=load_workbook(P/(f+'.xlsx'),read_only=True,data_only=False)
 nform=sum(c.data_type=='f' for s in formula for row in s.iter_rows() for c in row)
 errors=[(s.title,c.coordinate,c.value) for s in book for row in s.iter_rows() for c in row if c.data_type=='e']
 check(f'{f} sheets/formulas',f'{len(book.sheetnames)} / {nform}',not errors)
 if f=='financial_model':
  base=v[v.scenario=='Base'];s=book['Tranche Summary']
  for j,r in enumerate(base.itertuples(),6):
   for c,key in [('C','principal'),('D','interest'),('E','principal_paid'),('F','write_down'),('G','terminal_balance'),('H','pv'),('I','annual_effective_irr'),('J','wal_months_paid_only')]:
    error('Excel vs CSV '+r.tranche+' '+key,s[f'{c}{j}'].value-getattr(r,key),2e-8)
  for name,cols in [('Cash Audit',['C','D','E']),('Pool Audit',['C','D'])]:
   for c in cols:error('Excel '+name+' '+c,[book[name][f'{c}{r}'].value for r in range(6,72)])
 book.close();formula.close()
(P/'verification.md').write_text('# Verification — reference generation and saved files\n\nPerformed by verify.py; application tests are deliberately pending. Numeric discrepancies expressed in INR M unless identified otherwise.\n\n'+'\n'.join(f'- {name}: {value}' for name,value in checks)+'\n\nExcel base model recalculated in Artifact Tool and reprised with fee changed from 0.5% to 1% then restored. Base tranche outputs match CSV references. Excel native desktop recalculation not executed. Spreadsheet previews inspected; Word BRD rendered. Monte Carlo model is one-year static, not a stochastic monthly waterfall. Early amortisation is reversible monthly. Invalid input fixtures require app-side validation.\n')
print('Verified',len(checks),'checks; baseline z',z)
