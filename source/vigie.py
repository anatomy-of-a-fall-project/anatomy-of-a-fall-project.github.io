"""Fall Project prototype: local pose detection, NOT a medical or emergency device."""
import math
import datetime, sys, os, plistlib, fcntl
from pathlib import Path
from vigie_settings import BASE, PREFS, read, write, load_calibration, save_calibration, remove_calibration
import subprocess
from telegram_alerts import api, pairing_code, paired_chats, send_all, send_photos, load_settings, save_settings, CONFIG
import time
import threading
import queue
import tkinter as tk
from tkinter import ttk, messagebox
from collections import deque
import cv2
import mediapipe as mp
from PIL import Image, ImageTk, ImageDraw, ImageFont
import io
import pastel
from font_support import FONT_PATH, register_font, select_font
FONT_FAMILY="Fall Teletext"
from pastel import apply, BG, PAPER, INK, MUTED, LINE, MINT, PALETTE

class FallDetector:
    def __init__(self):
        self.reference = None
        self.pending = None
        self.samples = deque(maxlen=12)

    def update(self, pose, calibrate, now):
        if not pose:
            self.pending = None
            self.samples.clear()
            return "Vue insuffisante — impossible de conclure", "unknown", False
        shoulder, hip, ankle, angle = (pose[k] for k in ("shoulder","hip","ankle","angle"))
        if calibrate:
            if ankle is not None and shoulder is not None and angle is not None and ankle-shoulder > .18 and angle < 25:
                self.samples.append((ankle, ankle-shoulder))
                if len(self.samples) >= 8:
                    self.reference = tuple(sum(s[i] for s in self.samples)/len(self.samples) for i in range(2))
                    self.samples.clear()
                    self.pending = None
                    return "Référence enregistrée", "ready", True
            else:
                self.samples.clear()
            return "Restez debout, corps entier visible", "unknown", False
        if not self.reference:
            return "Calibrage nécessaire", "unknown", False
        floor, standing_height = self.reference
        # 2D estimate relative to the calibration, not physical floor height.
        limit = floor - .30 * standing_height
        # Ankles are optional after calibration. Count visible low points
        # of the trunk and upper legs, excluding hands and feet.
        low_points = sum(y >= limit for y in pose["core"])
        trunk_low = shoulder is not None and hip is not None and shoulder >= limit and hip >= limit
        horizontal = angle is not None and angle >= 55
        # If the person is partly obscured, three visible low points plus
        # a low shoulder and hip suffice even with missing ankles.
        # A horizontal trunk alone still qualifies if three distinct
        # reliable core landmarks are visible.
        candidate = trunk_low and (horizontal and len(pose["core"]) >= 3 or low_points >= 4)
        if candidate:
            if self.pending is None:
                self.pending = now
            if now - self.pending >= 2.0:
                return "CHUTE POTENTIELLE — vérifier immédiatement", "alert", False
            return "Plusieurs points proches du sol — analyse…", "warning", False
        self.pending = None
        if shoulder is None or hip is None or len(pose["core"]) < 3:
            return "Vue insuffisante — impossible de conclure", "unknown", False
        if ankle is None or pose["partial"]:
            return "Vue partielle — analyse du tronc active", "ready", False
        return "Analyse active — aucune alerte détectée", "ready", False

def extract_pose(landmarks, w, h):
    # A missing ankle must not invalidate an otherwise visible trunk.
    def point(i):
        p = landmarks[i]
        if p.visibility < .50 or not (0 <= p.x <= 1 and 0 <= p.y <= 1):
            return None
        return (p.x,p.y)
    def mid(a,b):
        pts=[p for p in (point(a),point(b)) if p is not None]
        if not pts:return None
        return tuple(sum(p[i] for p in pts)/len(pts) for i in range(2))
    s,p,a=mid(11,12),mid(23,24),mid(27,28)
    angle=None
    if s is not None and p is not None:
        dx,dy=(s[0]-p[0])*w,(s[1]-p[1])*h
        if math.hypot(dx,dy) >= .02*h:
            angle=math.degrees(math.atan2(abs(dx),abs(dy)+1e-8))
    core=[pt[1] for i in (0,11,12,23,24,25,26) if (pt:=point(i)) is not None]
    return {"shoulder":s[1] if s else None, "hip":p[1] if p else None,
            "ankle":a[1] if a else None, "angle":angle, "core":core,
            "partial":any(point(i) is None for i in (11,12,23,24,27,28))}

