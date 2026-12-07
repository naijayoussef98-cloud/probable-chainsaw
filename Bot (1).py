from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
import random
import re
import string
import threading
import time
import urllib.parse
import urllib.request

# 1. توكن البوت من @BotFather
BOT_TOKEN = "9002030892:AAE005tpGhEy0TLqoupRqiy7htGs07Ur4Lk"

# 2. معرف البوت بدون @
BOT_USERNAME = "Youssesbot"

# 3. معرف قناتك (يجب إضافة @Youssesbot مشرفاً فيها مع صلاحية النشر)
CHANNEL_ID = "@youssefbot3"

# 4. رقم حسابك (من @userinfobot) للتحكم الإداري وإعطاء الاشتراكات
ADMIN_ID = "0"

START_POINTS = 2         # نقاط البداية للمستخدم الجديد
REFERRAL_BONUS = 1       # النقاط لكل دعوة
EMAIL_COST = 1           # تكلفة الإيميل العشوائي
CUSTOM_EMAIL_COST = 3    # تكلفة الإيميل بالاسم المخصص (مجاني لمشتركي VIP)
VIP_INVITES_GOAL = 5     # عدد الدعوات للحصول على اشتراك VIP تلقائياً
MAX_EMAILS_PER_USER = 10 # أقصى عدد إيميلات محفوظة لكل مستخدم

MAIL_API = "https://api.mail.tm"
DB_FILE = "users_db.json"


class HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-type", "text/plain; charset=utf-8")
        self.end_headers()
        self.wfile.write("Youssesbot is running!".encode("utf-8"))

    def log_message(self, format, *args):
        pass


def start_web_server():
    port = int(os.environ.get("PORT", 10000))
    server = HTTPServer(("0.0.0.0", port), HealthHandler)
    server.serve_forever()


