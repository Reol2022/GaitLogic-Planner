const sdk = require('miniprogram-automator')
const assert = require('node:assert/strict')
sdk.connect({wsEndpoint:'ws://127.0.0.1:'+(process.argv[2]||'9437')}).then(async m=>{
 try {
  require('fs').mkdirSync('evidence',{recursive:true})
  let p
  for(let retry=0;retry<30;retry++){
    try {p=await m.currentPage(); if(p?.path==='pages/auth/login' && await p.$('.login-title')) break} catch {}
    await new Promise(resolve=>setTimeout(resolve,1000))
  }
  console.log(p.path)
  assert.equal(await (await p.$('.login-title')).text(),'欢迎回来')
  const capabilities=await m.evaluate(()=>[typeof wx.chooseMessageFile,wx.canIUse('RequestTask.onChunkReceived'),typeof wx.uploadFile,typeof wx.downloadFile])
  console.log(capabilities)
  assert.deepEqual(capabilities,['function',true,'function','function'])
  await m.screenshot({path:'evidence/wechat.png'})
  const pace = await m.navigateTo('/pages/workspace/pace')
  await pace.waitFor('.hero-number')
  const value=await (await pace.$('.hero-number')).text()
  console.log('pace',value)
  assert.match(value,/^\d+:\d{2} \/km$/)
  await m.screenshot({path:'evidence/wechat-pace.png'})
  await m.navigateBack()
 } finally {m.disconnect()}
})