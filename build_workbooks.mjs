import fs from 'node:fs/promises';
import {Workbook, SpreadsheetFile} from '@oai/artifact-tool';
const dir=new URL('.',import.meta.url).pathname;
const out=dir+'/preview'; await fs.mkdir(out,{recursive:true});
for(const [src,dest] of [['model','financial_model'],['validation','financial_validation'],['dictionary','data_dictionary']]){
 const tables=JSON.parse(await fs.readFile(dir+'/'+src+'_tables.json','utf8'));
 const wb=Workbook.create({defaultFont:'Helvetica Neue'});
 const sheets={}; for(const n of Object.keys(tables))sheets[n]=wb.worksheets.add(n);
 for(const [n,mat] of Object.entries(tables)){
   const s=sheets[n];let ncol=mat[0].length,nrow=mat.length;
   s.showGridLines=false;
   s.getRange('B2').values=[[n==='Summary'?'STRUCTURA — Securitisation research':n]];
   s.getRange('B3').values=[[n]];
   const all=s.getRangeByIndexes(4,1,nrow,ncol);
   all.format.font={name:'Helvetica Neue',size:10,color:'#243340'};
   all.format.rowHeight=14;
   all.format.verticalAlignment='center';
   let vals=mat.map(row=>row.map(v=>typeof v==='string'&&v.startsWith('=')?null:v));
   all.values=vals;
   for(let j=0;j<ncol;j++){
     let range=s.getRangeByIndexes(5,j+1,nrow-1,1);
     const hdr=String(mat[0][j]);
     let max=Math.max(hdr.length,...mat.slice(1,Math.min(500,nrow)).map(r=>typeof r[j]==='string'&&!r[j].startsWith('=')?Math.min(r[j].length,60):12));
     range.format.columnWidth=Math.max(13,Math.min(64,max+3));
     if(hdr.match(/(rate|fraction|coupon|attachment|detachment|probability|correlation|annual_pd|lgd|annual_cpr|recovery_rate|weight|Effective IRR|MDR|SMM)/i) && !hdr.match(/mult|source|type|classification|fee|due|shift|month|cash/i)) range.setNumberFormat('0.00%');
     else if(mat.slice(1,Math.min(nrow,25)).some(r=>typeof r[j]==='number'||typeof r[j]==='string'&&r[j].startsWith('=')))range.setNumberFormat('#,##0.0000;(#,##0.0000);0.0000');
     // contiguous formula runs
     let start=-1,buf=[];
     for(let i=1;i<=nrow;i++){
       const v=i<nrow?mat[i][j]:null;
       if(typeof v==='string'&&v.startsWith('=')){if(start<0)start=i;buf.push([v]);}
       else if(start>=0){const f=s.getRangeByIndexes(4+start,j+1,buf.length,1);f.formulas=buf; f.format.font.color=buf.some(row=>row[0].includes('!'))?'#08743F':'#000000';start=-1;buf=[];}
     }
   }
   s.getRange('A:A').format.columnWidth=2.83203125;
   const title=s.getRangeByIndexes(1,1,1,ncol);
   title.format.font={name:'Helvetica Neue',size:14,bold:true,color:'#233B50'};
   title.format.borders={bottom:{style:'thin',color:'#B8CDD6'}};
   s.getRange('B3').format.font={name:'Helvetica Neue',size:10,color:'#78848A'};
   s.getRangeByIndexes(4,1,1,ncol).format={fill:'#233B50',font:{name:'Helvetica Neue',size:10,bold:true,color:'#FFFFFF'},horizontalAlignment:'center',verticalAlignment:'center',wrapText:true,rowHeight:28};
   if(nrow>20)s.freezePanes.freezeRows(5);
   if(n==='Assumptions'){s.getRange('C6:C14').format.fill='#FFF1C6';s.getRange('C6:C14').format.font.color='#0000CC';s.getRange('C10').dataValidation={rule:{type:'list',values:['sequential','pro-rata']}};}
   if(n==='Tranche Inputs'){for(const a of ['D6:D9','H6:H9']){s.getRange(a).format.fill='#FFF1C6';s.getRange(a).format.font.color='#0000CC'}}
   if(n==='START.HERE'||n==='Summary'){s.getRangeByIndexes(5,1,nrow-1,ncol).format.wrapText=true;s.getRangeByIndexes(5,1,nrow-1,ncol).format.rowHeight=34;}
   if(n==='Validation Cases'||n==='Field Dictionary'){s.getRangeByIndexes(5,1,nrow-1,ncol).format.wrapText=true;s.getRangeByIndexes(5,1,nrow-1,ncol).format.rowHeight=n==='Validation Cases'?75:30;}
 }
 wb.recalculate();
 if(src==='model'){
  console.log('summary',JSON.stringify(sheets.Summary.getRange('B6:C15').values));console.log('tranches',JSON.stringify(sheets['Tranche Summary'].getRange('B6:J9').values));console.log('checks',JSON.stringify(sheets['Cash Audit'].getRange('B6:E10').values));
  // verify editable servicing rate changes waterfall and restore
  const orig=sheets.Assumptions.getRange('C6').values[0][0];sheets.Assumptions.getRange('C6').values=[[.01]];wb.recalculate();console.log('changed fee month 1',sheets.Waterfall.getRange('L6').values);sheets.Assumptions.getRange('C6').values=[[orig]];wb.recalculate();
 }
 try{let error=await wb.inspect({kind:'match',searchTerm:'#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A|#NUM!|#NULL!',options:{useRegex:true,maxResults:20}});console.log(dest,error.ndjson)}catch(e){console.log('inspect error',String(e))}
 const file=await SpreadsheetFile.exportXlsx(wb);await file.save(dir+'/'+dest+'.xlsx');console.log('SAVED',dest);
 for(const n of Object.keys(tables)){try{const preview=await wb.render({sheetName:n,range:'A1:'+ (tables[n][0].length>7?'H':'F')+'12',scale:1,format:'png'});await fs.writeFile(out+'/'+dest+'_'+n.replace(/[^a-zA-Z0-9]/g,'_')+'.png',new Uint8Array(await preview.arrayBuffer()));}catch(e){console.log('render',n,String(e).slice(0,180))}}
}
