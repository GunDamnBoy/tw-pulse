/* 離線瀏覽器回歸；混合營收月份、來源警示與缺值均為合成情境。
   node tests/browser.cjs /path/to/_site
   需已安裝 playwright 或以 PLAYWRIGHT_MODULE 指定模組；不連線外部網站。 */
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const http=require('node:http');
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const root=path.resolve(process.argv[2]);
const types={'.html':'text/html','.js':'text/javascript','.css':'text/css','.json':'application/json','.webp':'image/webp'};
const server=http.createServer((req,res)=>{
  const file=path.join(root,new URL(req.url,'http://localhost').pathname==='/'?'index.html':new URL(req.url,'http://localhost').pathname);
  if(!file.startsWith(root+path.sep)){res.writeHead(403);res.end();return}
  fs.readFile(file,(err,data)=>{res.writeHead(err?404:200,{'Content-Type':types[path.extname(file)]||'application/octet-stream'});res.end(err?'missing':data)});
});
(async()=>{
  await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
  const origin=`http://127.0.0.1:${server.address().port}`;
  const browser=await chromium.launch({headless:true,...(process.env.CHROMIUM_PATH?{executablePath:process.env.CHROMIUM_PATH}:{})});
  try{
    for(const mobile of [false,true]){
      const context=await browser.newContext({viewport:mobile?{width:390,height:844}:{width:1440,height:1000},reducedMotion:'reduce'});
      const a=JSON.parse(fs.readFileSync(path.join(root,'data/public/official/atlas.json'),'utf8'));
      const calendar={'2026-12-28':1,'2026-12-29':1,'2026-12-30':1};
      a.day='2026-12-28';a.revenue_period='2026-11-30';a.latest_revenue_period='2026-12-31';a.latest_revenue_reported=3;a.revenue_comparable=1;
      a.health={calendar:{TWSE:calendar,TPEX:calendar},issues:[{message:'合成營收來源失敗 <img src=x onerror="window.injected=1">'}]};
      const company=a.rows.find(r=>r.t==='2330');
      company.revenue_period='2026-12-31';
      // 全部成交額缺值、沒有產業可比較年增率：不得 toFixed(null) 或繪出 NaN。
      a.rows.forEach(r=>r.a=null);a.inds.forEach(i=>i.y=null);a.mid=null;
      await context.route('**/*',route=>{
        if(!route.request().url().startsWith(origin+'/'))return route.abort();
        if(route.request().url().endsWith('/atlas.json'))return route.fulfill({json:a});
        return route.continue();
      });
      await context.addInitScript(()=>{Date.now=()=>Date.parse('2026-12-30T10:00:00Z')});
      const page=await context.newPage(),errors=[];
      page.on('pageerror',e=>errors.push(e.message));
      await page.goto(origin+'/map.html',{waitUntil:'networkidle'});
      await page.locator('#quality').waitFor();
      assert.match(await page.locator('#quality').innerText(),/行情應到 2026-12-29/);
      assert.equal(await page.locator('#quality img').count(),0);
      await page.locator('#lens [data-lens="g"]').click();
      assert.match(await page.locator('#pbody').innerText(),/比較月份為 2026 年 11 月/);
      await page.locator('[data-list="a"]').click();
      assert.ok((await page.locator('#lst').innerText()).includes('—'));
      await page.locator(`[data-co="${company.id}"]`).first().click();
      assert.match(await page.locator('#pbody').innerText(),/2026 年 12 月營收/);
      assert.doesNotMatch(await page.locator('#pbody').innerText(),/2026 年 11 月營收/);
      await page.locator('#modes [data-mode="bub"]').click();
      assert.match(await page.locator('#pbody').innerText(),/比較月份為 2026 年 11 月/);
      assert.match(await page.locator('#pbody').innerText(),/2026 年 12 月已有 3／/);
      assert.deepEqual(errors,[]);
      assert.equal(await page.evaluate(()=>window.injected),undefined);
      console.log(`${mobile?'手機':'桌面'}：月份標籤、已公布家數、過期與來源警示、文字跳脫、缺值及空泡泡通過`);
      await context.close();
    }
  }finally{await browser.close();server.close()}
})().catch(error=>{console.error(error);server.close();process.exitCode=1});
