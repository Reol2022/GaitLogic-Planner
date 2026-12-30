import type { StoragePort } from '../transport/types';
/** uni storage is NOT encrypted keychain/keystore storage. Do not persist passwords. */
export const uniStorage: StoragePort = {
  get(key) { const value = uni.getStorageSync(key); return typeof value === 'string' && value ? value : null; },
  set(key, value) { uni.setStorageSync(key, value); },
  remove(key) { uni.removeStorageSync(key); },
};
