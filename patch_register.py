import shutil
import sys

P = "webapp/index.html"
s = open(P, encoding="utf-8").read()


def stop(msg):
    sys.exit("TO'XTADI, fayl o'zgartirilmadi: " + msg)


def rep(old, new):
    global s
    n = s.count(old)
    if n != 1:
        stop(f"{n} ta moslik topildi (1 ta kerak): {old[:70]}")
    s = s.replace(old, new)


CSS = """
/* ---- registration window ---- */
.ov.reg{background:rgba(0,0,0,.55)}
.regm{width:min(100%,440px);max-height:92vh;overflow:auto;text-align:center}
.regm h3{margin:10px 0 4px;font-size:24px}
.regm label{display:block;text-align:left;font-size:13px;color:var(--mut);margin-top:6px}
.regm .err{color:#e5484d;min-height:22px;font-size:13px;text-align:left}
"""

JS = r'''/* ---- registration ---- */
const TZS=["Asia/Tashkent","Asia/Samarkand","Asia/Almaty","Asia/Dubai","Europe/Moscow","Europe/Istanbul","Europe/London","Europe/Berlin","America/New_York","America/Los_Angeles","Asia/Tokyo","Asia/Seoul"];
function setName(n){nm=n;const a=$("#top .me .av"),b=$("#top .nm b");if(a)a.textContent=(n[0]||"U").toUpperCase();if(b)b.textContent=n}
function regWindow(me){
  let tz=me.tz||"Asia/Tashkent";
  try{const d=Intl.DateTimeFormat().resolvedOptions().timeZone;if(d)tz=d}catch(e){}
  const zones=[...new Set([tz,...TZS])];
  const first=me.full_name||[u.first_name,u.last_name].filter(Boolean).join(" ");
  const o=document.createElement("div");o.className="ov reg";
  o.innerHTML=`<div class="mod regm"><div class="orb2 bot"><span class="eye"><b></b></span><span class="eye"><b></b></span><span class="smile"></span></div><h3>Welcome!</h3><p class="sub">Create your profile to start using your assistant.</p><label for="rn">Full name</label><input id="rn" value="${esc(first)}" placeholder="Your name" autocomplete="name"><label for="rp">Phone (optional)</label><input id="rp" type="tel" placeholder="+998 90 123 45 67" autocomplete="tel"><label for="rz">Time zone</label><select id="rz">${zones.map(z=>`<option value="${esc(z)}"${z===tz?" selected":""}>${esc(z.replace("_"," "))}</option>`).join("")}</select><div class="err" id="re"></div><button class="btn wide" id="rg">Create account</button></div>`;
  document.body.append(o);
  const go2=async()=>{
    const full_name=o.querySelector("#rn").value.trim(),phone=o.querySelector("#rp").value.trim(),tz2=o.querySelector("#rz").value,er=o.querySelector("#re"),b=o.querySelector("#rg");
    if(full_name.length<2){er.textContent="Please enter your name";return}
    if(phone&&!/^\+?[\d\s()-]{7,20}$/.test(phone)){er.textContent="That phone number looks invalid";return}
    er.textContent="";b.disabled=true;
    if(inTg){try{await api("/register",{method:"POST",body:JSON.stringify({full_name,phone,tz:tz2})})}catch(e){er.textContent="Couldn’t save, please try again ("+e.message+")";b.disabled=false;return}}
    else{try{localStorage.setItem("demo_reg","1")}catch(x){}}
    setName(full_name);o.remove();toast("Welcome, "+full_name.split(" ")[0]+"!");load()};
  o.querySelector("#rg").onclick=go2;
  o.addEventListener("keydown",e=>{if(e.key==="Enter")go2()});
  o.querySelector("#rn").focus();
}
async function boot(){
  if(!inTg){let seen=null;try{seen=localStorage.getItem("demo_reg")}catch(e){}load();if(!seen)regWindow({});return}
  try{const me=await api("/me");if(me.full_name)setName(me.full_name);if(!me.registered){regWindow(me);return}}catch(e){}
  load()}
'''

rep("</style>", CSS + "</style>")
rep('const u=tg&&tg.initDataUnsafe&&tg.initDataUnsafe.user||{},nm=u.first_name||"User";',
    'const u=tg&&tg.initDataUnsafe&&tg.initDataUnsafe.user||{};let nm=u.first_name||"User";')
rep('shell();apply();go(location.hash.slice(1)||"dash");load();queueLook(LX,LY);',
    JS + 'shell();apply();go(location.hash.slice(1)||"dash");queueLook(LX,LY);boot();')

shutil.copy(P, "webapp/index.backup2.html")
open(P, "w", encoding="utf-8").write(s)
print("TAYYOR: ro'yxatdan o'tish oynasi qo'shildi. Zaxira nusxa: webapp/index.backup2.html")