import { auth, platform } from './runtime'

// Tab navigation cannot carry query parameters. Keep short-lived intents in memory only.
type Intent = { tab:'training'; calendar:true } | { tab:'coach'; prompt:string }
let pending:Intent|undefined
auth.onInvalidate(()=>{ pending=undefined })
export function goToTab(intent:Intent) {
  pending=intent
  platform.tab('/pages/'+intent.tab+'/index')
}
export function takeIntent<T extends Intent['tab']>(tab:T) {
  if(pending?.tab!==tab) return
  const result=pending as Extract<Intent,{tab:T}>
  pending=undefined
  return result
}
