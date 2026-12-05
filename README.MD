# Personal AI Secretary Bot

Telegram bot va Mini App ko‘rinishidagi shaxsiy AI kotib. Ovozli yoki matnli buyruqni tushunadi, vazifa va uchrashuvlarni boshqaradi, kunlik reja tuzadi, Gmail xatlarini saralaydi va javob qoralamalarini tayyorlaydi.

## Imkoniyatlar

- **Ovozli va matnli buyruqlar.** «Ertaga soat 10 da IELTS darsim borligini eslat» kabi gaplarni AI tushunib, vazifa yoki uchrashuv yaratadi.
- **Vazifalar:** yaratish, o‘zgartirish, bajarildi deb belgilash, o‘chirish (o‘chirishdan oldin tasdiq so‘raydi).
- **Uchrashuvlar:** to‘qnashuvni tekshiradi, Google Calendar bilan sinxronlanadi.
- **Eslatmalar:** muddat kelganda va uchrashuvdan oldin xabar yuboradi. «Bajarildi» va «+10 daqiqa» tugmalari bor.
- **Kunlik xabarlar:** 08:00 da reja, 12:00 da muddati o‘tganlar, 21:00 da kun xulosasi, yakshanba 20:00 da haftalik hisobot.
- **Gmail:** bir nechta akkaunt ulash mumkin, o‘qilmagan xatlarni saralaydi, javob **qoralamasini** tayyorlaydi. Hech qachon o‘zi xat yubormaydi.
- **Xotira:** doimiy odatlarni eslab qoladi («darsim har dushanba 10:00»).
- **Mini App:** dashboard, vazifalar, kalendar, tahlil, pochta, AI chat (matn va ovoz), sozlamalar. Kun/tun rejimi va 72 ta dizayn.
- **Ro‘yxatdan o‘tish oynasi** va chatdagi **Open** tugmasi.

## Texnologiyalar

| Qism | Texnologiya |
|---|---|
| Bot | Python 3.11+, Aiogram 3 |
| Server | FastAPI + Uvicorn |
| AI (matn, ovoz) | Google Gemini (API kalit AI Studio’dan) |
| Baza | SQLite (PostgreSQL’ga o‘tish mumkin) |
| Rejalashtirish | APScheduler |
| Kalendar va pochta | Google Calendar API, Gmail API |
| Mini App | Bitta HTML fayl (build kerak emas) |

## Loyiha tuzilmasi

```
secretary-bot/
├── main.py              # server, bot va rejalashtiruvchini ishga tushiradi
├── requirements.txt
├── .env                 # maxfiy kalitlar (hech kimga bermang)
├── secretary.db         # baza (birinchi ishga tushganda yaratiladi)
├── webapp/
│   └── index.html       # Mini App
└── app/
    ├── config.py        # .env sozlamalari
    ├── db.py            # jadvallar
    ├── services.py      # vazifa, uchrashuv, xotira amallari
    ├── timeutil.py      # vaqt zonasi yordamchilari
    ├── tools.py         # AI vositalari (agent nimalarni qila oladi)
    ├── agent.py         # AI agent sikli va suhbat xotirasi
    ├── llm.py           # Gemini bilan aloqa, ovozni matnga aylantirish
    ├── gapi.py          # Google OAuth, Calendar, Gmail
    ├── crypto.py        # tokenlarni shifrlash
    ├── scheduler.py     # eslatmalar va kunlik xabarlar
    ├── bot.py           # Telegram buyruqlari
    └── api.py           # Mini App uchun API
```

## 1. O‘rnatish (Windows, PowerShell)

Python 3.11 yoki yangiroq kerak.

```powershell
cd C:\Users\user\Desktop\secretary-bot
python -m venv env
.\env\Scripts\activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Har yangi terminalda avval `.\env\Scripts\activate` ni bajaring (qator boshida `(env)` chiqishi kerak).

## 2. Kalitlar

### Telegram bot tokeni

1. Telegram’da `@BotFather` → `/newbot`.
2. Nom va username bering (username `bot` bilan tugashi kerak).
3. Berilgan tokenni nusxalang.

### Gemini kaliti

1. aistudio.google.com ga Google akkaunt bilan kiring.
2. **Get API key** orqali kalit yarating.
3. Bepul tarifda so‘rovlar soni cheklangan. Bepul tarifda ma’lumotlar Google tomonidan mahsulotni yaxshilash uchun ishlatilishi mumkin, shuning uchun nozik ma’lumot yozmang.

### Shifrlash kaliti (`TOKEN_KEY`)

Google tokenlarini bazada shifrlab saqlash uchun:

```powershell
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

