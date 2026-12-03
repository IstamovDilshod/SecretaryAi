import json
import pathlib
import sys
import urllib.error
import urllib.request


def load_env(path=".env"):
    data = {}
    f = pathlib.Path(path)
    if not f.exists():
        return data
    for line in f.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        data[k.strip()] = v.strip().strip('"').strip("'")
    return data


def first(env, names):
    for n in names:
        if env.get(n):
            return env[n]
    return None


env = load_env()
token = first(env, ["BOT_TOKEN", "TELEGRAM_BOT_TOKEN", "TELEGRAM_TOKEN", "TOKEN"])
url = (sys.argv[1] if len(sys.argv) > 1 else None) or first(
    env, ["WEBAPP_URL", "WEB_APP_URL", "WEBAPP", "PUBLIC_URL", "BASE_URL"]
)

if not token:
    sys.exit(".env ichida bot tokeni topilmadi (BOT_TOKEN). Nomini tekshiring.")
if not url or not url.startswith("https://"):
    sys.exit("HTTPS manzil kerak. Masalan: python setup_menu.py https://abc.trycloudflare.com")
url = url.rstrip("/")

COMMANDS = [
    {"command": "start", "description": "Botni ishga tushirish"},
    {"command": "app", "description": "Ilovani ochish"},
    {"command": "plan", "description": "Bugungi reja"},
    {"command": "connect", "description": "Google hisobini ulash"},
    {"command": "timezone", "description": "Vaqt mintaqasini sozlash"},
]


def call(method, payload):
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/{method}",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return json.loads(e.read().decode("utf-8"))


print("Buyruqlar:", call("setMyCommands", {"commands": COMMANDS}).get("ok"))
res = call(
    "setChatMenuButton",
    {"menu_button": {"type": "web_app", "text": "Ilova", "web_app": {"url": url}}},
)
print("Menyu tugmasi:", res.get("ok"), res.get("description", ""))
print("Tayyor. Telegram'da botni oching, yozish maydoni yonida 'Ilova' tugmasi chiqadi.")