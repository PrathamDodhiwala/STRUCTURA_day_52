from pathlib import Path
import pandas as pd,numpy as np,json
P=Path(__file__).parent
def df(s):return pd.read_csv(P/(s+'.csv'))
def clean(x):
 if pd.isna(x):return None
 if hasattr(x,'item'):return x.item()
 return x
def table(d):return [list(d.columns)]+[[clean(x) for x in r] for r in d.itertuples(index=False,name=None)]
def col(i):
 s='';i+=2
 while i:s=chr(65+(i-1)%26)+s;i=(i-1)//26
 return s
def ref(headers,h,r):return col(headers.index(h))+str(r)
def base(s):return df(s).query("scenario == 'Base'").drop(columns='scenario')
M=json.loads((P/'metrics.json').read_text()); B=M['pool_inr_m']; H=M['horizon']
tabs={}
tabs['Summary']=[['Measure','Value','Basis'],['Pool principal (INR M)',"=SUM('Loan Pool'!F6:F305)",'Original principal'],['Facility count','=COUNTA(\'Loan Pool\'!B6:B305)','Selected CREDIX facilities'],['Borrowers',M['borrowers'],'Reference count'],['Base net pool loss','=SUM(\'Pool Schedule\'!I6:I71)','Python expected cash flow snapshot'],['Senior write-down', "='Tranche Summary'!F6",'Live waterfall'],['Equity write-down',"='Tranche Summary'!F9",'Live waterfall'],['Cash residual max',"=MAX('Cash Audit'!D6:D71)",'Absolute INR M'],['Scenario count',M['scenarios'],'Reference runs'],['Monte Carlo paths',20000,'One-year static model'],['Validation cases',M['validation'],'App results pending']]
tabs['Assumptions']=[['Driver','Value','Convention'],['Servicing rate',.005,'Annual nominal, opening asset balance'],['Reserve fraction',.01,'Sponsor funded, target; released at winddown'],['OC trigger',1.06,'Collateral / debt'],['IC trigger',1.15,'Net asset interest / due'],['Repayment mode','sequential','sequential or pro-rata'],['Recovery delay',6,'Months; source snapshot fixed'],['Base CPR retail',.10,'Annual effective probability'],['Base CPR other',.06,'Annual effective probability'],['Correlation',.18,'Monte Carlo snapshot only']]
p=df('loan_pool'); # make principal column F
p=p[['loan_id','facility_id','borrower_id','loan_type','principal_inr_m']+[x for x in p.columns if x not in ['loan_id','facility_id','borrower_id','loan_type','principal_inr_m']]]
tabs['Loan Pool']=table(p)
tr=df('tranche_structure'); ts=[['Tranche','Fraction','Coupon','Principal','Attachment','Detachment','Discount rate','Investment']]
for j,r in enumerate(tr.itertuples(),6):
 ts.append([r.tranche,r.principal_inr_m/B,r.annual_coupon,f"=C{j}*Summary!C6",r.attachment,r.detachment,r.discount_rate,f"=E{j}" if j<9 else f"=E{j}+Summary!C6*(1-SUM(C6:C9)+Assumptions!C7)"])