## 3. `.env` fayli

`secretary-bot` papkasida `.env` nomli fayl yarating (kengaytmasiz, tirnoqsiz, qiymat atrofida bo‘sh joysiz):

```
BOT_TOKEN=123456789:AAH...
GEMINI_API_KEY=AIza...
GEMINI_MODEL=gemini-2.5-flash
DATABASE_URL=sqlite+aiosqlite:///./secretary.db
DEFAULT_TZ=Asia/Tashkent
TELEGRAM_PROXY=
PUBLIC_URL=https://sizning-manzil.ngrok-free.dev
GOOGLE_CLIENT_ID=
GOOGLE_CLIENT_SECRET=
TOKEN_KEY=
```

| O‘zgaruvchi | Ma’nosi |
|---|---|
| `BOT_TOKEN` | BotFather bergan token |
| `GEMINI_API_KEY` | Gemini kaliti |
| `GEMINI_MODEL` | Model nomi. `model not found` xatosi chiqsa, AI Studio’dagi joriy Flash modeliga almashtiring |
| `DATABASE_URL` | Baza manzili. PostgreSQL uchun `postgresql+asyncpg://...` |
| `DEFAULT_TZ` | Yangi foydalanuvchilar uchun standart vaqt zonasi |
| `TELEGRAM_PROXY` | Telegram bloklangan bo‘lsa proxy manzili, aks holda bo‘sh |
| `PUBLIC_URL` | Serveringizning ochiq **https** manzili, oxirida `/` siz. Mini App, Open tugmasi va Google ulash shunga bog‘liq |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | Google OAuth (pastdagi 5-bo‘lim). Google kerak bo‘lmasa bo‘sh qoldiring |
| `TOKEN_KEY` | Shifrlash kaliti (yuqorida yaratilgan) |

`.env` ni hech kimga yubormang va GitHub’ga yuklamang. Kalit oshkor bo‘lsa, darhol yangisini oling (BotFather’da `/revoke`, boshqalarida kalitni o‘chirib qayta yarating).

## 4. Ishga tushirish

Mini App faqat **https** orqali ochiladi, shuning uchun kompyuteringizni internetga ochadigan tunnel kerak. Ikkita terminal ochiq turishi shart.

**1-terminal: tunnel (ngrok)**

```powershell
.\ngrok http 8000
```

`ngrok.exe` turgan papkadan ishga tushiring. Birinchi marta `ngrok config add-authtoken <TOKEN>` kerak (token ngrok.com dashboard’idagi *Your Authtoken* bo‘limida). Chiqqan `Forwarding` qatoridagi `https://...` manzilni `.env` dagi `PUBLIC_URL` ga yozing.

**2-terminal: server va bot**

```powershell
cd C:\Users\user\Desktop\secretary-bot
.\env\Scripts\activate
python -m uvicorn main:app --port 8000
```

Terminalda quyidagilar chiqishi kerak:

```
Bot ulandi: @sizning_username
Open tugmasi o‘rnatildi: https://.../app/
Application startup complete.
```

`.env` ni o‘zgartirsangiz, serverni `Ctrl+C` bilan to‘xtatib qayta ishga tushiring.

**Tekshirish:**

- `https://<manzil>/health` → `{"ok":true}`
- `https://<manzil>/docs` → API ro‘yxati (`/api/accounts`, `/api/register` va boshqalar bo‘lishi kerak)
- `https://<manzil>/app/` → Mini App **demo rejimda** (namunaviy ma’lumotlar bilan)
- Telegram’da botga `/start`

ngrok bepul manzili o‘zgarsa (`.env` dagi `PUBLIC_URL` eskirsa), `.env` ni yangilab serverni qayta ishga tushiring. Server har ishga tushganda Open tugmasini yangi manzilga o‘zi o‘rnatadi. Google ulagan bo‘lsangiz, Google Cloud’dagi redirect URI ni ham yangilash kerak.

## 5. Open tugmasi va ro‘yxatdan o‘tish

- Bot chatida yozish maydoni yonida ko‘k **Open** tugmasi paydo bo‘ladi (server ishga tushganda o‘rnatiladi). Ko‘rinmasa, chatni yopib qayta oching.
- `/start` va `/app` xabarlarida ham **Open** tugmasi bor.
- Yangi foydalanuvchi Mini App’ni birinchi ochganda **ro‘yxatdan o‘tish oynasi** chiqadi: to‘liq ism, telefon (ixtiyoriy) va vaqt zonasi. Zona brauzerdan avtomatik aniqlanadi. Saqlangach bot chatiga tasdiq xabari keladi.
- Sinash uchun oynani qayta ko‘rish: botga `/unregister` yozib, **Open** ni bosing.
- Demo rejimda (brauzerda `/app/`) oyna bir marta chiqadi. Qayta ko‘rish uchun brauzer saqlagan ma’lumotni (localStorage) tozalang.

