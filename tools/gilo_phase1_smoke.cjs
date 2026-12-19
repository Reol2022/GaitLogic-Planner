// Phase 1 browser acceptance. All account, model and training data are synthetic.
const {chromium}=require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const output=process.env.UI_ARTIFACT_DIR;
if(!output)throw Error('UI_ARTIFACT_DIR required');
const base=process.env.UI_BASE_URL || 'http://127.0.0.1:5196';
const userMessage={id:'synthetic-question',role:'user',content:'复盘本周训练',status:'completed',created_at:'2026-12-19T10:00:00',sequence_no:1,evidence_refs:[],warnings:[],limitations:[],tool_calls:[]};
const term={term_id:'vdot',name_zh:'VDOT',name_en:'VDOT',aliases:['VDOT'],category:'能力',definition:'根据跑步成绩估计的训练能力指标。',applicability:'结合近期表现。',common_misconceptions:'并非实验室最大摄氧量。',source_ids:['synthetic-original'],version:'1.0',status:'active'};
const follow={id:'week-intensity',question:'分析 2026-12-14 至 2026-12-19 的关键课'};
const result=(id,sequence)=>({id,role:'assistant',content:'合成周训练：共12公里。VDOT可用于讨论训练配速。',status:'completed',created_at:'2026-12-19T10:00:00',sequence_no:sequence,evidence_refs:[],warnings:[],limitations:[],tool_calls:[],presentation:{schema_version:'1.0',term_annotations:[term],suggested_questions:[follow],actions:[],blocks:[{type:'training_volume_chart',id:'synthetic-volume',title:'实际跑量趋势',evidence_ref:'synthetic-fact',source_kind:'deterministic',source_label:'合成训练记录',range_start:'2026-12-14',range_end:'2026-12-19',rows:[{label:'2026-12-14',metrics:[{label:'距离',value:5,unit:'km'}]},{label:'2026-12-19',metrics:[{label:'距离',value:7,unit:'km'}]}]},{type:'unknown_html',id:'bad',title:'不应显示',rows:[]}]}});
(async()=>{
 fs.mkdirSync(output,{recursive:true});
 const browser=await chromium.launch({headless:true,channel:'msedge'});
 try{
 for(const [name,viewport] of [['desktop',{width:1440,height:900}],['mobile-web',{width:390,height:844}]]){
  const ctx=await browser.newContext({viewport});const page=await ctx.newPage();
  const conversation={id:'synthetic-main',title:'合成主对话',is_default:true,status:'active',created_at:'2026-12-19T10:00:00',updated_at:'2026-12-19T10:00:00',message_count:2};
  let stored=[userMessage,result('synthetic-answer',2)],posts=0;const errors=[];
  page.on('pageerror',e=>{errors.push(e.message);console.error('synthetic browser error',e.message)});
  await ctx.addInitScript(()=>localStorage.setItem('gaitlogic_access_token', 'x.'+btoa(JSON.stringify({sub:'101'}))+'.x'));
  await page.route('**/api/**',async route=>{
   const u=new URL(route.request().url()),p=u.pathname,m=route.request().method();
   let data={};
   if(p==='/api/auth/me')data={id:101,username:'synthetic',role:'user'};
   else if(p==='/api/system/settings')data={auth_entry_mode:'page'};
   else if(p.endsWith('/conversations/default'))data=conversation;
   else if(p.endsWith('/conversations')&&m==='GET')data={items:[conversation],page:1,page_size:20,total:1};
   else if(p.endsWith('/timeline'))data={items:stored,next_before:null,active_turn_id:null};
   else if(p.endsWith('/messages')&&m==='GET')data={items:stored,total:stored.length,page:1,page_size:50};
   else if(p.endsWith('/status'))data={conversation_id:conversation.id,message_id:'synthetic-follow',client_turn_id:'synthetic-turn',message_status:'completed',progress:{stage:'COMPLETED',sequence:5,summary:[],terminal:true}};
   else if(p.endsWith('/stream')&&m==='POST'){
    const body=route.request().postDataJSON();posts++;
    assert.deepEqual(body.follow_up,{message_id:'synthetic-answer',question_id:'week-intensity'});
    assert.equal(body.message,follow.question);
    const answer=result('synthetic-follow',4);answer.presentation.suggested_questions=[];
    stored=[...stored,{...userMessage,id:'synthetic-follow-question',sequence_no:3,content:body.message},answer];
    const final={conversation_id:conversation.id,message_id:answer.id,content:answer.content,status:'completed',response:{answer:answer.content,presentation:answer.presentation},lifecycle:'completed'};
    const encode=(kind,payload)=>'event: '+kind+'\ndata: '+JSON.stringify(payload)+'\n\n';
    const preview={conversation_id:conversation.id,message_id:answer.id,content:answer.content};
    return route.fulfill({status:200,contentType:'text/event-stream',body:encode('answer',preview)+encode('answer',preview)+encode('final',final)});
   }
   else if(p.endsWith('/post-run'))data=[];
   else if(p.endsWith('/data-sync/providers'))data={providers:[]};
   await route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(data)});
  });
  await page.goto(base+'/coach');try{await page.getByText('实际跑量趋势',{exact:true}).waitFor({timeout:10000})}catch(e){console.error('UI snapshot', (await page.locator('body').innerText()).slice(0,1200));await page.screenshot({path:path.join(output,name+'-debug.png')});throw e}
  assert.equal(await page.getByText('不应显示',{exact:true}).count(),0);
  await page.getByRole('button',{name:'VDOT',exact:true}).click();
  await page.getByText(term.definition,{exact:true}).waitFor();
  await page.screenshot({path:path.join(output,name+'-term.png')});
  await page.getByRole('button',{name:'Close',exact:true}).click().catch(async()=>{await page.locator('.el-dialog__headerbtn').click()});
  await page.getByRole('button',{name:follow.question+' ↗'}).click();
  await page.locator('#coach-message-synthetic-follow').waitFor();
  assert.equal(posts,1);assert.equal(await page.locator('#coach-message-synthetic-follow').count(),1);
  await page.reload();await page.locator('#coach-message-synthetic-follow').waitFor();
  assert.equal(posts,1);
  await page.screenshot({path:path.join(output,name+'-response.png')});
  assert.deepEqual(errors,[]);
  await ctx.close();console.log('VERIFIED',name,'term, chart, unknown block, source-bound followup, duplicate answer, durable replay');
 }
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
