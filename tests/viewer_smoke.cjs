// Optional browser check. Install Playwright separately or point PLAYWRIGHT_MODULE
// to an existing installation; BROWSER_EXECUTABLE may select a local Edge/Chrome.
const fs = require('node:fs');
const path = require('node:path');
const {pathToFileURL} = require('node:url');
const {chromium} = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const root = path.resolve(__dirname,'..');
(async()=>{
 const browser=await chromium.launch({headless:true,
   ...(process.env.BROWSER_EXECUTABLE?{executablePath:process.env.BROWSER_EXECUTABLE}:{} )});
 try{
  const page=await browser.newPage({viewport:{width:1440,height:1050}});
  const errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  await page.goto(pathToFileURL(path.join(root,'results','report.html')).href);
  await page.locator('#metrics tr').nth(3).waitFor();
  if(await page.locator('#metrics tr').count()!==4)throw Error('Expected four methods');
  const imageProblems=await page.locator('img').evaluateAll(imgs=>imgs.filter(i=>!i.complete||i.naturalWidth===0).map(i=>i.src));
  if(imageProblems.length)throw Error('Missing images: '+imageProblems.join(','));
  await page.locator('#play').click();
  await page.waitForFunction(()=>document.getElementById('timeline').value!=='0');
  await page.locator('#play').click();
  for(const scenario of ['arc','noisy','corners','unreachable']){
    await page.selectOption('#scenario',scenario);
    if(await page.locator('#timeline').inputValue()!=='0')throw Error('Scenario must reset time');
    const max=await page.locator('#timeline').getAttribute('max');
    await page.locator('#timeline').fill(max);
    await page.locator('#timeline').dispatchEvent('input');
    if(!(await page.locator('#time').innerText()).startsWith('8.00'))throw Error('Timeline mismatch');
    for(const method of ['tracking','penalty','hard','smooth'])await page.selectOption('#focus',method);
  }
  await page.selectOption('#scenario','noisy');
  await page.locator('#show-observed').check();
  await page.locator('#timeline').fill('90');
  await page.locator('#timeline').dispatchEvent('input');
  await page.locator('input[data-method=tracking]').uncheck();
  await page.locator('input[data-method=tracking]').check();
  fs.mkdirSync(path.join(root,'.qa'),{recursive:true});
  await page.screenshot({path:path.join(root,'.qa','viewer-desktop.png'),fullPage:true});
  for(const width of [390,320]){
    await page.setViewportSize({width,height:900});
    await page.waitForTimeout(100);
    const over=await page.evaluate(()=>document.documentElement.scrollWidth>window.innerWidth);
    if(over)throw Error('Horizontal page overflow at '+width);
    await page.screenshot({path:path.join(root,'.qa',`viewer-${width}.png`),fullPage:true});
  }
  if(errors.length)throw Error(errors.join('\n'));
  const result={passed:true,viewports:[1440,390,320],
    checks:['file URL load','all images','play/pause','four scenario selection',
            'four method focus','time scrub','method visibility','mobile overflow'],
    javascript_errors:errors};
  fs.writeFileSync(path.join(root,'.qa','browser-validation.json'),JSON.stringify(result,null,2));
  console.log(JSON.stringify(result));
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
