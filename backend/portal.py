"""Single-file portal served without network assets."""
HTML = r"""<!doctype html>
<html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>图译 · Tuyi</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f6f8fb;color:#172d47;font:15px/1.6 system-ui,sans-serif}
main{max-width:850px;margin:6vh auto;padding:20px}header,.row{display:flex;align-items:center;gap:16px;flex-wrap:wrap}
h1{font-size:26px;margin:0}small,label{font-size:13px;color:#526780}#status{flex:1;font-size:12px;overflow-wrap:anywhere}
b{background:#def5ea;color:#176448;padding:4px 8px;border-radius:5px}
form{background:white;border:1px solid #dce4ee;border-radius:14px;margin:24px 0;padding:clamp(15px,4vw,32px)}
#drop{display:block;text-align:center;padding:48px 10px;border:1px dashed #779cc9;border-radius:9px;
background:linear-gradient(#2670b809 1px,transparent 1px),linear-gradient(90deg,#2670b809 1px,transparent 1px),#f6faff;
background-size:20px 20px;color:#205991;cursor:pointer;overflow-wrap:anywhere;font-size:17px}
#drop:hover,#drop.active{border-color:#125ec3;background-color:#eaf4ff}
.row{margin-top:22px;align-items:end}.row>*{flex:1;min-width:146px}
input,select,button{width:100%;font:inherit;padding:10px;border:1px solid #cbd6e4;background:white;color:#193759;border-radius:6px;margin-top:5px}
button{font-weight:600;cursor:pointer}button:hover{background:#edf5ff}button:first-child{background:#195baa;color:white}
button:disabled{opacity:.5}hr{margin:26px 0 0;border:none;border-top:1px solid #e4eaf1}
output{display:block;margin-top:14px;overflow-wrap:anywhere}output:empty{display:none}
</style>
<main><header><h1>图译 <small>TUYI</small></h1><b id="lock">连接中</b><span id="status"></span></header>
<form id="job">
<label id="drop">拖入图纸或点击选择 · Choose drawings<br><small id="names">DWG / DXF / ZIP</small>
<input hidden id="files" multiple type="file" accept=".dxf,.dwg,.zip"></label>
<div class="row">
<label>方向 · Direction<select name="mode"><option value="zh_to_en">中文 → English</option><option value="en_to_zh">English → 中文</option>
<option value="zh-Hans_to_ru">中文 → Русский</option><option value="zh-Hans_to_es">中文 → Español</option>
<option value="zh-Hans_to_vi">中文 → Tiếng Việt</option><option value="zh-Hans_to_de">中文 → Deutsch</option>
<option value="zh-Hans_to_ja">中文 → 日本語</option><option value="zh_to_fr">中文 → Français</option></select></label>
<label>词库 · Glossary<select id="packs" name="glossary"></select></label>
<label>排版 · Style<select name="style"><option>纯译文</option><option>原译对照</option><option>译原对照</option></select></label>
<label>附加 PDF<select name="appearance"><option value="">无 · None</option><option>黑白</option><option>彩色</option><option>Chrome</option></select></label>
</div><hr>
<div class="row">
<label>审校格式 · Extract<select name="format"><option value="xlsx">Excel</option><option value="json">JSON</option><option value="csv">CSV</option></select></label>
<label>回填文件 · Map<input type="file" id="map" accept=".xlsx,.csv,.json"></label>
<label hidden id="auth">API Token<input id="token" type="password" autocomplete="off"></label>
</div>
<div class="row"><button value="translate">翻译并下载 · Translate</button><button value="extract">导出审校表 · Extract</button><button value="apply">按审校表回填 · Apply</button></div>
<output id="msg" role="status"></output>
</form></main>
<script>
const el=id=>document.getElementById(id), drop=el('drop'), files=el('files'), job=el('job');
fetch('/api/v1/health').then(r=>r.json()).then(h=>{
 if(!h.ok)throw Error(h.error);
 el('auth').hidden=!h.auth_required;
 el('lock').textContent=h.offline?'离线锁定 · Offline':'联网可用 · Online';
 el('status').textContent='v'+h.version+'  /  ODA '+(h.oda_available?'已安装':'未安装 · DXF only')+'  /  '+h.provider+'  /  '+h.glossaries.join(', ');
 for(const name of h.glossaries)el('packs').add(new Option(name,name));
}).catch(e=>el('lock').textContent=e.message);
files.onchange=()=>el('names').textContent=Array.from(files.files,f=>f.name).join(' · ')||'DWG / DXF / ZIP';
drop.ondragover=e=>{e.preventDefault();drop.classList.add('active')};
drop.ondragleave=()=>drop.classList.remove('active');
drop.ondrop=e=>{e.preventDefault();drop.ondragleave();files.files=e.dataTransfer.files;files.onchange()};
job.onsubmit=async e=>{
 e.preventDefault();
 const action=e.submitter.value, data=new FormData(job), msg=el('msg'), headers={};
 if(!files.files.length)return msg.textContent='请选择图纸 · Choose drawings';
 for(const file of files.files)data.append('file',file);
 if(action==='apply'){
  if(!el('map').files.length)return msg.textContent='请选择审校表 · Choose map';
  data.append('map',el('map').files[0]);
 }
 if(data.get('appearance'))data.set('with_pdf','1');
 if(el('token').value)headers.Authorization='Bearer '+el('token').value;
 const busy=value=>job.querySelectorAll('button').forEach(b=>b.disabled=value);
 busy(true);msg.textContent='处理中 · Working…';
 try{
  const r=await fetch('/api/v1/'+action,{method:'POST',headers,body:data});
  if(!r.ok)throw Error((await r.json()).error);
  const a=document.createElement('a'), disposition=r.headers.get('Content-Disposition')||'';
  a.download=decodeURIComponent(disposition.split("UTF-8''")[1]||'terms.json');
  a.href=URL.createObjectURL(await r.blob());a.click();setTimeout(()=>URL.revokeObjectURL(a.href),30000);
  msg.textContent='下载 · '+a.download;
 }catch(err){msg.textContent=err.message}finally{busy(false)}
};
</script></html>"""
