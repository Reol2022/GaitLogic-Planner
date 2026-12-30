const {chromium}=require('playwright')
const {randomUUID}=require('node:crypto')
const assert=require('node:assert/strict')
const base='https://127.0.0.1:18731'
async function main(){
 const browser=await chromium.launch({channel:'chrome'})
 try{
   const c=await browser.newContext({ignoreHTTPSErrors:true,viewport:{width:1280,height:900}})
   const p=await c.newPage()
   p.setDefaultTimeout(10000)
   const data={username:'ui'+randomUUID().slice(0,9),password:randomUUID()}
   assert((await c.request.post(base+'/api/auth/register',{data})).ok())
   await p.goto(base+'/#/pages/auth/login')
   await p.locator('.username-field input').fill(data.username)
   await p.locator('.password-field input').fill(data.password)
   await Promise.all([p.waitForResponse(r=>r.url().endsWith('/auth/me')&&r.ok()),p.locator('.login-form .primary').click()])
   await p.waitForLoadState('networkidle')
   await p.goto('about:blank')
   await p.goto(base+'/#/pages/coach/index')
   await p.locator('.coach-welcome').waitFor()
   await p.waitForLoadState('networkidle')
   const writes=[]
   p.on('request',r=>{
     const path=new URL(r.url()).pathname
     if(r.method()==='POST' && /\/(messages|stream|cancel)$/.test(path)) writes.push(path.split('/').pop())
   })
   await p.locator('textarea').fill('查看近期训练变化')
   const cancelResponse=p.waitForResponse(r=>r.url().endsWith('/cancel'),{timeout:5000}).catch(()=>null)
   const [response]=await Promise.all([p.waitForResponse(r=>r.url().endsWith('/stream')),p.locator('.send-button').click()])
   assert(response.ok())
   const cancel=p.getByText('取消生成',{exact:true})
   if(await cancel.count()) await cancel.click({timeout:1000}).catch(()=>{})
   const result=await cancelResponse
   if(result) console.log('cancel endpoint',result.status(),(await result.json()).message_status)
   else console.log('BLOCKED: generation finished before cancellation')
   await p.waitForLoadState('networkidle')
   await p.reload()
   await p.locator('.coach-message').first().waitFor()
   await p.waitForLoadState('networkidle')
   assert.equal(writes.filter(x=>x==='stream').length,1)
   assert.equal(writes.filter(x=>x==='messages').length,0)
   await p.getByText('＋ 新对话',{exact:true}).click()
   await p.locator('.coach-welcome').waitFor()
   // Respect the server's default three-second per-runner cooldown.
   await p.waitForTimeout(3500)
   await p.evaluate(()=>{window.ReadableStream=undefined})
   await p.locator('textarea').fill('查看训练记录')
   const [message]=await Promise.all([p.waitForResponse(r=>r.url().endsWith('/messages')&&r.request().method()==='POST'),p.locator('.send-button').click()])
   assert(message.ok())
   await p.locator('.coach-message').first().waitFor()
   assert.equal(writes.filter(x=>x==='messages').length,1)
   assert.equal(writes.filter(x=>x==='stream').length,1)
   console.log('legacy client fallback, exactly one POST per turn',writes)
 } catch(e){console.log((await browser.contexts()[0].pages()[0].locator('body').innerText()).slice(-180));throw e} finally {await browser.close()}
}
main().catch(e=>{console.error(e.message);process.exitCode=1})