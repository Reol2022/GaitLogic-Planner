const {chromium}=require('playwright')
const assert=require('node:assert/strict')
const base='https://127.0.0.1:18731'
const {randomUUID}=require('crypto')
;(async()=>{
require('fs').mkdirSync('evidence',{recursive:true})
 const browser=await chromium.launch({channel:'chrome'})
try{
 const c=await browser.newContext({ignoreHTTPSErrors:true})
 const p=await c.newPage()
 p.setDefaultTimeout(6000)
 const errors=[];p.on('pageerror',e=>errors.push(e.message))
 p.on('response',r=>{if(r.url().includes('/api/')) console.log(r.status(),new URL(r.url()).pathname)})
 const data={username:'test'+randomUUID().slice(0,8),password:randomUUID()}
 const reg=await c.request.post(base+'/api/auth/register',{data})
 console.log('register',reg.status())
 assert(reg.ok())
 await p.goto(base+'/#/pages/workspace/weekly')
 await p.locator('.username-field input').fill(data.username)
 await p.locator('.password-field input').fill(data.password)
 await Promise.all([p.waitForResponse(r=>r.url().endsWith('/auth/me')&&r.ok()),p.locator('.login-form .primary').click()])
 await p.waitForURL('**/pages/workspace/weekly')
 console.log('login return OK')
 for(const path of ['analytics/index','workspace/imports','coach/index']){
  await p.goto('about:blank')
  await p.goto(base+'/#/pages/'+path)
  await p.reload()
  await p.waitForTimeout(1300)
  console.log((await p.locator('body').innerText()).slice(0,125))
  if(path==='analytics/index') assert(await p.locator('.chart-layout').count())
  if(path==='workspace/imports'){
   const [file]=await Promise.all([p.waitForEvent('filechooser'),p.getByText('选择文件',{exact:true}).click()])
   await file.setFiles({name:'test.xlsx',mimeType:'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',buffer:Buffer.from('pick only')})
   await p.getByText(/test.xlsx/).waitFor()
  }
  if(path==='coach/index'){
   await p.locator('textarea').fill('查看最近训练记录')
   await p.locator('.send-button').click()
   await p.locator('.coach-message').first().waitFor()
   console.log((await p.locator('body').innerText()).slice(-180))
  }
 }
 assert.deepEqual(errors,[])
}finally{await browser.close()}
})()