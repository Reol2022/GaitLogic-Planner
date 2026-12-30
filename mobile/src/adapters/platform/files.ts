import { importFormats, type SelectedFile } from '../../services/files'
type PickOptions = { count:number; type:string; extension:string[]; success:(result:{tempFiles:SelectedFile[]})=>void; fail:(e:{errMsg?:string})=>void }
declare const wx: {chooseMessageFile(options:PickOptions):void}

export function pickImportFile(success:(file:SelectedFile)=>void, fail:()=>void) {
  function failure(error: {errMsg?:string}) { if (!error.errMsg?.includes('cancel')) fail() }
  // #ifdef H5
  uni.chooseFile({count:1,type:'all',extension:importFormats.map(ext => '.'+ext),fail:failure,success(result) {
    const item = Array.isArray(result.tempFiles) ? result.tempFiles[0] : result.tempFiles
    if (!item) return fail()
    if (item instanceof File) success({name:item.name,path:result.tempFilePaths[0],size:item.size,file:item})
    else if ('name' in item && typeof item.name === 'string') success({name:item.name,path:item.path,size:item.size})
    else fail()
  }})
  // #endif
  // #ifdef MP-WEIXIN
  wx.chooseMessageFile({count:1,type:'file',extension:importFormats.slice(),fail:failure,success:({tempFiles}) => success(tempFiles[0])})
  // #endif
}
