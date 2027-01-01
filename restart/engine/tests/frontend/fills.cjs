'use strict';
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const source = name => path.join(__dirname, '../../src/ibkr_engine/web/static', name);

function verifyFills() {
  const ctx = vm.createContext({window:{},console});
  for (const name of ['desk-core.js','desk-ui.js','desk-ui-plan.js','desk-table.js','desk-table-modal.js','desk-books-orders.js']) {
    vm.runInContext(fs.readFileSync(source(name),'utf8'),ctx,{filename:name,timeout:3000});
  }
  const {DeskOrdersHelper:h,DeskTable} = ctx.window;
  const row=(id,symbol,price,order,exchange,side,qty) => ({
    no:id,exec_id:'F'+id,symbol,price,ib_order_id:order,exchange,side,
    side_zh:side==='BUY'?'买':'卖',qty,contract_desc:symbol+' STK'
  });
  const main=[
    row(1,'DEMO',10,78001,'ARCX','BUY',1),
    row(2,'TEST',30,78002,'XNAS','SELL',2),
    row(3,'DEMO',20,78003,'XNAS','BUY',3)
  ];
  const split=[...main,row(4,'DEMO',25,78001,'ARCX','BUY',4)];
  const tied=[main[0],main[1],{...main[2],price:10}];
  const missing=[{...main[0],price:null},main[1],main[2]];
  const cases=[
    ['单号','78002',[2]],['交易所','XNAS',[2,3]],['方向','买',[3,1]],
    ['代码降序','DEMO',[3,1]],['未筛选降序','',[2,3,1]],['仅合约描述','STK',[]],
    ['空格及大小写','  demo ',[3,1]],['价格升序','',[1,3,2],main,1],
    ['取消排序','',[1,2,3],main,0],['同单多笔','78001',[4,1],split],
    ['同价保留原序','',[2,1,3],tied],['缺价排末尾','',[2,3,1],missing],
    ['完全无匹配','ZZ99',[]],['空列表','',[],[]]
  ];
  const assert = require('node:assert/strict');
  for (const [time,time_hkt,expected] of [
    ['2026-07-01T16:00:00-04:00','','2026-07-02 04:00:00'],
    ['2026-12-31T16:00:00-05:00','','2027-01-01 05:00:00'],
    ['2026-12-31T21:00:00Z','','2027-01-01 05:00:00'],
    ['', '2026-12-31 23:59:59','2026-12-31 23:59:59']
  ]) {
    const executions=[{...main[0],time,time_hkt}];
    let file='';
    h.exportModeCsv('fills',{executions,engine:{exportCsv(...args){ file=DeskTable.exportCsv(...args); }}});
    assert.equal(file.split('\n')[1].split(',')[1],expected);
    assert.ok(h.fillsBodyHtml(executions,'').includes(expected));
  }
  let fail=0;
  const same=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
  for (const [name,query,ids,input=main,dir=-1] of cases) {
    const rows=structuredClone(input);
    const before=JSON.stringify(rows);
    h.setModeSort('fills','price',dir);
    let count;
    const html=h.fillsBodyHtml(rows,query,n=>{count=n;});
    const screen=Array.from(html.matchAll(/data-exec="([^"]+)"/g),m=>m[1]);
    const expected=ids.map(n=>'F'+n);
    let calls=0,exported=[],csv='';
    const engine={exportCsv(file,cols,data,total){
      calls++;
      exported=Array.from(data,r=>r.exec_id);
      csv=DeskTable.exportCsv(file,cols,data,total);
      return csv;
    }};
    h.exportModeCsv('fills',{engine,query,executions:rows,stamp:'fixture'});
    // 下列虚构数据不含逗号、引号或换行，直接对照原 CSV 文本。
    const lines=csv.replace(/^\uFEFF/,'').trimEnd().split(/\r?\n/);
    const head=lines.shift().split(',');
    const idCol=head.indexOf('单号'), numCol=head.indexOf('编号');
    const csvRows=lines.map(line=>line.split(','));
    const contentOK = !calls ? ids.length===0 :
      calls===1 && csv.startsWith('\uFEFF') && idCol>=0 && numCol>=0 &&
      csvRows.length===ids.length && ids.every((n,i)=>
        csvRows[i][numCol]===String(n) && csvRows[i][idCol]===String(input.find(x=>x.no===n).ib_order_id));
    const ok=count===ids.length && head.join(',')==='编号,时间(HKT),代码,方向,数量,成交均价,佣金,单号' &&
      same(screen,expected) && same(exported,expected) && contentOK && before===JSON.stringify(rows);
    if (!ok) fail++;
    const show=a=>a.join('、')||'空';
    console.log(ok?'通过':'差异',name,'期望',show(expected),'表格',show(screen),'导出',show(exported),'文件内容',contentOK?'相符':'需复核');
  }
  console.log('合计',cases.length,'通过',cases.length-fail,'差异',fail);
  if (fail) process.exitCode=1;
}

verifyFills();