tabs['Tranche Inputs']=ts
a=base('monthly_cashflows'); tabs['Pool Schedule']=table(a)
# formula model: input columns source links; opening balances and prior arrears -> all waterfall
headers=['Month','Asset opening','Asset closing','Pending recovery','Principal cash','Interest cash','Collateral','Reserve opening','Fee arrears open','Fee due','Fee paid','Fee arrears close','Senior open','Mezz open','Junior open','Equity open','Deficiency','Equity WD','Junior WD','Mezz WD','Senior WD','Senior post WD','Mezz post WD','Junior post WD','Equity post WD','Senior arrears open','Mezz arrears open','Junior arrears open','Senior due','Mezz due','Junior due','Reserve draw','Available interest','Senior paid','Mezz paid','Junior paid','Senior arrears close','Mezz arrears close','Junior arrears close','OC','IC','Trigger','Reserve target','Refill','Excess after refill','Divert','Principal available','Senior principal','Mezz principal','Junior principal','Equity principal','Senior close','Mezz close','Junior close','Equity close','Reserve release','Reserve close','Equity residual','Cash error','Note error']
rows=[headers]
ah=list(a.columns)
for i in range(H):
 r=i+6; prev=r-1; x=lambda key:ref(headers,key,r); old=lambda key:ref(headers,key,prev); ar=lambda key:"'Pool Schedule'!"+ref(ah,key,r)
 q={}
 def put(k,v):q[k]='='+v
 for k,h in [('Month','month'),('Asset opening','opening'),('Asset closing','closing'),('Pending recovery','pending_close'),('Principal cash','principal_cash'),('Interest cash','interest')]:put(k,ar(h))
 put('Collateral',f"{x('Asset closing')}+{x('Pending recovery')}+{x('Principal cash')}")
 put('Reserve opening','Summary!C6*Assumptions!C7' if i==0 else old('Reserve close'));put('Fee arrears open','0' if i==0 else old('Fee arrears close'))
 put('Fee due',f"{x('Asset opening')}*Assumptions!C6/12+{x('Fee arrears open')}")
 for j,t in enumerate(['Senior','Mezz','Junior','Equity']):
  put(t+' open',f"'Tranche Inputs'!E{j+6}" if i==0 else old(t+' close'))
 put('Deficiency',f"MAX(0,SUM({x('Senior open')}:{x('Equity open')})-{x('Collateral')})")
 preceding=[]
 for t in ['Equity','Junior','Mezz','Senior']:
  put(t+' WD',f"MIN({x(t+' open')},MAX(0,{x('Deficiency')}"+''.join('-'+x(k+' WD') for k in preceding)+'))');preceding.append(t)
  put(t+' post WD',f"{x(t+' open')}-{x(t+' WD')}")
 for j,t in enumerate(['Senior','Mezz','Junior']):
  put(t+' arrears open','0' if i==0 else old(t+' arrears close'));put(t+' due',f"{x(t+' post WD')}*'Tranche Inputs'!D{j+6}/12+{x(t+' arrears open')}")
 due=f"SUM({x('Senior due')}:{x('Junior due')})"
 put('Reserve draw',f"MIN({x('Reserve opening')},MAX(0,{x('Fee due')}+{due}-{x('Interest cash')}))")
 put('Available interest',f"{x('Interest cash')}+{x('Reserve draw')}")
 put('Fee paid',f"MIN({x('Fee due')},{x('Available interest')})");put('Fee arrears close',f"{x('Fee due')}-{x('Fee paid')}")
 pre=[]
 for t in ['Senior','Mezz','Junior']:
  put(t+' paid',f"MIN({x(t+' due')},MAX(0,{x('Available interest')}-{x('Fee paid')}"+''.join('-'+x(k+' paid') for k in pre)+'))');pre.append(t)
  put(t+' arrears close',f"{x(t+' due')}-{x(t+' paid')}")
 debt=f"SUM({x('Senior post WD')}:{x('Junior post WD')})"; tot=f"SUM({x('Senior post WD')}:{x('Equity post WD')})"
 put('OC',f'IF({debt}>0.000000001,{x("Collateral")}/{debt},"n.a.")')
 put('IC',f'IF({due}>0.000000001,MAX(0,{x("Interest cash")}-{x("Fee due")})/{due},"n.a.")')
 put('Trigger',f'IF(OR(AND({debt}>0.000000001,{x("OC")}<Assumptions!C8),AND({due}>0.000000001,{x("IC")}<Assumptions!C9)),1,0)')
 put('Reserve target',f"IF({x('Asset closing')}+{x('Pending recovery')}>0.000000001,Summary!C6*Assumptions!C7,0)")
 left=f"MAX(0,{x('Available interest')}-{x('Fee paid')}-SUM({x('Senior paid')}:{x('Junior paid')}))"
 put('Refill',f"MIN({left},MAX(0,{x('Reserve target')}-{x('Reserve opening')}+{x('Reserve draw')}))")
 put('Excess after refill',f"{left}-{x('Refill')}")
 put('Divert',f"IF({x('Trigger')}=1,MIN({x('Excess after refill')},{tot}),0)")
 put('Principal available',f"{x('Principal cash')}+{x('Divert')}")
 pre=[]
 for t in ['Senior','Mezz','Junior','Equity']:
  put(t+' principal',f"IF(AND({x('Trigger')}=0,Assumptions!C10=\"pro-rata\"),IF({tot}>0,{x(t+' post WD')}*MIN(1,{x('Principal available')}/{tot}),0),MIN({x(t+' post WD')},MAX(0,{x('Principal available')}"+''.join('-'+x(k+' principal') for k in pre)+')))');pre.append(t)
  put(t+' close',f"{x(t+' post WD')}-{x(t+' principal')}")
 paid=f"SUM({x('Senior principal')}:{x('Equity principal')})"
 put('Reserve release',f"IF({x('Reserve target')}=0,{x('Reserve opening')}-{x('Reserve draw')}+{x('Refill')},0)")
 put('Reserve close',f"{x('Reserve opening')}-{x('Reserve draw')}+{x('Refill')}-{x('Reserve release')}")
 put('Equity residual',f"{x('Excess after refill')}-{x('Divert')}+MAX(0,{x('Principal available')}-{paid})+{x('Reserve release')}")
 put('Cash error',f"{x('Interest cash')}+{x('Principal cash')}+{x('Reserve opening')}-{x('Fee paid')}-SUM({x('Senior paid')}:{x('Junior paid')})-{paid}-{x('Equity residual')}-{x('Reserve close')}")
 put('Note error',f"SUM({x('Senior open')}:{x('Equity open')})-SUM({x('Equity WD')}:{x('Senior WD')})-{paid}-SUM({x('Senior close')}:{x('Equity close')})")
 rows.append([q[k] for k in headers])
