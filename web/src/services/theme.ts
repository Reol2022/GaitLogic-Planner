import {computed,ref} from 'vue'
import {onShow} from '@dcloudio/uni-app'

export const accents=[
  {key:'orange',name:'橙色',color:'#ff732c',ink:'#b4410a'},
  {key:'teal',name:'青色',color:'#00bebf',ink:'#006d70'},
  {key:'blue',name:'蓝色',color:'#3b82db',ink:'#175eaa'},
  {key:'green',name:'绿色',color:'#438360',ink:'#276744'},
  {key:'violet',name:'紫色',color:'#9467b2',ink:'#704394'}
]
export const modes=[{key:'light',name:'浅色'},{key:'dark',name:'深色'},{key:'auto',name:'跟随系统'}] as const
type Mode=typeof modes[number]['key']
type Options={mode:Mode;accent:string;reduced:boolean}
const key='gaitlogic.unified.appearance.v71'
const defaults:Options={mode:'light',accent:'orange',reduced:false}
export const appearance=ref<Options>({...defaults})
const systemDark=ref(false)
let restored=false
export const darkTheme=computed(()=>appearance.value.mode==='auto'?systemDark.value:appearance.value.mode==='dark')
export const themeClass=computed(()=>[
 darkTheme.value?'theme-dark':'theme-light','accent-'+appearance.value.accent,appearance.value.reduced?'reduced-motion':''
].join(' ').trim())
function systemChange(dark:boolean){
 systemDark.value=dark
 if(appearance.value.mode==='auto')syncChrome(true)
}
function restore(){
 if(restored || typeof uni==='undefined')return
 restored=true
 try{
  const saved=uni.getStorageSync(key) as Partial<Options>|undefined
  const previous=uni.getStorageSync('gaitlogic.mobile.appearance.v1')
  appearance.value={
   mode:modes.find(m=>m.key===saved?.mode)?.key || (previous==='dark'?'dark':'light'),
   accent:accents.find(c=>c.key===saved?.accent)?.key || defaults.accent,
   reduced:saved?.reduced===true
  }
 }catch{ /* Keep default appearance when storage is unavailable. */ }
 // #ifdef H5
 if(typeof window!=='undefined' && window.matchMedia){
   const media=window.matchMedia('(prefers-color-scheme: dark)')
   systemDark.value=media.matches
   media.addEventListener?.('change',event=>systemChange(event.matches))
 }
 // #endif
 // #ifdef MP-WEIXIN
 systemDark.value=uni.getSystemInfoSync().theme==='dark'
 uni.onThemeChange?.(event=>systemChange(event.theme==='dark'))
 // #endif
}
function syncChrome(tab:boolean){
 const dark=darkTheme.value
 const accent=accents.find(c=>c.key===appearance.value.accent) || accents[0]
 uni.setNavigationBarColor?.({frontColor:dark?'#ffffff':'#000000',backgroundColor:dark?'#101419':'#f3f3f5'})
 if(tab)uni.setTabBarStyle?.({color:dark?'#afbdcd':'#666970',selectedColor:dark?accent.color:accent.ink,backgroundColor:dark?'#191f27':'#ffffff',borderStyle:dark?'black':'white'})
}
export function useTheme(tab=false){
 restore()
 onShow(()=>syncChrome(tab))
 return themeClass
}
export function updateAppearance(change:Partial<Options>,tab:boolean){
 const next={...appearance.value,...change}
 try{uni.setStorageSync(key,next)}catch{return false}
 appearance.value=next
 syncChrome(tab)
 return true
}
