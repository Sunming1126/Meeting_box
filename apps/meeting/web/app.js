'use strict';
const $=id=>document.getElementById(id);
let starting=false,flushing=false;
let current=null,recording=false,importing=false,ending=false,context=null,stream=null,node=null,source=null;
let queue=[],seq=0,pumping=false,failed=false,online=false,flushResolve=null;
function error(message){$('error').textContent=message;$('error').style.display=message?'block':'none';}
async function api(path,options={}){const r=await fetch(path,{...options,signal:AbortSignal.timeout(120000)});const d=await r.json();if(!r.ok)throw new Error(d.error||'请求失败');return d;}
const post=(path,data={})=>api(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
function stamp(t){return `${Math.floor(t/60).toString().padStart(2,'0')}:${Math.floor(t%60).toString().padStart(2,'0')}`;}
function controls(){const active=starting||recording||importing||ending||queue.length>0||pumping;const busy=current?.summary_state==='running';
 $('start').disabled=!online||active||busy||!!current;$('stop').disabled=!recording&&!importing;
 $('import').disabled=!online||active||busy||!!current;$('new').disabled=active||busy;
 $('history').disabled=active;$('title').disabled=active||!!current;
 $('summarize').disabled=active||busy||!current?.segments.length||current?.state==='recording';
 $('exportText').disabled=!current?.segments.length;$('exportSummary').disabled=!current?.summary;
 $('retry').hidden=!failed;$('dot').classList.toggle('live',recording);
}
function render(doc){current=doc;$('title').value=doc.title;
 const box=$('transcript');box.replaceChildren();
 if(!doc.segments.length){const p=document.createElement('div');p.className='empty';p.textContent='等待语音转写…';box.append(p);}
 for(const seg of doc.segments){const el=document.createElement('div');el.className='segment';const t=document.createElement('time');t.textContent=`${stamp(seg.start)} — ${stamp(seg.end)} · 第 ${seg.id} 段`;const p=document.createElement('p');p.textContent=seg.text;el.append(t,p);box.append(el);}
 $('count').textContent=`${doc.segments.length} 段 · 已接收 ${stamp(doc.samples/16000)}`;
 $('summary').textContent=doc.summary||'会议结束后，点击「生成纪要」。';$('progress').textContent=doc.summary_progress||'摘要 · 决议 · 待办 · 未决问题';
 if(doc.summary_state==='error')error(doc.error);controls();
}
async function history(){const docs=await api('/api/meetings');$('history').replaceChildren(new Option('选择已保存的会议',''));for(const d of docs)$('history').append(new Option(`${new Date(d.created*1000).toLocaleString()} · ${d.title}`,d.id));}
function status(){if(failed)$('status').textContent=`连接中断，${queue.length} 个音频片段待上传；请保持页面打开并重试。`;else if(recording)$('status').textContent=`录音中 · ${queue.length} 个片段等待处理`;else if(importing)$('status').textContent='正在导入音频并转写…';else if(ending)$('status').textContent=`正在完成转写 · 剩余 ${queue.length} 个片段`;controls();}
function enqueue(pcm){queue.push({pcm,seq:seq++});status();pump();if(queue.length>60&&recording){error('盒子处理或网络速度不足，已停止继续采音。已有片段将继续上传，请保持页面打开。');stop();}}
async function pump(){if(pumping||failed)return;pumping=true;controls();try{while(queue.length){const part=queue[0];const d=await api(`/api/meetings/${current.id}/chunk`,{method:'POST',headers:{'Content-Type':'application/octet-stream','X-Sequence':String(part.seq)},body:part.pcm});queue.shift();render(d);status();}}catch(e){failed=true;error(e.message);}finally{pumping=false;status();if(ending&&!flushing&&!queue.length&&!failed)await complete();}}
async function create(){const d=await post('/api/meetings',{title:$('title').value});seq=d.next_seq;queue=[];failed=false;render(d);}
async function start(){if(starting)return;starting=true;controls();$('status').textContent='请在浏览器中允许麦克风访问…';error('');try{
 if(!navigator.mediaDevices?.getUserMedia)throw new Error('请通过本机 http://127.0.0.1:8090 打开页面，并使用支持麦克风的 Chrome 或 Edge。');
 stream=await navigator.mediaDevices.getUserMedia({audio:{channelCount:1,echoCancellation:true,noiseSuppression:true},video:false});
 context=new AudioContext({sampleRate:16000});await context.audioWorklet.addModule('/worklet.js');await context.resume();
 await create();source=context.createMediaStreamSource(stream);node=new AudioWorkletNode(context,'meeting-capture');node.port.onmessage=e=>{if(e.data.flushed){flushResolve?.();return;}if(e.data.pcm){$('level').value=Math.min(1,e.data.level*5);enqueue(e.data.pcm);}};
 const mute=context.createGain();mute.gain.value=0;source.connect(node);node.connect(mute);mute.connect(context.destination);recording=true;status();
 stream.getAudioTracks()[0].onended=()=>{if(recording){error('麦克风连接已结束，正在保存已经录制的内容。');stop();}};
 }catch(e){stream?.getTracks().forEach(t=>t.stop());await context?.close().catch(()=>{});error(e.message);if(current?.state==='recording'){try{render(await post(`/api/meetings/${current.id}/finish`));}catch{}}}finally{starting=false;controls();}}
async function stop(){if(ending)return;ending=true;flushing=true;importing=false;
 if(recording){recording=false;source?.disconnect();await new Promise(resolve=>{flushResolve=resolve;node.port.postMessage('flush');setTimeout(resolve,1000);});stream?.getTracks().forEach(t=>t.stop());await context?.close();node=null;context=null;}
 flushing=false;status();if(!queue.length&&!pumping&&!failed)await complete();}
async function complete(){if(!ending)return;try{const d=await post(`/api/meetings/${current.id}/finish`);ending=false;render(d);$('status').textContent='转写完成，可以核对原文并生成纪要。';$('level').value=0;await history();}catch(e){failed=true;error(e.message);status();}}
async function importAudio(file){if(!file)return;error('');let decode;
 try{if(file.size>100*1024*1024)throw new Error('单个音频文件请控制在100MB以内。');decode=new AudioContext();const buffer=await decode.decodeAudioData(await file.arrayBuffer());await decode.close();decode=null;
 if(buffer.duration>3600)throw new Error('首版单次导入支持最多60分钟，请先拆分音频。');
 const offline=new OfflineAudioContext(1,Math.ceil(buffer.duration*16000),16000);const src=offline.createBufferSource();src.buffer=buffer;src.connect(offline.destination);src.start();const audio=(await offline.startRendering()).getChannelData(0);
 await create();importing=true;status();
 for(let offset=0;offset<audio.length&&importing;offset+=16000){while((queue.length>=5||failed)&&importing)await new Promise(r=>setTimeout(r,150));if(!importing)break;
 const sub=audio.subarray(offset,offset+16000),pcm=new Int16Array(sub.length);for(let i=0;i<sub.length;i++)pcm[i]=Math.max(-32768,Math.min(32767,Math.round(sub[i]*32767)));enqueue(pcm.buffer);}
 await stop();
 }catch(e){await decode?.close().catch(()=>{});error(e.message);if(current&&importing)await stop();controls();}}
function download(text,name){const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([text],{type:'text/plain;charset=utf-8'}));a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);}
$('start').onclick=start;$('stop').onclick=stop;$('import').onclick=()=>$('file').click();$('file').onchange=e=>importAudio(e.target.files[0]);
$('retry').onclick=()=>{failed=false;error('');pump();};
$('summarize').onclick=async()=>{try{error('');render(await post(`/api/meetings/${current.id}/summary`));}catch(e){error(e.message);}};
$('exportText').onclick=()=>download(current.title+'\n\n'+current.segments.map(x=>`[${stamp(x.start)}-${stamp(x.end)}] ${x.text}`).join('\n\n'),'会议原文.txt');
$('exportSummary').onclick=()=>download(current.title+'\n\n'+current.summary,'会议纪要.md');
$('history').onchange=async e=>{if(!e.target.value)return;try{render(await api('/api/meetings/'+e.target.value));if(current.state==='recording'){ending=true;await complete();}else $('status').textContent=current.state==='interrupted'?'上次录音被中断；已转写内容仍可总结。':'已打开历史会议';}catch(e){error(e.message);}};
$('new').onclick=()=>{current=null;seq=0;queue=[];failed=false;$('title').value='';$('file').value='';$('transcript').textContent='点击「开始录音」，开始新会议。';$('summary').textContent='等待会议结束';$('progress').textContent='摘要 · 决议 · 待办 · 未决问题';$('count').textContent='等待第一段发言';$('status').textContent='盒子已连接 · 可以开始录音';error('');controls();};
window.addEventListener('beforeunload',e=>{if(recording||importing||ending||queue.length){e.preventDefault();e.returnValue='';}});
setInterval(async()=>{if(current?.summary_state==='running'){try{render(await api('/api/meetings/'+current.id));}catch(e){error('暂时无法读取总结进度，请检查 USB 连接。');}}},2500);
(async()=>{try{await api('/health');online=true;$('status').textContent='盒子已连接 · 可以开始录音';await history();}catch(e){error('无法连接盒子，请运行一键启动脚本后刷新页面。');}controls();})();
