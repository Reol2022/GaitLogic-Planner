import { expect, test } from 'vitest'
import pages from '../src/pages.json'
import { existsSync,readFileSync } from 'node:fs'
import { remember,consume } from '../src/services/return-path'
import { createKeyboardState } from '../src/domain/keyboard-state'
import { ApiClient } from '../src/services/api/client'
const routes = new Set([...pages.pages.map(p=>p.path),...pages.subPackages.flatMap(pkg=>pkg.pages.map(p=>pkg.root+'/'+p.path))])
test('all destinations and tab icons resolve',()=>{
  expect(routes.size).toBe(32)
  for(const tab of pages.tabBar.list){
    expect(routes.has(tab.pagePath)).toBe(true)
    for(const file of [tab.iconPath,tab.selectedIconPath]) expect(existsSync('src/'+file)).toBe(true)
  }
  for(const route of routes){
    const file=readFileSync('src/'+route+'.vue','utf8')
    for (const [,path] of file.matchAll(/['"]\/(pages\/[\w-]+\/[\w-]+)/g)) expect(routes.has(path),path).toBe(true)
  }
})
test('auth returns only to internal paths and consumes them once',()=>{
  remember('pages/workspace/log',{workout_id:'13',access_token:'ignore',username:'ignore'})
  expect(consume()).toBe('/pages/workspace/log?workout_id=13')
  expect(consume()).toBe('')
  remember('//external')
  expect(consume()).toBe('')
})
test('keyboard height saturates and is cleared on unmount',()=>{
 const state=createKeyboardState()
 state.onFocus('field',{detail:{height:880}})
 expect(state.state.height).toBe(600)
 state.reset()
 expect(state.state.spacerHeight).toBe(0)
})
test('feature rollout is distinct from a bad route',async()=>{
 const api=new ApiClient({request:()=>({promise:Promise.resolve({status:404,data:{code:'FEATURE_DISABLED'}}),cancel(){}})},()=> 'https://localhost/api',{token:()=>null,epoch:()=>1,invalidate(){}})
 await expect(api.get('/integrations/garmin/status').promise).rejects.toMatchObject({code:'UNAVAILABLE',reason:'FEATURE_DISABLED'})
})