tabs['Waterfall']=rows
def w(k,r):return "Waterfall!"+ref(headers,k,r)
last=H+5
def sumw(k):return f"SUM({w(k,6)}:{ref(headers,k,last)})"
def view(keys):return [keys]+[['='+w(k,r) for k in keys] for r in range(6,last+1)]
tabs['Interest Coverage']=view(['Month','Interest cash','Senior due','Mezz due','Junior due','Senior paid','Mezz paid','Junior paid','IC','Trigger'])
tabs['Reserve']=view(['Month','Reserve opening','Reserve draw','Refill','Reserve release','Reserve close'])
tabs['Loss Allocation']=view(['Month','Deficiency','Equity WD','Junior WD','Mezz WD','Senior WD'])
tabs['Principal Allocation']=view(['Month','Principal available','Senior principal','Mezz principal','Junior principal','Equity principal','Trigger'])
tabs['Credit Enhancement']=view(['Month','Collateral','OC','IC','Trigger','Divert','Reserve close'])
tabs['Cash Audit']=[['Month','Cash difference','Abs cash difference','Note difference']]+[['='+w('Month',r),'='+w('Cash error',r),f'=ABS(C{r})','='+w('Note error',r)] for r in range(6,last+1)]
tabs['Pool Audit']=[['Month','Principal rollforward difference','Recovery queue difference']]+[[f"='Pool Schedule'!B{r}",f"='Pool Schedule'!C{r}-'Pool Schedule'!D{r}-'Pool Schedule'!E{r}-'Pool Schedule'!F{r}-'Pool Schedule'!K{r}",f"='Pool Schedule'!L{r}+'Pool Schedule'!I{r}-'Pool Schedule'!H{r}-'Pool Schedule'!M{r}"] for r in range(6,last+1)]
# actual asset columns inspect dynamically fix
for i,r in enumerate(range(6,last+1),1):
 z=lambda k:"'Pool Schedule'!"+ref(ah,k,r)
 tabs['Pool Audit'][i]=['='+z('month'),'='+z('opening')+'-'+z('scheduled')+'-'+z('defaults')+'-'+z('prepayments')+'-'+z('closing'),'='+z('pending_open')+'+'+z('new_recovery')+'-'+z('recovery')+'-'+z('pending_close')]
tabs['Cash Distributions']=[['Month','Senior','Mezzanine','Junior','Equity']]+[[0]+[f"=-'Tranche Inputs'!I{j}" for j in range(6,10)]]
for r in range(6,last+1):
 tabs['Cash Distributions'].append(['='+w('Month',r)]+['='+w(t+' principal',r)+'+'+w(t+' paid',r) for t in ['Senior','Mezz','Junior']]+['='+w('Equity principal',r)+'+'+w('Equity residual',r)])
tabs['Tranche Summary']=[['Tranche','Principal','Interest paid','Principal paid','Write-down','Closing','PV at discount rate','Effective IRR','WAL months']]
for j,t in enumerate(['Senior','Mezz','Junior','Equity']):
 r=6+j;cf=col(j+1); principal=ref(headers,t+' principal',6);pl=ref(headers,t+' principal',last)
 tabs['Tranche Summary'].append([names if False else tr.tranche.iloc[j],f"='Tranche Inputs'!E{r}",'='+sumw(t+' paid') if j<3 else 0,'='+sumw(t+' principal'),'='+sumw(t+' WD'),'='+w(t+' close',last),f"=NPV((1+'Tranche Inputs'!H{r})^(1/12)-1,'Cash Distributions'!{cf}7:{cf}{last+1})",f"=IFERROR((1+IRR('Cash Distributions'!{cf}6:{cf}{last+1}))^12-1,\"n.a.\")",f'=IFERROR(SUMPRODUCT(Waterfall!B6:B{last},Waterfall!{principal}:{pl})/E{r},"n.a.")'])