def load_db():
    if not os.path.exists(DB_FILE):
        return {}
    try:
        with open(DB_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_db(db):
    with open(DB_FILE, "w", encoding="utf-8") as f:
        json.dump(db, f, ensure_ascii=False, indent=2)


def api_request(url, method="GET", data=None, token=None):
    headers = {
        "Content-Type": "application/json",
        "User-Agent": "TelegramTempMailBot/2.0"
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    body = json.dumps(data).encode("utf-8") if data is not None else None
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def tg_request(method, params=None):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/{method}"
    data = urllib.parse.urlencode(params or {}).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST")
    with urllib.request.urlopen(req, timeout=25) as resp:
        return json.loads(resp.read().decode("utf-8"))


def get_channel_link():
    ch = CHANNEL_ID.lstrip("@")
    return f"https://t.me/{ch}"


def is_subscribed(uid):
    if not CHANNEL_ID:
        return True
    try:
        res = tg_request("getChatMember", {"chat_id": CHANNEL_ID, "user_id": uid})
        status = res.get("result", {}).get("status", "")
        return status in ("member", "administrator", "creator")
    except Exception:
        return False


def send_sub_required(chat_id):
    kb = json.dumps({
        "inline_keyboard": [
            [{"text": "📢 اشترك في القناة أولاً", "url": get_channel_link()}],
            [{"text": "✅ تحققت من الاشتراك", "callback_data": "check_sub"}]
        ]
    })
    tg_request("sendMessage", {
        "chat_id": chat_id,
        "text": (
            "⚠️ <b>عذراً، يجب الاشتراك في قناة البوت أولاً لاستخدام الميزات:</b>\n\n"
            f"👉 {CHANNEL_ID}\n\n"
            "اشترك ثم اضغط على <b>تحققت من الاشتراك</b>."
        ),
        "parse_mode": "HTML",
        "reply_markup": kb
    })


def main_keyboard():
    return json.dumps({
        "inline_keyboard": [
            [{"text": f"📧 إيميل عشوائي ({EMAIL_COST} نقطة)", "callback_data": "new_mail"}],
            [{"text": f"✨ إيميل باسم مخصص ({CUSTOM_EMAIL_COST} نقاط / VIP)", "callback_data": "custom_mail"}],
            [{"text": "🔄 تغيير / قائمة إيميلاتي", "callback_data": "list_mails"},
             {"text": "📥 فحص الوارد", "callback_data": "check_mail"}],
            [{"text": "💎 الاشتراك (VIP)", "callback_data": "vip_info"},
             {"text": "🎁 الدعوات ونقاطي", "callback_data": "my_ref"}],
            [{"text": "ℹ️ حول البوت", "callback_data": "about_bot"}]
        ]
    })


def send_menu(chat_id, text):
    tg_request("sendMessage", {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML",
        "reply_markup": main_keyboard()
    })


def post_to_channel(text):
    if not CHANNEL_ID:
        return
    try:
        tg_request("sendMessage", {
            "chat_id": CHANNEL_ID,
            "text": text,
            "parse_mode": "HTML"
        })
    except Exception as e:
        print(f"تعذر النشر في القناة: {e}")


def get_available_domains():
    domains_res = api_request(f"{MAIL_API}/domains")
    members = domains_res.get("hydra:member", [])
    return [m["domain"] for m in members if m.get("domain")]


def create_temp_email(custom_prefix=None):
    domains = get_available_domains()
    if not domains:
        raise Exception("لا توجد نطاقات متاحة حالياً")
    domain = random.choice(domains)

    if custom_prefix:
        username = custom_prefix.lower()
    else:
        username = "".join(random.choices(string.ascii_lowercase + string.digits, k=10))

    password = "".join(random.choices(string.ascii_letters + string.digits, k=12))
    address = f"{username}@{domain}"

    api_request(f"{MAIL_API}/accounts", method="POST", data={
        "address": address,
        "password": password
    })
    token_res = api_request(f"{MAIL_API}/token", method="POST", data={
        "address": address,
        "password": password
    })
    return address, token_res["token"]


def get_active_email(udata):
    emails = udata.get("emails", [])
    idx = udata.get("active_idx", 0)
    if not emails or idx < 0 or idx >= len(emails):
        return None
    return emails[idx]


def check_user_inbox(uid, udata, notify_if_empty=False):
    active = get_active_email(udata)
    if not active:
        if notify_if_empty:
            send_menu(uid, "أنشئ إيميلاً مؤقتاً أولاً.")
        return False

    seen = set(active.get("seen_ids", []))
    msgs_res = api_request(f"{MAIL_API}/messages", token=active["token"])
    messages = msgs_res.get("hydra:member", [])
    new_found = False

    for m in reversed(messages[:5]):
        mid = m["id"]
        if mid not in seen:
            detail = api_request(f"{MAIL_API}/messages/{mid}", token=active["token"])
            sender = detail.get("from", {}).get("address", "غير معروف")
            subject = detail.get("subject", "بدون عنوان")
            body = detail.get("text") or detail.get("intro") or "رسالة فارغة"

            tg_request("sendMessage", {
                "chat_id": uid,
                "text": f"📩 رسالة جديدة إلى {active['email']}\nمن: {sender}\nالموضوع: {subject}\n\n{body[:1500]}"
            })
            seen.add(mid)
            new_found = True

    active["seen_ids"] = list(seen)[-30:]
    if notify_if_empty and not new_found:
        send_menu(uid, f"📭 لا توجد رسائل جديدة حالياً للبريد:\n<code>{active['email']}</code>")
    return new_found


def ensure_user(db, uid, name):
    if uid not in db:
        db[uid] = {
            "name": name,
            "points": START_POINTS,
            "invites": 0,
            "vip": False,
            "awaiting_custom": False,
            "emails": [],
            "active_idx": 0
        }
    return db[uid]


def run_bot():
    db = load_db()
    last_update_id = 0
    last_auto_check = 0
    print("بوت @Youssesbot يعمل الآن على Render...")

    while True:
        try:
            updates = tg_request("getUpdates", {
                "offset": last_update_id + 1,
                "timeout": 10
            })
            for upd in updates.get("result", []):
                last_update_id = upd["update_id"]

                if "message" in upd:
                    msg = upd["message"]
                    if msg.get("chat", {}).get("type") != "private":
                        continue

                    uid = str(msg["chat"]["id"])
                    name = msg.get("from", {}).get("first_name", "مستخدم")
                    text = (msg.get("text") or "").strip()

                    is_new = uid not in db
                    udata = ensure_user(db, uid, name)

                    if is_new:
                        parts = text.split()
                        if len(parts) == 2 and parts[1] in db and parts[1] != uid:
                            ref_id = parts[1]
                            db[ref_id]["points"] += REFERRAL_BONUS
                            db[ref_id]["invites"] += 1
                            if db[ref_id]["invites"] >= VIP_INVITES_GOAL and not db[ref_id].get("vip"):
                                db[ref_id]["vip"] = True
                                try:
                                    tg_request("sendMessage", {
                                        "chat_id": ref_id,
                                        "text": "🎉 مبروك! وصلت إلى 5 دعوات وحصلت على اشتراك VIP لإنشاء إيميلات بأسماء مخصصة مجاناً!"
                                    })
                                except Exception:
                                    pass
                            post_to_channel(
                                f"🎁 حصل <b>{db[ref_id]['name']}</b> على <b>+{REFERRAL_BONUS} نقطة</b> لدعوته صديقاً جديداً!\n"
                                f"🤖 @{BOT_USERNAME}"
                            )
                        save_db(db)

                    if uid == str(ADMIN_ID) and text.startswith("/vip "):
                        target = text.split()[1]
                        if target in db:
                            db[target]["vip"] = True
                            save_db(db)
                            send_menu(uid, f"✅ تم تفعيل VIP للمستخدم {target}")
                        continue
                    if uid == str(ADMIN_ID) and text.startswith("/addpoints "):
                        p = text.split()
                        if len(p) == 3 and p[1] in db and p[2].isdigit():
                            db[p[1]]["points"] += int(p[2])
                            save_db(db)
                            send_menu(uid, f"✅ تم إضافة {p[2]} نقطة للمستخدم {p[1]}")
                        continue

                    if not is_subscribed(uid):
                        send_sub_required(uid)
                        continue

                    if udata.get("awaiting_custom") and not text.startswith("/"):
                        udata["awaiting_custom"] = False
                        prefix = re.sub(r"[^a-zA-Z0-9._-]", "", text)
                        if len(prefix) < 3 or len(prefix) > 25:
                            save_db(db)
                            send_menu(uid, "❌ اكتب اسماً بالإنجليزية بين 3 و25 حرفاً أو رقماً فقط.")
                            continue
                        is_vip = udata.get("vip", False)
                        if not is_vip and udata["points"] < CUSTOM_EMAIL_COST:
                            save_db(db)
                            send_menu(uid, f"❌ تحتاج {CUSTOM_EMAIL_COST} نقاط أو اشتراك VIP.")
                            continue
                        try:
                            email_addr, token = create_temp_email(custom_prefix=prefix)
                            if not is_vip:
                                udata["points"] -= CUSTOM_EMAIL_COST
                            udata["emails"].append({"email": email_addr, "token": token, "seen_ids": []})
                            if len(udata["emails"]) > MAX_EMAILS_PER_USER:
                                udata["emails"].pop(0)
                            udata["active_idx"] = len(udata["emails"]) - 1
                            save_db(db)

                            send_menu(
                                uid,
                                f"✅ تم إنشاء بريدك المخصص بنجاح:\n\n<code>{email_addr}</code>\n\n"
                                "ستصلك الرسائل الواردة هنا تلقائياً."
                            )
                            post_to_channel(
                                f"✨ أنشأ <b>{name}</b> بريداً مخصصاً جديداً بنجاح!\n"
                                f"🤖 أنشئ بريدك من هنا: @{BOT_USERNAME}"
                            )
                        except Exception as e:
                            save_db(db)
                            send_menu(uid, f"❌ الاسم محجوز أو غير متاح، جرّب اسماً آخر ({e}).")
                        continue

                    vip_badge = "💎 مشترك VIP" if udata.get("vip") else "👤 حساب عادي"
                    send_menu(
                        uid,
                        f"أهلاً بك يا <b>{name}</b> ({vip_badge})\n"
                        f"💰 نقاطك: <b>{udata['points']}</b> | 📧 إيميلاتك: <b>{len(udata['emails'])}</b>"
                    )

                elif "callback_query" in upd:
                    cb = upd["callback_query"]
                    if cb.get("message", {}).get("chat", {}).get("type") != "private":
                        continue

                    cb_id = cb["id"]
                    uid = str(cb["message"]["chat"]["id"])
                    name = cb.get("from", {}).get("first_name", "مستخدم")
                    action = cb.get("data", "")

                    tg_request("answerCallbackQuery", {"callback_query_id": cb_id})
                    udata = ensure_user(db, uid, name)

                    if action == "check_sub":
                        if is_subscribed(uid):
                            send_menu(uid, "✅ شكراً لاشتراكك! يمكنك الآن استخدام البوت بالكامل.")
                        else:
                            send_sub_required(uid)
                        continue

                    if not is_subscribed(uid):
                        send_sub_required(uid)
                        continue

                    if action == "about_bot":
                        send_menu(
                            uid,
                            f"ℹ️ <b>حول البوت (@{BOT_USERNAME}):</b>\n\n"
                            "بوت مجاني لإنشاء إيميلات مؤقتة حقيقية (بصيغ ونطاقات متعددة مثل مهمل) لاستقبال رسائل التفعيل فوراً.\n\n"
                            f"📢 قناتنا الرسمية: {get_channel_link()}\n"
                            f"🔗 رابط مشاركة البوت: https://t.me/{BOT_USERNAME}"
                        )

                    elif action == "vip_info":
                        status = "مفعّل ✅" if udata.get("vip") else "غير مفعّل ❌"
                        ref_link = f"https://t.me/{BOT_USERNAME}?start={uid}"
                        send_menu(
                            uid,
                            f"💎 <b>حالة اشتراك VIP:</b> {status}\n\n"
                            "مزايا VIP:\n"
                            "• إنشاء إيميلات بأسماء مخصصة من اختيارك مجاناً.\n"
                            f"• طريقة التفعيل مجاناً: ادعُ <b>{VIP_INVITES_GOAL} أصدقاء</b> عبر رابطك (دعواتك الحالية: {udata['invites']}).\n\n"
                            f"🔗 رابطك: {ref_link}"
                        )

                    elif action == "my_ref":
                        ref_link = f"https://t.me/{BOT_USERNAME}?start={uid}"
                        send_menu(
                            uid,
                            f"💰 نقاطك: <b>{udata['points']}</b>\n"
                            f"👥 دعواتك: <b>{udata['invites']}</b>\n\n"
                            f"🔗 شارك رابطك لتحصل على +{REFERRAL_BONUS} نقطة لكل شخص:\n{ref_link}"
                        )

                    elif action == "new_mail":
                        if udata["points"] < EMAIL_COST:
                            ref_link = f"https://t.me/{BOT_USERNAME}?start={uid}"
                            send_menu(uid, f"❌ نقاطك غير كافية ({udata['points']}). ادعُ أصدقاءك:\n{ref_link}")
                            continue
                        try:
                            email_addr, token = create_temp_email()
                            udata["points"] -= EMAIL_COST
                            udata["emails"].append({"email": email_addr, "token": token, "seen_ids": []})
                            if len(udata["emails"]) > MAX_EMAILS_PER_USER:
                                udata["emails"].pop(0)
                            udata["active_idx"] = len(udata["emails"]) - 1
                            save_db(db)

                            send_menu(
                                uid,
                                f"✅ تم إنشاء بريدك المؤقت:\n\n<code>{email_addr}</code>\n\n"
                                "ستصلك الرسائل الواردة هنا تلقائياً."
                            )
                            post_to_channel(
                                f"📧 قام <b>{name}</b> بإنشاء بريد مؤقت جديد مقابل <b>{EMAIL_COST} نقطة</b>!\n"
                                f"🤖 @{BOT_USERNAME}"
                            )
                        except Exception as e:
                            send_menu(uid, f"تعذر إنشاء البريد حالياً: {e}")

                    elif action == "custom_mail":
                        if not udata.get("vip") and udata["points"] < CUSTOM_EMAIL_COST:
                            send_menu(uid, f"❌ الإيميل المخصص يتطلب اشتراك VIP أو {CUSTOM_EMAIL_COST} نقاط.")
                            continue
                        udata["awaiting_custom"] = True
                        save_db(db)
                        tg_request("sendMessage", {
                            "chat_id": uid,
                            "text": "✍️ أرسل الآن الاسم الذي تريده للإيميل بالإنجليزية فقط (مثال: <code>ahmed2026</code>):",
                            "parse_mode": "HTML"
                        })

                    elif action == "list_mails":
                        emails = udata.get("emails", [])
                        if not emails:
                            send_menu(uid, "لا توجد لديك إيميلات محفوظة بعد. أنشئ إيميلاً أولاً.")
                            continue
                        buttons = []
                        for i, em in enumerate(emails):
                            mark = "✅ " if i == udata.get("active_idx", 0) else ""
                            buttons.append([{"text": f"{mark}{em['email']}", "callback_data": f"use_{i}"}])
                        tg_request("sendMessage", {
                            "chat_id": uid,
                            "text": "📋 اختر الإيميل النشط الذي تريد متابعة رسائله:",
                            "reply_markup": json.dumps({"inline_keyboard": buttons})
                        })

                    elif action.startswith("use_"):
                        idx = int(action.split("_")[1])
                        if 0 <= idx < len(udata.get("emails", [])):
                            udata["active_idx"] = idx
                            save_db(db)
                            active = get_active_email(udata)
                            send_menu(uid, f"🔄 تم التبديل إلى البريد:\n<code>{active['email']}</code>")

                    elif action == "check_mail":
                        try:
                            if check_user_inbox(uid, udata, notify_if_empty=True):
                                save_db(db)
                        except Exception as e:
                            send_menu(uid, f"خطأ أثناء الفحص: {e}")

            if time.time() - last_auto_check >= 15:
                db_changed = False
                for uid, udata in list(db.items()):
                    if get_active_email(udata):
                        try:
                            if check_user_inbox(uid, udata, notify_if_empty=False):
                                db_changed = True
                            time.sleep(0.3)
                        except Exception:
                            pass
                if db_changed:
                    save_db(db)
                last_auto_check = time.time()

        except Exception as e:
            print(f"خطأ في الاتصال: {e}")
            time.sleep(3)


if __name__ == "__main__":
    threading.Thread(target=start_web_server, daemon=True).start()
    run_bot()