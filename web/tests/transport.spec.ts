import { test, expect, vi } from 'vitest'
import { streamTurn } from '../src/services/chat/stream'
import { type StreamAdapter } from '../src/adapters/transport/stream'
import { ChatService } from '../src/services/chat/service'
import { ApiClient } from '../src/services/api/client'
import { FileClient, validateFile } from '../src/services/files'
import { DownloadClient } from '../src/services/downloads'
import { AuthSession } from '../src/services/auth/session'
const identity = {token:()=> 'test',epoch:()=>1,invalidate:vi.fn()}
const base = 'https://localhost/api'
const terminal = {status:'completed',conversation_id:'abc',message_id:'msg',content:'训练 ✅'}
const frame = (kind:string,body:object) => 'event: '+kind+'\r\ndata: '+JSON.stringify(body)+'\r\n\r\n'
function chunks(data:string,status=200):StreamAdapter {
  return ({chunk}) => ({promise:Promise.resolve().then(()=>{
    for (const byte of new TextEncoder().encode(data)) chunk(new Uint8Array([byte]).buffer)
    return status
  }),cancel(){}})
}
test('stage, UTF8 preview and committed result across byte boundaries',async()=>{
  const stage = vi.fn(), preview = vi.fn()
  const send = vi.fn(chunks(frame('stage',{stage:'QUEUED'})+frame('answer',terminal)+frame('final',terminal)))
  expect(await streamTurn(send,identity,base,'abc','hi','turn',stage,preview).promise).toEqual(terminal)
  expect(preview).toHaveBeenCalledWith(terminal.content)
  expect(stage.mock.calls[0][0].stage).toBe('QUEUED')
  expect(send).toHaveBeenCalledOnce()
})
test.each([frame('final',{...terminal,conversation_id:'other'}), 'event: final\n',frame('error',{}),''])('reject invalid stream without replay %#', async data=>{
  const send=vi.fn(chunks(data))
  await expect(streamTurn(send,identity,base,'abc','hi','turn',vi.fn(),vi.fn()).promise).rejects.toMatchObject({code:'STREAM_FAILED'})
  expect(send).toHaveBeenCalledOnce()
})
test('hide or identity change suppresses late chunks',async()=>{
  const preview=vi.fn()
  const adapter=chunks(frame('answer',terminal)+frame('final',terminal))
  const op=streamTurn(adapter,identity,base,'abc','hi','turn',vi.fn(),preview)
  op.cancel()
  await expect(op.promise).rejects.toThrow()
  expect(preview).not.toHaveBeenCalled()
})
test('server cancellation uses one scoped POST',async()=>{
  const post=vi.fn(()=>({promise:Promise.resolve({})}))
  await new ChatService({post} as any).cancelTurn('ab/c','turn')
  expect(post).toHaveBeenCalledWith('/coach/conversations/ab%2Fc/turns/turn/cancel')
})
test('restore cannot cross accounts and cannot use absolute paths', async()=>{
  const session=new AuthSession({token:null,user:null,ready:false},{get:()=> 'test',set:vi.fn(),remove:vi.fn()})
  const request=vi.fn(()=>({promise:Promise.resolve({status:200,data:{id:1,username:'test'}}),cancel:vi.fn()}))
  const api=new ApiClient({request},()=>base,{...identity,epoch:()=>session.epoch()})
  session.connect(api)
  const pending=session.restore()
  session.logout()
  await expect(pending).rejects.toThrow()
  expect(session.state.user).toBeNull()
  expect(()=>api.get('//external')).toThrow()
})
test('workbook size and multipart idempotency checks',async()=>{
  const file={path:'temp',name:'plan.xlsx',size:300}
  expect(()=>validateFile({...file,size:3000000})).toThrow()
  const upload=vi.fn(opts=>{opts.success({statusCode:200,data:'{"id":3}'});return {abort(){}}})
  const files=new FileClient(upload,()=>base,identity)
  expect(await files.send('plan',file,{},'q'.repeat(18)).promise).toEqual({id:3})
  expect(upload.mock.calls[0][0].header).not.toHaveProperty('Content-Type')
})
test('revoked documents cannot be opened',async()=>{
  const port={remove:vi.fn(),open:vi.fn(),download:vi.fn(opts=>{opts.success({statusCode:200,tempFilePath:'blob:local'});return {abort(){}}})}
  const client=new DownloadClient(port,()=>base,identity)
  const doc=await client.read('plan-template').promise
  client.releaseAll()
  await expect(client.open(doc)).rejects.toThrow()
  expect(port.remove).toHaveBeenCalledWith('blob:local')
})

test.each(['xlsx','JSON','csv','txt','md'])('supported import extension %s',ext=>{
  expect(()=>validateFile({path:'temp',name:'workout.'+ext,size:2048})).not.toThrow()
})
test.each(['xls','xlsx.exe','', 'zip'])('unsupported import extension %s',ext=>{
  expect(()=>validateFile({path:'temp',name:'workout.'+ext,size:2048})).toThrow()
})