## 6. Google Calendar va Gmail ulash

Bir martalik sozlash (Google Cloud menyu nomlari vaqt o‘tishi bilan o‘zgarishi mumkin):

1. console.cloud.google.com → yangi loyiha.
2. **APIs & Services → Library**: **Google Calendar API** va **Gmail API** ni yoqing.
3. **OAuth consent screen / Google Auth Platform**: tur **External**, ilova nomi va emailingizni kiriting.
4. **Test users** ga o‘z Gmail manzillaringizni qo‘shing. Qo‘shilmagan manzil `403 access_denied` xatosini oladi. Keyinroq boshqa Gmail qo‘shmoqchi bo‘lsangiz, uni ham shu ro‘yxatga kiriting.
5. **Credentials → Create credentials → OAuth client ID → Web application**.
6. **Authorized redirect URI** ga aynan shuni qo‘shing:
   ```
   https://<PUBLIC_URL manzili>/auth/google/callback
   ```
   Manzilni bot ko‘radigan ko‘rinishda ko‘rish: `python -c "from app import gapi; print(gapi.redirect_uri())"`
7. Client ID va secret’ni `.env` ga yozing, serverni qayta ishga tushiring.

Ulash: botda `/connect` → tugmani **oddiy brauzerda** oching → Google akkaunt tanlang. «Google bu ilovani tekshirmagan» ogohlantirishi o‘z ilovangiz uchun normal: **Advanced → Go to ... (unsafe)**. Boshqa Gmail qo‘shish uchun `/connect` ni qayta bosing yoki Mini App’dagi **Mail → Add Gmail** tugmasidan foydalaning.

Bilib qo‘ying:

- Ilova «Testing» holatida bo‘lsa, Google ruxsatni odatda **7 kundan keyin** bekor qiladi. Shunda pochta bo‘sh qoladi va `/connect` ni qayta bosish kerak.
- Calendar birinchi ulangan akkaunt bilan ishlaydi. Gmail barcha akkauntlardan o‘qiydi.
- Gmail ruxsatlari qoralama yaratishga yetadi, xat yuborishni bot qilmaydi.

## 7. Bot buyruqlari

| Buyruq | Vazifasi |
|---|---|
| `/start` | Boshlash. Ro‘yxatdan o‘tmaganlarga Open tugmasi chiqadi |
| `/app` | Mini App’ni ochish (Open tugmasi) |
| `/plan` | Bugungi reja |
| `/plan kech` | Kun xulosasi |
| `/connect` | Google akkaunt ulash (qayta bosib yana qo‘shish mumkin) |
| `/disconnect` | Barcha Google akkauntlarni uzish |
| `/me` | Holat: vaqt zonasi, vazifalar soni, ulangan Google akkauntlar |
| `/timezone` | Vaqt zonasini o‘zgartirish, masalan `/timezone Asia/Samarkand` |
| `/unregister` | Sinash uchun ro‘yxatdan o‘tish oynasini qayta ko‘rsatish |
| `/help` | Yordam |

Oddiy matn yoki ovozli xabar yozing, AI o‘zi tushunadi. Misollar:

- «Ertaga soat 10 da IELTS darsim borligini eslat»
- «Juma kuni 15:00 da Aziz bilan uchrashuv»
- «Aziz bilan uchrashuvni 16:00 ga ko‘chir»
- «Pochtamni ko‘r» / «Birinchi xatga rahmat deb javob yoz»
- «Mening darsim har dushanba 10:00 da» (eslab qoladi)

## 8. Mini App sahifalari

Dashboard, Tasks, Calendar, Analytics, Mail, AI Chat (matn va mikrofon), Settings, Help. Yuqoridagi quyosh/oy tugmasi kun va tun rejimini almashtiradi (Settings’da **Auto** ham bor). Mini App interfeysi ingliz tilida.

**AI Chat’da ovoz:** mikrofon tugmasini bosib gapiring va yana bosing. Telegram’ning ba’zi versiyalarida mikrofon ruxsati bloklanishi mumkin, shunda ilova buni aytadi va botga oddiy ovozli xabar yuborish ishlaydi.

