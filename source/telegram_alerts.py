"""Private, explicitly paired text notifications. Prototype, not emergency delivery."""
import json, os, re, secrets, urllib.request, urllib.parse, ssl
from pathlib import Path
import tempfile
CONFIG = Path.home() / "Library/Application Support/VIGIE/telegram.json"

def api(token, method, data=None):
    if not re.fullmatch(r"[0-9]+:[A-Za-z0-9_-]{20,}", token):
        raise ValueError("Jeton Telegram invalide")
    if method not in ("getUpdates", "sendMessage"):
        raise ValueError("Méthode non autorisée")
    encoded = urllib.parse.urlencode(data or {}).encode()
    req = urllib.request.Request("https://api.telegram.org/bot" + token + "/" + method, data=encoded)
    # Never log request URL or exception content: the token is part of it.
    with urllib.request.urlopen(req, timeout=12, context=ssl.create_default_context()) as response:
        payload = json.load(response)
    if not payload.get("ok"):
        raise RuntimeError("Telegram a refusé la demande")
    return payload["result"]

def pairing_code():
    return "FALL-" + str(secrets.randbelow(90000000)+10000000)

def paired_chats(token, code):
    updates=api(token,"getUpdates",{"limit":100,"timeout":0,"allowed_updates":json.dumps(["message"])})
    found={}
    for update in updates:
        msg=update.get("message",{})
        chat=msg.get("chat",{})
        if chat.get("type")=="private" and msg.get("text","").strip()==code and isinstance(chat.get("id"),int):
            found[chat["id"]]=str(chat.get("first_name","Destinataire"))[:60]
    return found

def send_all(token, ids, text):
    sent=0
    for chat_id in ids:
        try:
            api(token,"sendMessage",{"chat_id":int(chat_id),"text":text})
            sent+=1
        except Exception:
            pass
    return sent,len(ids)

def load_settings():
    try:
        data=json.loads(CONFIG.read_text())
        token=str(data.get("token",""))
        chats={int(k):str(v) for k,v in data.get("chats",{}).items()}
        if not re.fullmatch(r"[0-9]+:[A-Za-z0-9_-]{20,}",token):return "",{}
        return token,chats
    except (OSError,ValueError,TypeError):
        return "",{}

def save_settings(token,chats):
    CONFIG.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix=".telegram-",dir=CONFIG.parent)
    try:
        os.fchmod(fd,0o600)
        with os.fdopen(fd,"w") as f:
            json.dump({"token":token,"chats":chats},f)
        os.replace(tmp,CONFIG)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)

def send_photo(token, chat_id, jpeg, protect=True, caption="Fall Project — image au moment de la détection"):
    if not re.fullmatch(r"[0-9]+:[A-Za-z0-9_-]{20,}", token):
        raise ValueError("Jeton Telegram invalide")
    boundary="vigie-"+secrets.token_hex(16)
    parts=[]
    for name,value in (("chat_id",str(int(chat_id))),("caption",caption),("protect_content","true" if protect else "false"),("disable_notification","true")):
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode("utf-8"))
    parts.extend([f'--{boundary}\r\nContent-Disposition: form-data; name="photo"; filename="alerte.jpg"\r\nContent-Type: image/jpeg\r\n\r\n'.encode(),jpeg,f'\r\n--{boundary}--\r\n'.encode()])
    req=urllib.request.Request("https://api.telegram.org/bot"+token+"/sendPhoto",data=b"".join(parts),headers={"Content-Type":"multipart/form-data; boundary="+boundary})
    with urllib.request.urlopen(req,timeout=12,context=ssl.create_default_context()) as response:
        payload=json.load(response)
    if not payload.get("ok"):
        raise RuntimeError("Telegram a refusé la photo")

def send_photos(token,ids,jpeg,protect=True,caption="Fall Project — image au moment de la détection"):
    sent=0
    for chat_id in ids:
        try:
            send_photo(token,chat_id,jpeg,protect,caption)
            sent+=1
        except Exception:
            pass
    return sent,len(ids)