class App:
    def __init__(self, root):
        self.root=root
        root.title("Fall Project — 0.6.6")
        root.geometry("940x720")
        root.minsize(740,600)
        self.stop_event=threading.Event()
        self.calibration=threading.Event()
        self.messages=queue.Queue(maxsize=2)
        self.critical=queue.Queue()
        self.worker=None
        self.last_frame=0
        self.active=False
        self.last_kind=""
        self.photo=None
        self.prefs=read(PREFS)
        self.rtsp=tk.StringVar(value=str(self.prefs.get("rtsp","")))
        self.source=tk.StringVar(value="Eufy" if self.prefs.get("source")=="Eufy" else "Webcam")
        self.daily=tk.BooleanVar(value=self.prefs.get("daily",True) is True)
        self.login=tk.BooleanVar(value=self.prefs.get("login",False) is True)
        self.heartbeat_day=str(self.prefs.get("heartbeat_day",""))
        self.heartbeat_retry=0
        self.fault=False
        self.fault_retry=0
        self.fault_accepted=False
        self.calibrated=False
        self.healthy_since=None
        self.caffeine=None
        self.current_size=None
        self.current_source=None
        self.uncalibrated_since=None
        self.uncalibrated_notice=False
        token,chats=load_settings()
        self.token=tk.StringVar(value=token)
        self.chats=chats
        self.paired_token=token
        self.code=pairing_code()
        self.enabled=tk.BooleanVar(value=bool(chats and token and self.prefs.get("alerts") is True))
        self.photo_enabled=tk.BooleanVar(value=bool(chats and token and self.prefs.get("photos") is True))
        self.allow_screenshots=tk.BooleanVar(value=bool(chats and token and self.prefs.get("allow_screenshots") is True))
        self.tg_status=tk.StringVar(value="Telegram configuré" if chats else "Telegram non configuré")
        self.network_events=queue.Queue()
        self.network_busy=False
        self.last_remote=-1000
        apply(root)
        main=ttk.Frame(root,padding=(24,18));main.pack(fill="both",expand=True)
        header=ttk.Frame(main);header.pack(fill="x")
        brand=ttk.Frame(header);brand.pack(side="left")
        tk.Label(brand,text="FP",font=(FONT_FAMILY,22),background=MINT,foreground=INK,width=3,pady=4).pack(side="left",padx=(0,12))
        title=ttk.Frame(brand);title.pack(side="left")
        ttk.Label(title,text="ANATOMY OF A",style="Eyebrow.TLabel").pack(anchor="w")
        ttk.Label(title,text="FALL PROJECT",style="Title.TLabel").pack(anchor="w")
        ttk.Label(title,text="Détection locale de chute · V0.6.6",style="Muted.TLabel").pack(anchor="w")
        ttk.Button(header,text="Réglages",command=self.settings).pack(side="right",pady=8)
        self.status_card=tk.Frame(main,bg=PALETTE["unknown"][0],padx=16,pady=12)
        self.status_card.pack(fill="x",pady=(16,12))
        self.status=tk.Label(self.status_card,text="Analyse arrêtée",font=("Helvetica",17,"bold"),bg=PALETTE["unknown"][0],fg=PALETTE["unknown"][1],anchor="w",justify="left",wraplength=650)
        self.status.pack(fill="x")
        self.detail=tk.StringVar(value="Démarrez la caméra pour commencer.")
        self.detail_label=tk.Label(self.status_card,textvariable=self.detail,font=("Helvetica",11),bg=PALETTE["unknown"][0],fg=PALETTE["unknown"][1],anchor="w",justify="left",wraplength=650)
        self.detail_label.pack(fill="x",pady=(5,0))
        bar=ttk.Frame(main);bar.pack(fill="x",pady=(0,12))
        self.start_button=ttk.Button(bar,text="Démarrer l’analyse",command=self.toggle_start,style="Primary.TButton")
        self.start_button.pack(side="left")
        self.cal_button=ttk.Button(bar,text="Calibrer la caméra",command=self.calibrate,state="disabled")
        self.cal_button.pack(side="left",padx=8)
        camera=ttk.Frame(main,style="Card.TFrame",padding=(12,9))
        camera.pack(fill="both",expand=True)
        camera_header=ttk.Frame(camera,style="Card.TFrame");camera_header.pack(fill="x",pady=(0,8))
        ttk.Label(camera_header,text="CAMÉRA",style="CardHeading.TLabel").pack(side="left")
        ttk.Label(camera_header,textvariable=self.source,style="CardMuted.TLabel").pack(side="right")
        self.image=tk.Label(camera,bg="#EFEFEF",fg=MUTED,text="Caméra arrêtée",font=("Helvetica",15))
        self.image.pack(fill="both",expand=True)
        info=ttk.Frame(main,style="Card.TFrame",padding=(12,9));info.pack(fill="x",pady=(12,0))
        self.summary=tk.StringVar()
        ttk.Label(info,textvariable=self.summary,style="Card.TLabel",wraplength=650).pack(anchor="w")
        ttk.Label(info,textvariable=self.tg_status,style="CardMuted.TLabel",wraplength=650).pack(anchor="w",pady=(4,0))
        ttk.Label(main,text="ACTIVITÉ RÉCENTE",style="Section.TLabel").pack(anchor="w",pady=(10,4))
        self.log=tk.Listbox(main,height=3,bg=PAPER,fg=INK,selectbackground=MINT,selectforeground=INK,highlightthickness=1,highlightbackground=LINE,relief="flat",font=("Helvetica",11),activestyle="none")
        self.log.pack(fill="x")
        ttk.Label(main,text="Prototype : aucune garantie 24h/24. Ne remplace pas l’assistance humaine.",foreground="#444444",font=("Helvetica",10),wraplength=660).pack(anchor="w",pady=(8,0))
        self.root.protocol("WM_DELETE_WINDOW",self.close)
        self.update_summary()
        self.poll()
        if "--auto" in sys.argv and self.login.get():
            self.root.after(500,self.toggle_start)
    def update_summary(self):
        alert="alertes Telegram activées" if self.enabled.get() else "alertes Telegram désactivées"
        photo="photo activée" if self.photo_enabled.get() and self.enabled.get() else "photo désactivée"
        ref="calibrage mémorisé" if self.calibrated else "calibrage à vérifier"
        self.summary.set(f"{self.source.get()}   •   {ref}   •   {alert}   •   {photo}")
    def persist(self):
        self.prefs.update(source=self.source.get(),rtsp=self.rtsp.get().strip(),alerts=self.enabled.get(),
                          photos=self.photo_enabled.get(),allow_screenshots=self.allow_screenshots.get(),daily=self.daily.get(),login=self.login.get(),heartbeat_day=self.heartbeat_day)
        try:write(PREFS,self.prefs)
        except OSError:
            self.event("Réglages non enregistrés — vérifier l’espace disque")
        self.update_summary()
    def setting_toggle(self, parent, label, variable, command):
        row=ttk.Frame(parent)
        row.pack(fill="x",pady=3)
        status=tk.Label(row,font=("Helvetica",11,"bold"),width=11,anchor="e",bg=BG)
        status.pack(side="right",padx=(8,0))
        def refresh(*_):
            on=bool(variable.get())
            status.configure(text="ACTIVÉ" if on else "DÉSACTIVÉ",fg="#111111" if on else MUTED)
        check=ttk.Checkbutton(row,text=label,variable=variable,command=command)
        check.pack(side="left",fill="x",expand=True)
        watcher=variable.trace_add("write",refresh)
        def cleanup(event):
            if event.widget is row:
                variable.trace_remove("write",watcher)
        row.bind("<Destroy>",cleanup,add="+")
        refresh()
    def settings(self):
        win=tk.Toplevel(self.root);win.title("Réglages — Fall Project")
        win.configure(bg=BG)
        win.geometry("700x710");win.minsize(660,690)
        f=ttk.Frame(win,padding=18);f.pack(fill="both",expand=True)
        ttk.Label(f,text="CAMÉRA",style="Status.TLabel").pack(anchor="w")
        state="disabled" if self.active else "readonly"
        ttk.Combobox(f,textvariable=self.source,values=("Webcam","Eufy"),state=state).pack(fill="x",pady=6)
        ttk.Label(f,text="Adresse RTSP Eufy (gardée sur ce Mac)").pack(anchor="w")
        ttk.Entry(f,textvariable=self.rtsp,show="•",state="disabled" if self.active else "normal").pack(fill="x",pady=5)
        ttk.Label(f,text="NOTIFICATIONS",style="Status.TLabel").pack(anchor="w",pady=(12,4))
        ttk.Button(f,text="Configurer Telegram",command=self.telegram_settings).pack(anchor="w")
        self.setting_toggle(f,"Envoyer les alertes Telegram",self.enabled,self.toggle_alerts)
        self.setting_toggle(f,"Joindre une photo en cas d’alerte",self.photo_enabled,self.toggle_photo)
        self.setting_toggle(f,"Autoriser les captures et sauvegardes des photos",self.allow_screenshots,self.toggle_screenshots)
        ttk.Label(f,text="Concerne uniquement les futures images envoyées par Fall Project.",style="Muted.TLabel",wraplength=550).pack(anchor="w",padx=6)
        self.setting_toggle(f,"Envoyer un bilan quotidien (après 9 h)",self.daily,self.persist)
        tests=ttk.Frame(f);tests.pack(anchor="w",pady=4)
        ttk.Button(tests,text="Tester Telegram",command=self.telegram_test).pack(side="left")
        ttk.Button(tests,text="Tester une photo",command=self.telegram_photo_test).pack(side="left",padx=8)
        ttk.Label(f,text="DÉMARRAGE",style="Status.TLabel").pack(anchor="w",pady=(12,4))
        self.setting_toggle(f,"Démarrer à l’ouverture de ma session Mac",self.login,self.toggle_login)
        ttk.Label(f,text="Le Mac doit rester ouvert, branché et connecté. Le démarrage dépend des autorisations macOS.",wraplength=550).pack(anchor="w",pady=6)
        def done():
            self.persist();win.destroy()
        ttk.Button(f,text="Enregistrer et fermer",command=done,style="Primary.TButton").pack(anchor="e",pady=10)
        win.protocol("WM_DELETE_WINDOW",done)
    def toggle_login(self):
        path=Path.home()/"Library/LaunchAgents/org.vigie.prototype.plist"
        if self.login.get():
            if not messagebox.askyesno("Fall Project","Démarrer la caméra automatiquement après chaque ouverture de votre session Mac ? Assurez-vous que les personnes filmées ont donné leur accord. Ne déplacez plus le dossier Fall Project après activation."):
                self.login.set(False);return
            try:
                path.parent.mkdir(parents=True,exist_ok=True)
                payload={"Label":"org.vigie.prototype","ProgramArguments":[sys.executable,str(Path(__file__).resolve()),"--auto"],"RunAtLoad":True,"LimitLoadToSessionType":"Aqua"}
                path.write_bytes(plistlib.dumps(payload));path.chmod(0o600)
            except OSError:
                self.login.set(False);messagebox.showerror("Fall Project","Impossible de configurer le démarrage automatique.")
        else:
            try:path.unlink(missing_ok=True)
            except OSError:messagebox.showwarning("Fall Project","Impossible de supprimer le fichier de démarrage. L’option a été désactivée dans Fall Project.")
        self.persist()
    def toggle_start(self):
        if self.active:self.stop();return
        if self.source.get()=="Eufy":
            self.start_rtsp()
        else:self.start(0)
    def event(self,text):
        self.log.insert(0,time.strftime("%H:%M:%S")+"  "+text)
        if self.log.size()>100:self.log.delete(100,"end")
    def paint_status(self,text,kind):
        bg,fg=PALETTE.get(kind,PALETTE["unknown"])
        self.status_card.configure(bg=bg)
        self.status.configure(text=text,bg=bg,fg=fg)
        self.detail_label.configure(bg=bg,fg=fg)
    def set_status(self,text,kind,frame=None):
        self.paint_status(text,kind)
        if kind=="alert" and self.last_kind!="alert":
            self.event(text)
            self.sound()
            if self.enabled.get() and time.monotonic()-self.last_remote>=30:
                self.last_remote=time.monotonic()
                jpeg=None
                if self.photo_enabled.get() and frame is not None:
                    try:
                        ok,buf=cv2.imencode(".jpg",cv2.cvtColor(frame,cv2.COLOR_RGB2BGR),[cv2.IMWRITE_JPEG_QUALITY,80])
                        if ok:jpeg=buf.tobytes()
                        else:self.event("Image indisponible — envoi du texte seul")
                    except Exception:
                        self.event("Image indisponible — envoi du texte seul")
                self.notify("Fall Project — chute potentielle détectée. Heure locale : "+time.strftime("%H:%M:%S")+". Vérifiez immédiatement la situation. Prototype, aucun secours contacté.",jpeg)
        self.last_kind=kind
    def demo(self):
        self.event("TEST — alerte locale simulée (aucun appel envoyé)")
        self.sound()
        messagebox.showwarning("Fall Project — Test","Alerte locale de test. Aucune personne ni centrale n’a été contactée.")
    def sound(self):
        try:
            subprocess.Popen(["/usr/bin/afplay","/System/Library/Sounds/Sosumi.aiff"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        except OSError:
            self.root.bell()
    def telegram_settings(self):
        win=tk.Toplevel(self.root)
        win.title("Configuration Telegram — Fall Project")
        win.configure(bg=BG)
        win.geometry("700x520")
        f=ttk.Frame(win,padding=15);f.pack(fill="both",expand=True)
        ttk.Label(f,text="1. Créez un bot avec @BotFather et collez son jeton ici.",wraplength=600).pack(anchor="w")
        ttk.Entry(f,textvariable=self.token,show="•").pack(fill="x",pady=5)
        ttk.Label(f,text="2. Ouvrez votre bot sur Telegram, cliquez sur Démarrer, puis envoyez ce code :",wraplength=600).pack(anchor="w",pady=5)
        win.code_var=tk.StringVar(value=self.code)
        ttk.Entry(f,textvariable=win.code_var,state="readonly").pack(fill="x")
        def copy_code():
            self.root.clipboard_clear()
            self.root.clipboard_append(self.code)
        ttk.Button(f,text="Copier le code",command=copy_code).pack(anchor="w",pady=4)
        ttk.Label(f,text="3. Chaque proche volontaire peut envoyer ce code au même bot.",wraplength=600).pack(anchor="w")
        def pair():
            if self.network_busy:return
            token=self.token.get().strip()
            self.network_busy=True
            self.tg_status.set("Recherche des destinataires…")
            def work():
                try:
                    found=paired_chats(token,self.code)
                    self.network_events.put(("pair",token,found))
                except Exception:
                    self.network_events.put(("error","Impossible de connecter le bot. Vérifiez le jeton et Internet."))
            threading.Thread(target=work,daemon=True).start()
        ttk.Button(f,text="Rechercher et associer les destinataires",command=pair).pack(anchor="w",pady=8)
        ttk.Label(f,textvariable=self.tg_status,wraplength=600).pack(anchor="w",pady=4)
        def forget():
            if not messagebox.askyesno("Fall Project","Supprimer le jeton et les destinataires enregistrés localement ?"):return
            self.enabled.set(False);self.photo_enabled.set(False);self.allow_screenshots.set(False);self.token.set("");self.chats={};self.persist()
            try:CONFIG.unlink(missing_ok=True)
            except OSError:self.event("Impossible de supprimer la configuration locale")
            self.tg_status.set("Configuration effacée — alertes désactivées")
        ttk.Button(f,text="Effacer la configuration",command=forget).pack(anchor="w",pady=6)
        ttk.Label(f,text="Le jeton est conservé dans un fichier local accessible à votre compte Mac. Ne le partagez pas.",wraplength=600).pack(anchor="w")
    def toggle_alerts(self):
        if self.enabled.get():
            if not self.chats or self.token.get().strip()!=self.paired_token:
                self.enabled.set(False)
                messagebox.showinfo("Fall Project","Configurez Telegram et envoyez d’abord un test.")
                return
            self.tg_status.set("Alertes Telegram activées — vérifier les notifications")
        else:self.tg_status.set("Alertes Telegram désactivées")
        self.persist()
    def toggle_photo(self):
        if self.photo_enabled.get():
            if not self.chats or self.token.get().strip()!=self.paired_token:
                self.photo_enabled.set(False)
                messagebox.showinfo("Fall Project","Associez d’abord les destinataires Telegram.")
                return
            if not messagebox.askyesno("Fall Project — Confidentialité",
                "Les images d’alerte seront transmises aux destinataires configurés via les serveurs Telegram. "
                "Les conversations avec les bots ne sont pas chiffrées de bout en bout. "
                "N’activez cette option qu’avec l’accord de la personne concernée et des personnes filmées. "
                "Évitez les espaces intimes. Mémoriser cette autorisation pour les prochaines sessions ?"):
                self.photo_enabled.set(False)
        self.persist()
    def toggle_screenshots(self):
        if self.allow_screenshots.get():
            if not self.chats or self.token.get().strip()!=self.paired_token:
                self.allow_screenshots.set(False)
                messagebox.showinfo("Fall Project","Associez d’abord les destinataires Telegram.")
            elif not messagebox.askyesno("Fall Project — Photos",
                "Autoriser les destinataires à enregistrer, capturer et transférer les futures photos ? "
                "Activez uniquement avec l’accord des personnes filmées et auprès de proches de confiance."):
                self.allow_screenshots.set(False)
        self.persist()
    def telegram_photo_test(self):
        if not self.chats or self.token.get().strip()!=self.paired_token:
            messagebox.showinfo("Fall Project","Associez d’abord les destinataires Telegram.");return
        # A synthetic test image; no private camera image is captured.
        img=Image.new("RGB",(640,360),BG)
        d=ImageDraw.Draw(img)
        d.rounded_rectangle((40,40,600,320),radius=22,fill=MINT)
        font=ImageFont.truetype(str(FONT_PATH),38) if FONT_PATH.is_file() else ImageFont.load_default(size=38)
        d.text((320,132),"FALL PROJECT",font=font,fill=INK,anchor="mm")
        d.text((320,208),"IMAGE DE TEST",font=ImageFont.load_default(size=26),fill=INK,anchor="mm")
        mem=io.BytesIO();img.save(mem,format="JPEG",quality=90)
        self.notify("Fall Project — test de photo, aucune chute.",mem.getvalue(),tag="photo_test")
    def telegram_test(self):
        self.notify("Fall Project — TEST. Ceci est un essai de notification, pas une chute.")
    def notify(self,text,jpeg=None,tag="message"):
        token=self.token.get().strip()
        ids=list(self.chats)
        if not token or not ids or token!=self.paired_token:
            self.event("Telegram non configuré — message non envoyé")
            return
        self.tg_status.set("Envoi du message Telegram…")
        protect=not self.allow_screenshots.get()
        caption="Fall Project — image de test, aucune chute" if tag=="photo_test" else "Fall Project — image au moment de la détection"
        def work():
            sent,total=send_all(token,ids,text)
            self.network_events.put(("sent",sent,total,tag))
            if jpeg is not None:
                photos,count=send_photos(token,ids,jpeg,protect=protect,caption=caption)
                self.network_events.put(("photos",photos,count))
        threading.Thread(target=work,daemon=True).start()
    def poll_network(self):
        while True:
            try:result=self.network_events.get_nowait()
            except queue.Empty:break
            typ,*data=result
            if typ=="pair":
                self.network_busy=False
                token,found=data
                if not found:
                    self.tg_status.set("Aucun destinataire — envoyez le code au bot puis recommencez")
                    continue
                names=", ".join(found.values())
                if not messagebox.askyesno("Fall Project","Autoriser les destinataires suivants à recevoir les alertes ?\n"+names):
                    self.tg_status.set("Association annulée")
                    continue
                if token!=self.paired_token:self.chats={}
                self.chats.update(found)
                self.paired_token=token
                self.enabled.set(False);self.photo_enabled.set(False);self.allow_screenshots.set(False);self.persist()
                try:save_settings(token,self.chats)
                except OSError:
                    self.tg_status.set("Associé pour la session, sauvegarde impossible")
                    self.event("Configuration non sauvegardée")
                    continue
                self.token.set(token)
                self.enabled.set(False)
                self.photo_enabled.set(False)
                self.persist()
                self.tg_status.set(f"{len(self.chats)} destinataire(s) associé(s) — envoyer un test")
            elif typ=="error":
                self.network_busy=False
                self.tg_status.set(data[0]);self.event(data[0])
            elif typ=="sent":
                sent,total,tag=data
                if tag=="fault" and sent==total and total>0 and self.fault:self.fault_accepted=True
                if tag.startswith("daily:") and sent==total and total>0:
                    self.heartbeat_day=tag.split(":",1)[1];self.persist()
                status=f"Telegram : {sent}/{total} accepté(s) par Telegram"
                if sent!=total:status+=" — ÉCHEC partiel ou total, vérifier Internet"
                self.tg_status.set(status);self.event(status)
            elif typ=="photos":
                sent,total=data
                status=f"Telegram : {sent}/{total} image(s) acceptée(s)"
                if sent!=total:status+=" — ÉCHEC image, vérifier Internet"
                self.tg_status.set(status);self.event(status)
    def calibrate(self):
        if not self.active or self.current_size is None:
            messagebox.showinfo("Fall Project","Attendez que la caméra soit connectée.");return
        if self.calibrated and not messagebox.askyesno("Fall Project","Remplacer le calibrage mémorisé ? Placez-vous debout, corps entier visible. La détection est suspendue pendant le recalibrage."):
            return
        self.calibration.set()
        self.calibrated=False
        self.update_summary()
        self.event("Calibrage demandé : corps entier, debout, caméra fixe")
    def start_rtsp(self):
        url=self.rtsp.get().strip()
        if not url.startswith("rtsp://"):
            messagebox.showerror("Fall Project","Collez l’adresse RTSP fournie par Eufy.")
            return
        self.start(url)
    def start(self,src):
        if self.worker and self.worker.is_alive():
            messagebox.showinfo("Fall Project","Arrêtez la caméra actuelle et attendez quelques secondes.")
            return
        self.stop_event.clear()
        self.calibration.clear()
        while not self.messages.empty():
            try:self.messages.get_nowait()
            except queue.Empty:break
        while not self.critical.empty():
            try:self.critical.get_nowait()
            except queue.Empty:break
        self.active=True;self.last_frame=time.monotonic()
        self.current_size=None;self.current_source=src
        self.calibrated=False;self.healthy_since=None
        self.fault=False;self.fault_accepted=False;self.fault_retry=0
        self.uncalibrated_since=None;self.uncalibrated_notice=False
        self.persist()
        self.start_button.configure(text="Arrêter l’analyse",style="Stop.TButton")
        self.cal_button.configure(state="disabled")
        self.detail.set("Connexion en cours…")
        try:self.caffeine=subprocess.Popen(["/usr/bin/caffeinate","-i","-w",str(os.getpid())],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        except OSError:self.event("Impossible d’empêcher la veille automatique")
        self.set_status("Connexion en cours…","unknown")
        self.worker=threading.Thread(target=self.capture,args=(src,),daemon=True)
        self.worker.start()
    def push(self,msg):
        try:self.messages.put_nowait(msg)
        except queue.Full:
            try:self.messages.get_nowait()
            except queue.Empty:pass
            try:self.messages.put_nowait(msg)
            except queue.Full:pass
    def capture(self,src):
        # Reopen the camera after read/open failure; a stuck native read is
        # detected by the UI watchdog, but cannot always be interrupted.
        while not self.stop_event.is_set():
            cap=None
            try:
                if isinstance(src,str):
                    cap=cv2.VideoCapture(src,cv2.CAP_FFMPEG,[cv2.CAP_PROP_OPEN_TIMEOUT_MSEC,5000,cv2.CAP_PROP_READ_TIMEOUT_MSEC,5000])
                else:cap=cv2.VideoCapture(src)
                if not cap.isOpened():raise RuntimeError("open")
                detector=FallDetector()
                previous_size=None;last=0;last_kind=""
                with mp.solutions.pose.Pose(model_complexity=0,enable_segmentation=False,min_detection_confidence=.6,min_tracking_confidence=.6) as model:
                    while not self.stop_event.is_set():
                        ok,frame=cap.read()
                        if not ok:raise RuntimeError("read")
                        now=time.monotonic()
                        if now-last < .15:continue
                        last=now
                        h,w=frame.shape[:2]
                        size=(w,h)
                        if size!=previous_size:
                            detector=FallDetector()
                            detector.reference=load_calibration(src,w,h)
                            previous_size=size
                        if self.calibration.is_set() and detector.reference is not None:
                            detector.reference=None
                            try:remove_calibration(src,w,h)
                            except OSError:self.critical.put(("log","Ancien calibrage non effacé du disque"))
                        width=min(640,w);height=max(1,int(h*width/w))
                        rgb=cv2.cvtColor(cv2.resize(frame,(width,height)),cv2.COLOR_BGR2RGB)
                        result=model.process(rgb)
                        pose=None
                        if result.pose_landmarks:
                            pose=extract_pose(result.pose_landmarks.landmark,width,height)
                            mp.solutions.drawing_utils.draw_landmarks(rgb,result.pose_landmarks,mp.solutions.pose.POSE_CONNECTIONS)
                        text,kind,done=detector.update(pose,self.calibration.is_set(),now)
                        if done:
                            self.calibration.clear()
                            try:
                                save_calibration(src,w,h,detector.reference)
                                self.critical.put(("log","Calibrage enregistré pour cette caméra"))
                            except OSError:self.critical.put(("log","Calibrage actif, sauvegarde impossible"))
                        packet=(rgb,text,kind,bool(detector.reference),size)
                        if kind=="alert" and last_kind!="alert":
                            self.critical.put(("alert",packet))
                        last_kind=kind
                        self.push(packet)
            except Exception:
                self.push((None,"Caméra indisponible — reconnexion en cours","unknown",False,None))
            finally:
                if cap is not None:cap.release()
            self.stop_event.wait(5)
    def health_tick(self,now):
        if not self.active:return
        stale=now-self.last_frame>8
        if stale:
            self.healthy_since=None
            self.image.configure(image="",text="Flux indisponible")
            self.paint_status("Analyse interrompue","alert")
            self.detail.set("Caméra indisponible. Reconnexion en cours si possible.")
            if not self.fault:
                self.fault=True;self.fault_accepted=False;self.fault_retry=0
                self.event("Interruption du flux")
            if self.enabled.get() and not self.fault_accepted and now>=self.fault_retry:
                self.fault_retry=now+120
                self.notify("Fall Project — INTERRUPTION : aucun flux analysé. Vérifiez la caméra, le Mac et la situation. Ne comptez pas sur la détection.",tag="fault")
            return
        if not self.calibrated:
            if self.current_size is not None:
                if self.uncalibrated_since is None:self.uncalibrated_since=now
                if now-self.uncalibrated_since>30 and not self.uncalibrated_notice and self.enabled.get():
                    self.uncalibrated_notice=True
                    self.notify("Fall Project — calibrage nécessaire : la caméra envoie des images mais la détection n’est pas opérationnelle.")
            return
        self.uncalibrated_since=None;self.uncalibrated_notice=False
        if self.healthy_since is None or now-self.healthy_since<10:return
        if self.fault:
            self.fault=False
            self.event("Flux rétabli")
            if self.enabled.get():self.notify("Fall Project — flux rétabli, calibrage chargé. Vérifiez que le cadrage n’a pas changé.")
        today=datetime.date.today().isoformat()
        if self.enabled.get() and self.daily.get() and datetime.datetime.now().hour>=9 and self.heartbeat_day!=today and now>=self.heartbeat_retry:
            self.heartbeat_retry=now+300
            self.notify("Fall Project — bilan quotidien : flux analysé et calibrage chargé à "+time.strftime("%H:%M")+". Cela ne confirme pas que la personne va bien. Si le message manque, vérifiez l’installation.",tag="daily:"+today)
    def poll(self):
        self.poll_network()
        while True:
            try:typ,data=self.critical.get_nowait()
            except queue.Empty:break
            if not self.active:continue
            if typ=="log":self.event(data)
            elif typ=="alert":
                frame,text,kind,_,_=data
                self.set_status(text,kind,frame)
        latest=None
        try:
            while True:latest=self.messages.get_nowait()
        except queue.Empty:pass
        now=time.monotonic()
        if latest and self.active:
            frame,text,kind,calibrated,size=latest
            if frame is not None:
                self.last_frame=now
                self.current_size=size
                changed=self.calibrated!=calibrated
                self.calibrated=calibrated
                if changed:self.update_summary()
                if calibrated and self.healthy_since is None:self.healthy_since=now
                if not calibrated:self.healthy_since=None
                self.cal_button.configure(state="normal",text="Recalibrer" if calibrated else "Calibrer la caméra")
                self.detail.set("Si la caméra est déplacée, recalibrez. Une vue insuffisante ne garantit pas la sécurité." if calibrated else "Une seule fois : cliquez sur Calibrer, puis restez debout, corps entier visible.")
                img=Image.fromarray(frame)
                img.thumbnail((max(300,self.image.winfo_width()),max(200,self.image.winfo_height())))
                self.photo=ImageTk.PhotoImage(img)
                self.image.configure(image=self.photo,text="")
                if calibrated and text=="Vue insuffisante — impossible de conclure":
                    text="Analyse active — personne non identifiable"
                self.set_status(text,kind,frame)
            else:
                self.healthy_since=None
                self.current_size=None
                self.calibrated=False;self.update_summary()
                self.cal_button.configure(state="disabled")
                self.image.configure(image="",text="Flux indisponible")
                self.set_status(text,kind)
        self.health_tick(now)
        self.root.after(70,self.poll)
    def stop(self):
        self.stop_event.set();self.active=False
        if self.caffeine is not None:
            try:self.caffeine.terminate()
            except OSError:pass
            self.caffeine=None
        self.start_button.configure(text="Démarrer l’analyse",style="Primary.TButton")
        self.cal_button.configure(state="disabled")
        self.detail.set("Démarrez la caméra pour reprendre.")
        self.image.configure(image="",text="Aucune image")
        self.set_status("Analyse arrêtée","unknown")
    def close(self):
        self.persist();self.stop();self.root.destroy()

if __name__=="__main__":
    BASE.mkdir(parents=True,exist_ok=True)
    lock=open(BASE/"running-v04.lock","a")
    try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except BlockingIOError:sys.exit("Fall Project ou VIGIE est déjà ouvert.")
    register_font()
    root=tk.Tk()
    FONT_FAMILY=select_font(root)
    pastel.FONT_FAMILY=FONT_FAMILY
    App(root);root.mainloop()