## 9. Yangilash

Yangilanishlar odatda ikki turda keladi. Avval zaxira nusxa oling:

```powershell
Copy-Item app app_backup -Recurse
Copy-Item webapp\index.html webapp\index.manual-backup.html
```

**Server fayllari (zip):** `backend_update_v2.zip` ni `secretary-bot` papkasiga oching, mavjud fayllarni almashtiring. U ichida `main.py` va `app/` papkasidagi `agent.py`, `api.py`, `bot.py`, `db.py`, `gapi.py`, `llm.py` bor.

```powershell
Expand-Archive -Path "$env:USERPROFILE\Downloads\backend_update_v2.zip" -DestinationPath . -Force
```

Keyin serverni qayta ishga tushiring. Baza o‘zi yangilanadi (yangi ustun va jadvallar qo‘shiladi, ma’lumotlar yo‘qolmaydi). Google’ni eski versiyada ulagan bo‘lsangiz, `/connect` ni qayta bosing.

**Mini App tuzatishlari (skriptlar):** `patch_*.py` faylini `secretary-bot` papkasiga qo‘ying va ishga tushiring. Skript `webapp\index.html` ni o‘zi o‘zgartiradi va zaxira nusxa qoldiradi. Moslik topilmasa, hech narsani o‘zgartirmasdan to‘xtaydi.

```powershell
python patch_gmail.py       # Mail: Connect Gmail oynasi, Refresh, xatolarni ko‘rsatish
python patch_register.py    # ro‘yxatdan o‘tish oynasi
python patch_mailtags.py    # pochta: AI xatlarni Urgent/Important/Normal ga saralaydi
python patch_repeat.py      # takrorlanuvchi uchrashuvlar (har kuni/hafta/oy)
```

Har skript bir marta ishlatiladi, ikkinchi marta ishga tushirsangiz to‘xtaydi. Bu normal.

## 10. Muammolarni hal qilish

| Xato | Sababi va yechimi |
|---|---|
| `ModuleNotFoundError: No module named 'aiogram'` | Virtual muhit yoqilmagan yoki paketlar o‘rnatilmagan. `.\env\Scripts\activate`, so‘ng `python -m pip install -r requirements.txt` |
| `ClientConnectorDNSError ... api.telegram.org` | Kompyuter Telegram’ga ulana olmayapti. DNS’ni `8.8.8.8` / `1.1.1.1` ga o‘zgartiring, VPN yoqing yoki `TELEGRAM_PROXY` ni to‘ldiring |
| `ERR_NGROK_3200 ... is offline` | ngrok ishlamayapti. `.\ngrok http 8000` ni qayta ishga tushiring, manzil o‘zgargan bo‘lsa `.env` ni yangilang |
| `"ngrok" не является внутренней или внешней командой` | Buyruq oldiga `.\` qo‘ying va `ngrok.exe` turgan papkada ishga tushiring |
| Brauzerda `{"detail":"Not Found"}` | Bosh sahifa yo‘q, bu normal. `/health`, `/docs` yoki `/app/` ni oching |
| Bot xabarga javob bermaydi | Terminaldagi xatoni o‘qing. `Conflict: terminated by other getUpdates` bo‘lsa, bot ikki joyda ishlayapti, boshqa terminallarni yoping |
| Bot «Xatolik yuz berdi» desa | Terminalda `Agent xatosi` tagidagi xatoga qarang. `404 model not found` bo‘lsa `GEMINI_MODEL` ni almashtiring, `429` bo‘lsa bepul limit tugagan, biroz kuting |
| Mini App’da `accounts: 404` | Server fayllari yangilanmagan. `backend_update_v2.zip` ni o‘rnating |
| Google: `redirect_uri_mismatch` | Google Cloud’dagi redirect URI `gapi.redirect_uri()` bergan manzil bilan harfma-harf bir xil emas. Oxirida ortiqcha `/` bo‘lmasin |
| Google: `Error 403: access_denied` | Gmail manzilingiz **Test users** ro‘yxatida yo‘q |
| Google: `400 Bad Request` | Havolani Telegram ichida emas, oddiy/inkognito brauzerda oching. Eski havolani qayta ochmang, `/connect` dan yangisini oling |
| Pochta bo‘sh, avval ishlagan edi | Ruxsat muddati tugagan (Testing holatida ~7 kun). `/connect` ni qayta bosing |
| Telegram eski Mini App’ni ko‘rsatadi | Ilovani yoping va `/app` ni qayta yozib yangi tugmadan oching |

## 11. Xavfsizlik

- `.env` va `secretary.db` ni hech kimga bermang va GitHub’ga yuklamang (`.gitignore` ga qo‘shing).
- Google tokenlari `TOKEN_KEY` bilan shifrlangan holda saqlanadi.
- Mini App so‘rovlari Telegram imzosi (`initData`) bilan tekshiriladi.
- Bot xatni hech qachon avtomatik yubormaydi, faqat Gmail Drafts’ga qoralama saqlaydi.
- Xat matnidagi ko‘rsatmalar AI uchun faqat ma’lumot sifatida qaraladi.

## 12. Doimiy ishlashi uchun (Render)

Kompyuter o‘chsa, bot ham to‘xtaydi. Doimiy ishlashi uchun serverga joylashtiring.

1. Kodni GitHub’ga yuklang (`.env` va `.db` siz).
2. **Baza:** SQLite o‘rniga **PostgreSQL** ishlating (masalan Neon’ning bepul bazasi). Render’da fayl har deploy va qayta ishga tushishda o‘chadi, SQLite’da esa foydalanuvchilar, vazifalar va Google ulanishlari yo‘qolardi. `DATABASE_URL=postgresql+asyncpg://user:parol@host/db?ssl=require`
3. render.com → **Web Service**. Build: `pip install -r requirements.txt`. Start: `uvicorn main:app --host 0.0.0.0 --port $PORT`. Settings → **Health Check Path**: `/health`.
4. **Environment** bo‘limiga `.env` qiymatlarini kiriting va qo‘shimcha ikkitasini:
   ```
   PUBLIC_URL=https://sizning-xizmat.onrender.com
   USE_WEBHOOK=true
   ```
   `USE_WEBHOOK=true` faqat Render’da qo‘yiladi. Kompyuteringizdagi `.env` ga yozmang.