tabs['Tranche Audit']=[['Tranche','Closing reconciliation']]+[[tr.tranche.iloc[j],f"='Tranche Summary'!C{r}-'Tranche Summary'!E{r}-'Tranche Summary'!F{r}-'Tranche Summary'!G{r}"] for j,r in enumerate(range(6,10))]
# fix Summary references
tabs['Summary'][5][1]="='Tranche Summary'!F6"; tabs['Summary'][6][1]="='Tranche Summary'!F9"
tabs['Summary'][4][1]='=SUM(\'Pool Schedule\'!'+ref(ah,'net_loss',6)+':'+ref(ah,'net_loss',last)+')'
# base asset loan example formula schedule
lp=p.iloc[0]; ex=[['Month','Opening','Scheduled','MDR','Default','SMM','Prepay','Interest','New recovery','Recovery','Closing']]
# source references by header
ph=list(p.columns)
for i in range(H):
 r=6+i; prev=r-1; src=lambda k:"'Loan Pool'!"+ref(ph,k,6)
 ex.append([i+1,'='+src('principal_inr_m') if i==0 else f'=L{prev}',f'=IF(B{r}<={src("maturity_months")},C{r}/MAX(1,{src("maturity_months")}-B{r}+1),0)',f'=1-(1-{src("annual_pd")})^(1/12)',f'=(C{r}-D{r})*E{r}',f'=1-(1-{src("annual_cpr")})^(1/12)',f'=(C{r}-D{r}-F{r})*G{r}',f'=C{r}*((1+{src("annual_effective_rate")})^(1/12)-1)',f'=F{r}*{src("recovery_rate")}',f'=J{r-6}' if i>=6 else 0,f'=MAX(0,C{r}-D{r}-F{r}-H{r})'])
tabs['Loan Example']=ex
tabs['Base Valuation Reference']=table(base('expected_tranche_valuation'))
tabs['Stress Valuations']=table(df('expected_tranche_valuation'))
tabs['Stress Summary']=table(df('stress_summary'))
tabs['Stress Assumptions']=table(df('stress_scenarios'))
tabs['Base Risk']=table(base('expected_tranche_risk'))
tabs['Risk Scenarios']=table(df('expected_tranche_risk'))
con=df('concentration')
for key,name in [('borrower_id','Name Concentration'),('sector','Sector Concentration'),('region','Region Concentration'),('rating','Rating Concentration'),('loan_type','Loan Type Concentration')]:
 tabs[name]=table(con.query('dimension == @key').drop(columns='dimension'))
tabs['Rate Conversions']=[['Annual CPR or CDR','Monthly SMM or MDR','Annual recovered']]+[[v,f'=1-(1-B{r})^(1/12)',f'=1-(1-C{r})^12'] for r,v in enumerate([0,.01,.03,.06,.10,.20,.50,.75,1],6)]
tabs['Static Loss Lab']=[['Pool loss fraction','Pool loss INR M','Senior loss','Mezz loss','Junior loss','Equity loss']]
for r,v in enumerate([0,.02,.03,.05,.1,.2,.35,.5,1],6):
 tabs['Static Loss Lab'].append([v,f'=B{r}*Summary!C6']+[f"=MIN('Tranche Inputs'!E{j},MAX(0,C{r}-Summary!C6*'Tranche Inputs'!F{j}))" for j in range(6,10)])
