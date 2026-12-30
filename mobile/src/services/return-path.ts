// In-memory routing only. Never store a full URL, auth tokens or free text.
let pending = ''
const keys = new Set(['cycle_id','block_id','kind','workout_id','proposal_id','record_ref','activity_ref','draft_id'])
export function remember(path?:string, query: Record<string,unknown> = {}) {
  pending = ''
  if (!path || !/^pages\/(?:workspace|training|analytics|profile|tools|coach)\/[a-z-]+$/.test(path)) return
  const pairs = Object.entries(query).filter(([key,value]) =>
    keys.has(key) && typeof value === 'string' && /^[\w:.-]{1,160}$/.test(value))
  pending = '/' + path + (pairs.length ? '?' + pairs.map(([k,v])=>k+'='+encodeURIComponent(String(v))).join('&') : '')
}
export function consume() { const result = pending; pending = ''; return result }
