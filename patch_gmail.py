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


def swap(start, end, new):
    global s
    a = s.find(start)
    b = s.find(end, a) if a >= 0 else -1
    if a < 0 or b < 0:
        stop("joy topilmadi: " + start)
    s = s[:a] + new + s[b:]


# 1) loadMail: har bir so'rov alohida, xatolar ko'rinadi
swap("async function loadMail()", "\n", '''async function loadMail(){
  D.mailErr="";
  try{const a=await api("/accounts");D.accounts=a.accounts;D.cfg=a.configured}catch(e){D.mailErr="accounts: "+e.message}
  try{D.mail=(await api("/inbox")).emails}catch(e){D.mailErr+=(D.mailErr?", ":"")+"inbox: "+e.message}
  if(U.page==="mail"||U.page==="dash")render()}''')

# 2) addGmail: haqiqiy havola oynasi, ulanganini o'zi aniqlaydi
swap("async function addGmail()", "\n\n/* ---- blocks ---- */", '''function watchAccounts(before){let n=0;const iv=setInterval(async()=>{n++;
  try{const a=await api("/accounts");if(a.accounts.length>before){clearInterval(iv);D.accounts=a.accounts;$$(".ov").forEach(x=>x.remove());toast("Gmail connected: "+a.accounts[a.accounts.length-1].email);loadMail()}}catch(e){}
  if(n>60)clearInterval(iv)},3000)}
async function addGmail(){if(!inTg)return toast("Demo: open the app inside Telegram to add Gmail");
  let r;try{r=await api("/accounts/connect")}catch(e){return toast("Google isn’t set up on the server ("+e.message+")")}
  const before=D.accounts.length;
  const o=modal(`<h3>Connect Gmail</h3><p class="sub">Tap the button, sign in with the Gmail you want to add, then come back here. This window will update by itself.</p><p><a class="btn wide" id="gl" href="${esc(r.url)}" target="_blank" rel="noopener">Continue with Google</a></p><div class="mf"><button class="btn o" data-close>Close</button></div>`);
  o.querySelector("#gl").onclick=e=>{if(tg&&tg.openLink){e.preventDefault();tg.openLink(r.url)}watchAccounts(before)}}''')

# 3) Mail sahifasi: Refresh tugmasi va xato xabari
rep('D.accounts.length&&D.cfg?btn("plus","Add Gmail","addgmail"):"")+body}',
    '(D.accounts.length&&D.cfg?btn("plus","Add Gmail","addgmail"):"")+btn("","Refresh","refresh","o"))+(D.mailErr?`<div class="card" style="margin-bottom:14px"><span class="st bad">Couldn’t load mail data (${esc(D.mailErr)})</span></div>`:"")+body}')
rep("addgmail:addGmail,", 'addgmail:addGmail,refresh:()=>{toast("Refreshing…");loadMail()},')
rep("U.page=p;try{history.replaceState", 'U.page=p;if(p==="mail"&&inTg)loadMail();try{history.replaceState')
rep("/* ---- FINAL OVERRIDES (must stay last) ---- */",
    "/* ---- FINAL OVERRIDES (must stay last) ---- */\na.btn{text-decoration:none;justify-content:center}")

shutil.copy(P, "webapp/index.backup.html")
open(P, "w", encoding="utf-8").write(s)
print("TAYYOR: 7 ta o'zgarish kiritildi. Zaxira nusxa: webapp/index.backup.html")