tabs['Base Tranche Reference']=table(base('tranche_cashflows'))
tabs['Base Waterfall Reference']=table(base('waterfall_schedules'))
tabs['Accounting Examples']=[['Example (INR M)','Debit','Credit','Amount'],['Full derecognition simple sale','Cash','Loans',100],['Secured funding if risks retained','Cash','Borrowing liability',100],['SPV issues notes','Cash','Notes liability',97],['SPV purchase','Loan assets','Cash',100],['Service fee earned','Cash','Servicing revenue',.5],['Illustrative impairment','Impairment expense','Loss allowance',2]]
tabs['Research Sources']=[['Source','Location'],['IFRS 9','https://www.ifrs.org/issued-standards/list-of-standards/ifrs-9-financial-instruments/'],['Ind AS 109','https://www.mca.gov.in/Ministry/pdf/9IndAS109_2017.pdf'],['Ind AS 110','https://www.mca.gov.in/Ministry/pdf/IndAS110_2020_10112020.pdf'],['BIS tranche risk','https://www.bis.org/publications/securitisations-tranching-concentrates-uncertainty'],['RBI research context','https://www.rbi.org.in/Scripts/NotificationUser.aspx?Id=12165']]
tabs['START.HERE']=[['Area','Refresh guidance'],['Live waterfall','Edit servicing, reserve, OC/IC thresholds and repayment mode on Assumptions. Tranche coupons and discount rates editable.'],['Snapshot asset inputs','Pool Schedule is Python base output; changed loan inputs require rerunning reference.py and rebuilding workbook.'],['Stress and Monte Carlo','Reference snapshots; rerun Python to refresh. Not app testing.'],['Loan Example','Formula-driven example of first pool loan; recovery delay fixed at 6 months.'],['Checks','Cash Audit, Pool Audit and Tranche Audit should be zero to tolerance 1e-8 INR M.'],['Scope','All figures synthetic. Rates decimal. INR M throughout.']]
# actual summary pool loan principal F yes; loan example recovery from J? J= new recovery, K recovery correct.
for name,t in tabs.items():
 assert len(name)<=31, name
 assert all(len(x)==len(t[0]) for x in t), name
(P/'model_tables.json').write_text(json.dumps(tabs,allow_nan=False))
val=table(df('validation_cases'));(P/'validation_tables.json').write_text(json.dumps({'Validation Cases':val},allow_nan=False))
# data dictionary all files incl source
descs={'principal_inr_m':'Opening funded principal in INR million','annual_pd':'One-year physical PIT probability of default','lgd':'Loss given default fraction','recovery_rate':'One minus LGD','annual_cpr':'Constant prepayment rate annual probability','annual_effective_rate':'CREDIX EIR used as hypothetical effective coupon','month':'Month index from closing, starting 1','scenario':'Unique hypothetical scenario label','cash_error':'Cash inflows less all payments and retained reserve','note_error':'Opening notes less write-downs, principal paid and closing notes','impairment_probability':'Share of static simulations with positive tranche loss','detachment_probability':'Share of static simulations exhausting tranche','var99':'99th percentile static tranche loss, INR M','es99':'Average of worst 1% static tranche losses, INR M','expected_loss':'Monte Carlo average static tranche principal loss, INR M','wal_months_paid_only':'Principal-weighted average month of paid principal only','annual_effective_irr':'Annualised monthly investor IRR including initial equity contribution','pv':'Discounted cash distributions at hypothetical discount rate','oc_ratio':'Collateral incl principal receipts divided by interest-bearing notes after write-down','ic_ratio':'Net asset interest divided by current and overdue interest','expected':'Expected reference output, blank for error cases','application_actual':'Blank until technical testing','application_pass_fail':'Blank until technical testing'}
dictionary=[]
for path in sorted(list(P.glob('*.csv'))+list((P/'source').glob('*.csv'))):
 d=pd.read_csv(path)
 for c in d.columns:
  unit=('INR M' if (c.endswith('_inr_m') or c in ['opening','closing','scheduled','defaults','prepayments','interest','recovery','new_recovery','net_loss','pending_open','pending_close','principal_cash','cash_distribution','write_down','principal_paid','residual','pv','pv_up_100bp','pv_down_100bp','initial_investment','principal','terminal_balance','pool_mean_loss','pool_expected_loss_analytic','expected_loss','var99','es99','mean_loss_se'] or any(z in c for z in ['reserve','fee_','interest_paid','shortfall'])) and not c.endswith('scale') else 'decimal fraction' if any(z in c for z in ['rate','pd','lgd','weight','correlation','attachment','detachment','probability','coupon','cpr','irr']) else 'month' if 'month' in c else 'as named')
  dictionary.append([str(path.relative_to(P)),c,str(d[c].dtype),unit,descs.get(c,c.replace('_',' ').capitalize()),int(d[c].isna().sum()),'Blank = unavailable/not applicable; no zero imputation'])
(P/'dictionary_tables.json').write_text(json.dumps({'Field Dictionary':[['File','Field','Inferred CSV type','Unit','Definition','Blank count','Missing policy']]+dictionary}))
print('MODEL SHEETS',len(tabs))
