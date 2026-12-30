import type { DocumentPort } from '../../services/downloads';
import { ApiError } from '../../services/api/client';
export const documents: DocumentPort = {
  download(options) { return uni.downloadFile(options); },
  remove(path) {
    // #ifdef H5
    if (path.startsWith('blob:')) URL.revokeObjectURL(path)
    return
    // #endif
    // #ifdef MP-WEIXIN
    try { uni.getFileSystemManager().unlink({ filePath: path, success() {}, fail() {} }); } catch { /* No path or platform diagnostic is logged. */ }
    // #endif
  },
  open(path, fileType, name) {
    // #ifdef WEB
    if (!path.startsWith('blob:')) return Promise.reject(new ApiError('DOCUMENT_UNSUPPORTED','文件地址无效'))
    const link = document.createElement('a')
    link.href = path
    link.download = name || 'gaitlogic.xlsx'
    link.click()
    return Promise.resolve()
    // #endif
    // #ifndef WEB
    return new Promise<void>((resolve, reject) => { uni.openDocument({ filePath: path, fileType, showMenu: true, success() { resolve(); }, fail() { reject(new ApiError('DOCUMENT_UNSUPPORTED', '当前设备无法打开此格式，可改用 Excel 格式；文件未上传到第三方服务')); } }); });
    // #endif
  },
};