5. Google Cloud’dagi redirect URI’ni Render manziliga almashtiring: `https://<manzil>/auth/google/callback`.
6. Faqat **bitta nusxa** ishlashi kerak (Render’da 1 instance, kompyuteringizda server o‘chiq).

**Nega webhook?** Polling rejimida ikkita nusxa bir vaqtda ishlasa, Telegram `Conflict: terminated by other getUpdates request` xatosini beradi (Render yangi versiyani ishga tushirganda eski nusxa bir necha soniya ishlab turadi). Webhook rejimida Telegram xabarni serverga o‘zi yuboradi va bu xato bo‘lmaydi.

**Bepul tarifda xizmat «uxlab» qoladi.** Render bepul xizmatlari bir muddat tashqaridan so‘rov kelmasa o‘chib qoladi (log shuni tasdiqlaydi: xizmat ishga tushgandan taxminan 15 daqiqa o‘tib to‘xtagan). Telegram’dan olinadigan polling bu hisobga kirmaydi. Uxlagan xizmatda eslatmalar ham ketmaydi. Yechim: bepul uptime-monitor (UptimeRobot yoki cron-job.org) ochib, `https://<manzil>/health` ga har 5 daqiqada so‘rov yuborishni sozlang. Render bepul soatlari va qoidalarini o‘zingiz tekshiring, ular o‘zgarishi mumkin.

**Kompyuterda sinash uchun** alohida test bot yarating (BotFather’da ikkinchi bot) va uning tokenini lokal `.env` ga yozing. Aks holda lokal server ishga tushganda Render’dagi webhook’ni o‘chirib yuboradi.

**Netlify kerak emas.** Netlify statik sayt uchun, Python bot serveri u yerda ishlamaydi. Mini App ham, API ham bitta manzildan (Render) xizmat qiladi.

## Cheklovlar va rejalar

- Takrorlanuvchi uchrashuvlar (`patch_repeat.py`) keyingi 8 ta (ko‘pi bilan 12 ta) marta uchun alohida yaratiladi. Muddat tugagach «yana 8 hafta qo‘sh» deb so‘rang. Bitta uchrashuvni o‘chirsangiz, faqat o‘sha marta o‘chadi.
- Xatlarni saralash (`patch_mailtags.py`) bepul Gemini limitidan foydalanadi: har bir xat uchun AI faqat bir marta chaqiriladi, natija server qayta ishga tushguncha eslab qolinadi.
- Kunlik xabar vaqtlari (08:00, 21:00) hamma uchun bir xil.
- Migratsiyalar uchun Alembic hali yo‘q: yangi ustunlar avtomatik qo‘shiladi, ustunni o‘chirish yoki nomini o‘zgartirish qo‘lda bajariladi.