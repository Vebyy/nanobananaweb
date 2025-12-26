# -*- coding: utf-8 -*-
import asyncio
import aiohttp
import random
import json
import requests
import re
import time
import os
from datetime import datetime
from flask import (
    Flask,
    request,
    redirect,
    url_for,
    render_template_string,
    send_file,
    session,
    flash,
)

# ================== إعدادات أساسية ==================
app = Flask(__name__)
app.secret_key = "Hamza_D9_HR_2025$SecretKey"  # يمكنك تغييره لأي نص عشوائي

accounts_file = "accounts/accounts_data.json"
os.makedirs("accounts", exist_ok=True)
os.makedirs("generated_images", exist_ok=True)
os.makedirs("temp_images", exist_ok=True)


# ================== دوال الحسابات ==================
def load_accounts():
    if not os.path.exists(accounts_file):
        return []
    with open(accounts_file, "r", encoding="utf-8") as f:
        return json.load(f)


def save_accounts(accounts):
    with open(accounts_file, "w", encoding="utf-8") as f:
        json.dump(accounts, f, ensure_ascii=False, indent=2)


def get_current_user_id():
    if "user_id" not in session:
        session["user_id"] = random.randint(10**9, 10**10 - 1)
    return session["user_id"]


def get_user_accounts(user_id):
    accounts = load_accounts()
    return [acc for acc in accounts if acc.get("user_id") == user_id]


# ================== mail.tm ==================
async def create_email_account():
    email_url = "https://api.mail.tm"
    headers = {
        "Content-Type": "application/json",
        "User-Agent": "Mozilla/5.0",
    }
    try:
        async with aiohttp.ClientSession(headers=headers) as s:
            domains_resp = await s.get(f"{email_url}/domains")
            domains_data = await domains_resp.json()
            domain = domains_data["hydra:member"][0]["domain"]

            username = "".join(
                random.choice("abcdefghijklmnopqrstuvwxyz1234567890")
                for _ in range(10)
            )
            email = f"{username}@{domain}"
            password = f"Pass{random.randint(1000,9999)}"
            payload = {"address": email, "password": password}

            await s.post(f"{email_url}/accounts", json=payload)
            token_resp = await s.post(f"{email_url}/token", json=payload)
            token_data = await token_resp.json()
            token = token_data.get("token")
            return email, password, token
    except Exception as e:
        print("mail.tm error:", e)
        return None, None, None


async def wait_for_verification_code(token):
    headers = {
        "Content-Type": "application/json",
        "User-Agent": "Mozilla/5.0",
        "Authorization": f"Bearer {token}",
    }
    timeout = time.time() + 300
    async with aiohttp.ClientSession(headers=headers) as s:
        while time.time() < timeout:
            try:
                resp = await s.get("https://api.mail.tm/messages")
                inbox = await resp.json()
                messages = inbox.get("hydra:member", [])
                for msg in messages:
                    sender = msg.get("from", {}).get("address", "")
                    if "nanabanana.ai" in sender:
                        msg_id = msg["id"]
                        msg_resp = await s.get(
                            f"https://api.mail.tm/messages/{msg_id}"
                        )
                        full_msg = await msg_resp.json()
                        text_content = full_msg.get("text", "")
                        codes = re.findall(r"\b\d{6}\b", text_content)
                        if codes:
                            return codes[0]
                await asyncio.sleep(5)
            except Exception as e:
                print("check mail error:", e)
                await asyncio.sleep(5)
    return None


# ================== حساب NanoBanana ==================
async def create_nanabanana_account_async():
    email, password, token = await create_email_account()
    if not token:
        return None, None, None

    # طلب إرسال الكود
    try:
        requests.post(
            "https://nanabanana.ai/api/auth/email-verification",
            json={"email": email},
        )
    except Exception as e:
        print("verification request error:", e)
        return None, None, None

    code = await wait_for_verification_code(token)
    if not code:
        return None, None, None

    try:
        resp = requests.post(
            "https://nanabanana.ai/api/auth/callback/email-verification",
            data={"email": email, "code": code},
        )
        session_token = resp.cookies.get("__Secure-authjs.session-token")
        return email, password, session_token
    except Exception as e:
        print("callback error:", e)
        return None, None, None


def create_nanabanana_account():
    return asyncio.run(create_nanabanana_account_async())


# ================== صور NanoBanana ==================
def upload_image(path):
    if not os.path.exists(path):
        return None
    try:
        with open(path, "rb") as f:
            files = [("file", (os.path.basename(path), f, "image/jpeg"))]
            resp = requests.post("https://nanabanana.ai/api/upload", files=files)
        data = resp.json()
        return data.get("url")
    except Exception as e:
        print("upload error:", e)
        return None


def create_or_edit_image(session_token, prompt, image_urls=None):
    payload = {"prompt": prompt}
    if image_urls:
        payload["image_urls"] = image_urls
    try:
        resp = requests.post(
            "https://nanabanana.ai/api/image-generation-nano-banana/create",
            json=payload,
            headers={"Cookie": f"__Secure-authjs.session-token={session_token}"},
        )
        data = resp.json()
        return data.get("task_id")
    except Exception as e:
        print("create/edit error:", e)
        return None


def check_status(task_id, session_token, max_attempts=40):
    try:
        for _ in range(max_attempts):
            resp = requests.post(
                "https://nanabanana.ai/api/image-generation-nano-banana/status",
                json={"taskId": task_id},
                headers={"Cookie": f"__Secure-authjs.session-token={session_token}"},
            )
            data = resp.json()
            gens = data.get("generations", [])
            if gens:
                gen = gens[0]
                status = gen.get("status")
                if status == "succeed":
                    return gen.get("url")
                if status == "failed":
                    return None
            time.sleep(5)
    except Exception as e:
        print("status error:", e)
    return None


def download_image(image_url, email):
    try:
        resp = requests.get(image_url)
        safe_email = email.replace("@", "_").replace(".", "_")
        filename = f"generated_images/{safe_email}_{int(time.time())}.png"
        with open(filename, "wb") as f:
            f.write(resp.content)
        return filename
    except Exception as e:
        print("download error:", e)
        return None


def get_or_create_account_for_user():
    uid = get_current_user_id()
    accounts = load_accounts()
    user_accs = [a for a in accounts if a.get("user_id") == uid]

    # جرّب حساب قديم أولاً
    for acc in user_accs:
        if acc.get("use_count", 0) < 5:
            return acc

    # ما في حساب صالح → إنشئ واحد جديد
    email, password, token = create_nanabanana_account()
    if token:
        new_acc = {
            "user_id": uid,
            "email": email,
            "password": password,
            "session_token": token,
            "use_count": 0,
            "created_at": datetime.now().isoformat(),
        }
        accounts.append(new_acc)
        save_accounts(accounts)
        return new_acc
    return None


def increment_use(acc):
    accounts = load_accounts()
    for a in accounts:
        if a.get("session_token") == acc.get("session_token"):
            a["use_count"] = a.get("use_count", 0) + 1
            break
    save_accounts(accounts)


# ================== واجهة HTML (مع الثيم + ريسبونسيف + سبينر + مودال) ==================
HTML_TEMPLATE = """
<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
    <meta charset="UTF-8">
    <!-- مهم ليتجاوب مع الهاتف والكمبيوتر -->
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>NanoBanana Web</title>
    <style>
        :root {
            --bg-main: #0b1020;
            --bg-card: #111726;
            --bg-inner: #151b2c;
            --text-main: #f5f5f5;
            --accent: #ffcc33;
            --accent-strong: #ff9900;
        }
        body.light {
            --bg-main: #f4f4f7;
            --bg-card: #ffffff;
            --bg-inner: #f0f0f5;
            --text-main: #222;
        }
        body {
            font-family: system-ui, sans-serif;
            background: var(--bg-main);
            color: var(--text-main);
            margin: 0;
            padding: 0;
            transition: background 0.25s ease, color 0.25s ease;
        }
        header {
            padding: 14px 14px 10px;
            background: var(--bg-card);
            border-bottom: 1px solid #222a3a;
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 10px;
        }
        .logo-box {
            text-align: right;
            flex: 1;
        }
        .logo-title {
            margin: 0;
            font-size: 18px;
            font-weight: 800;
        }
        .logo-sub {
            margin: 2px 0 0;
            font-size: 11px;
            opacity: 0.8;
        }
        .logo-dev {
            margin: 4px 0 0;
            font-size: 12px;
            font-weight: 700;
            color: var(--accent);
        }
        .theme-toggle {
            border: none;
            background: #101726;
            color: var(--accent);
            width: 40px;
            height: 40px;
            border-radius: 999px;
            font-size: 19px;
            cursor: pointer;
            box-shadow: 0 0 12px rgba(0,0,0,0.4);
            flex-shrink: 0;
        }
        .container {
            width: 95%;
            max-width: 1000px;
            margin: 18px auto 28px;
            padding: 16px 12px 22px;
            background: var(--bg-card);
            border-radius: 14px;
            box-shadow: 0 0 30px rgba(0,0,0,0.4);
        }
        h2 {
            border-right: 4px solid var(--accent);
            padding-right: 8px;
            margin-top: 20px;
            font-size: 17px;
        }
        label {
            display: block;
            margin-bottom: 6px;
            font-size: 13px;
            text-align: right;
        }
        textarea, input[type="text"], input[type="file"] {
            width: 100%;
            padding: 14px;
            border-radius: 10px;
            border: 1px solid #333c52;
            background: #0b1020;
            color: #fff;
            font-size: 17px;
            margin-bottom: 12px;
            box-sizing: border-box;
        }
        body.light textarea,
        body.light input[type="text"],
        body.light input[type="file"] {
            background: #ffffff;
            color: #111;
            border-color: #ccc;
        }
        form {
            margin-bottom: 25px;
            padding: 15px;
            border-radius: 10px;
            background: var(--bg-inner);
            text-align: center;
        }
        button {
            padding: 12px 30px;
            border-radius: 50px;
            border: none;
            cursor: pointer;
            margin-top: 10px;
            background: linear-gradient(135deg, var(--accent), var(--accent-strong));
            color: #111;
            font-weight: 700;
            font-size: 17px;
        }
        button:hover { opacity: 0.92; }

        /* سبينر داخل الزر */
        button.loading {
            position: relative;
            color: transparent;
        }
        button.loading .spinner {
            width: 20px;
            height: 20px;
            border-radius: 50%;
            border: 2px solid rgba(255,255,255,0.2);
            border-top-color: #fff;
            display: inline-block;
            animation: spin 0.8s linear infinite;
        }
        @keyframes spin {
            to { transform: rotate(360deg); }
        }

        .messages {
            margin-bottom: 15px;
        }
        .msg {
            padding: 10px 12px;
            border-radius: 10px;
            margin-bottom: 5px;
            font-size: 14px;
        }
        .msg.ok {
            background: #10351e;
            color: #c3f7c8;
        }
        .msg.err {
            background: #3a1010;
            color: #ffc5c5;
        }
        .accounts {
            margin-top: 15px;
            background: var(--bg-inner);
            padding: 10px;
            border-radius: 10px;
            font-size: 14px;
        }
        .accounts div {
            margin-bottom: 6px;
            border-bottom: 1px solid #222a3a;
            padding-bottom: 4px;
        }
        .dashboard {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
            gap: 12px;
            margin-top: 10px;
        }
        .dash-card {
            background: var(--bg-inner);
            border-radius: 12px;
            padding: 12px;
            text-align: center;
            font-size: 14px;
        }
        .dash-label {
            opacity: 0.7;
            margin-bottom: 4px;
        }
        .dash-value {
            font-size: 20px;
            font-weight: 800;
            color: var(--accent);
        }
        footer {
            margin-top: 35px;
            text-align: center;
            font-size: 20px;
            font-weight: 900;
            color: var(--accent);
            text-shadow: 0 0 12px var(--accent);
        }

        .view-image-btn {
            margin-top: 8px;
        }

        /* مودال الصورة */
        .modal-overlay {
            position: fixed;
            inset: 0;
            background: rgba(0,0,0,0.8);
            display: none;
            align-items: center;
            justify-content: center;
            z-index: 9999;
        }
        .modal-overlay.show {
            display: flex;
        }
        .modal-wrap {
            position: relative;
            max-width: 90vw;
            max-height: 90vh;
        }
        .modal-content {
            background: var(--bg-card);
            padding: 14px;
            border-radius: 14px;
            box-shadow: 0 0 25px rgba(0,0,0,0.7);
            text-align: center;
        }
        .modal-content img {
            max-width: 100%;
            max-height: 60vh;
            border-radius: 10px;
            margin-bottom: 12px;
        }
        .modal-actions {
            display: flex;
            flex-wrap: wrap;
            gap: 10px;
            justify-content: center;
        }
        .modal-actions a,
        .modal-actions button {
            padding: 10px 22px;
            border-radius: 999px;
            border: none;
            cursor: pointer;
            font-weight: 700;
            font-size: 15px;
        }
        .modal-actions a {
            background: linear-gradient(135deg, var(--accent), var(--accent-strong));
            color: #111;
            text-decoration: none;
        }
        .modal-actions .btn-secondary {
            background: transparent;
            border: 1px solid var(--accent);
            color: var(--accent);
        }
        .modal-close {
            position: absolute;
            top: -6px;
            left: -6px;
            border: none;
            background: transparent;
            color: #fff;
            font-size: 22px;
            cursor: pointer;
        }

        /* 📱 موبايل صغير */
        @media (max-width: 480px) {
            .container {
                width: 96%;
                padding: 12px 10px 18px;
            }
            .logo-title {
                font-size: 17px;
            }
            h2 {
                font-size: 16px;
            }
            textarea, input[type="text"], input[type="file"] {
                font-size: 14px;
            }
            button {
                font-size: 14px;
                padding: 9px 22px;
            }
            .dashboard {
                grid-template-columns: repeat(1, minmax(0, 1fr));
            }
        }
        /* 💻 شاشات كبيرة */
        @media (min-width: 900px) {
            .container {
                width: 90%;
                padding: 24px 26px 28px;
                max-width: 1100px;
            }
            h2 {
                font-size: 19px;
            }
            textarea, input[type="text"], input[type="file"] {
                font-size: 16px;
            }
            button {
                font-size: 16px;
            }
            .dashboard {
                grid-template-columns: repeat(3, minmax(0, 1fr));
            }
            .logo-title {
                font-size: 22px;
            }
        }
    </style>
</head>
<body>
<header>
    <div class="logo-box">
        <h1 class="logo-title">NanoBanana Web</h1>
        <p class="logo-sub">واجهة ويب لتوليد وتعديل الصور باستخدام NanoBanana</p>
        <p class="logo-dev">⚡ المطور: Hamza (D9_HR)</p>
    </div>
    <button id="themeToggle" class="theme-toggle">☀️</button>
</header>

<div class="container">

    <div class="messages">
        {% with msgs = get_flashed_messages(with_categories=true) %}
          {% if msgs %}
            {% for cat, m in msgs %}
              <div class="msg {{ 'ok' if cat == 'success' else 'err' }}">{{ m }}</div>
            {% endfor %}
          {% endif %}
        {% endwith %}
    </div>

    <h2>📊 لوحة التحكم</h2>
    <div class="dashboard">
        <div class="dash-card">
            <div class="dash-label">عدد حساباتك</div>
            <div class="dash-value">{{ stats.accounts }}</div>
        </div>
        <div class="dash-card">
            <div class="dash-label">مجموع الاستخدامات</div>
            <div class="dash-value">{{ stats.uses }}</div>
        </div>
        <div class="dash-card">
            <div class="dash-label">عدد الصور المحفوظة</div>
            <div class="dash-value">{{ stats.images }}</div>
        </div>
    </div>

    <h2>🖼️ إنشاء صورة جديدة</h2>
    <form method="post" action="{{ url_for('create_image') }}" id="createForm">
        <label>الوصف (البرومبت):</label>
        <textarea name="prompt" rows="3" required></textarea>
        <button type="submit">إنشاء الصورة</button>
    </form>

    {% if created_image_path %}
    <button type="button"
            class="view-image-btn"
            data-img="{{ url_for('download_created_image', filename=created_image_path) }}"
            data-mode="create">
        عرض الصورة المطلوبة
    </button>
    {% endif %}

    <h2>✏️ تعديل صورة موجودة</h2>
    <form method="post" action="{{ url_for('edit_image') }}" enctype="multipart/form-data" id="editForm">
        <label>الصورة:</label>
        <input type="file" name="image" accept="image/*" required>
        <label>وصف التعديل:</label>
        <textarea name="prompt" rows="3" required></textarea>
        <button type="submit">تعديل الصورة</button>
    </form>

    {% if edited_image_path %}
    <button type="button"
            class="view-image-btn"
            data-img="{{ url_for('download_created_image', filename=edited_image_path) }}"
            data-mode="edit">
        عرض الصورة المطلوبة
    </button>
    {% endif %}

    <h2>🆕 إنشاء حساب NanoBanana جديد يدويًا</h2>
    <form method="post" action="{{ url_for('create_account') }}">
        <button type="submit">إنشاء حساب جديد الآن</button>
    </form>

    <h2>📋 حسابات هذا المتصفح</h2>
    <div class="accounts">
        {% if accounts %}
            {% for acc in accounts %}
            <div>
                📧 {{ acc.email }}<br>
                استخدامات: {{ acc.use_count }}/5<br>
                تاريخ الإنشاء: {{ acc.created_at[:10] if acc.created_at else 'غير معروف' }}
            </div>
            {% endfor %}
        {% else %}
            لا توجد حسابات بعد.
        {% endif %}
    </div>

    <footer>
        ⚡ الموقع من تطوير <strong>Hamza (D9_HR)</strong> ⚡
    </footer>

</div>

<!-- مودال عرض الصورة -->
<div id="imageModal" class="modal-overlay">
    <div class="modal-wrap">
        <button type="button" class="modal-close" id="closeModal">✕</button>
        <div class="modal-content">
            <img id="modalImage" src="" alt="الصورة الناتجة">
            <div class="modal-actions">
                <a id="downloadBtn" href="#" download>حفظ الصورة</a>
                <button type="button" id="retryBtn" class="btn-secondary">إعادة توليد / تعديل</button>
            </div>
        </div>
    </div>
</div>

<script>
    const body = document.body;
    const themeToggle = document.getElementById('themeToggle');
    const savedTheme = localStorage.getItem('nano_theme');
    if (savedTheme === 'light') {
        body.classList.add('light');
    }
    function updateIcon() {
        themeToggle.textContent = body.classList.contains('light') ? '🌙' : '☀️';
    }
    updateIcon();
    themeToggle.addEventListener('click', () => {
        body.classList.toggle('light');
        localStorage.setItem('nano_theme', body.classList.contains('light') ? 'light' : 'dark');
        updateIcon();
    });

    // سبينر عند الإرسال
    function attachLoading(formId) {
        const form = document.getElementById(formId);
        if (!form) return;
        form.addEventListener('submit', function () {
            const btn = form.querySelector('button[type="submit"]');
            if (!btn) return;
            btn.disabled = true;
            btn.classList.add('loading');
            btn.innerHTML = '<span class="spinner"></span>';
        });
    }
    attachLoading('createForm');
    attachLoading('editForm');

    // مودال الصورة
    const modal = document.getElementById('imageModal');
    const modalImage = document.getElementById('modalImage');
    const downloadBtn = document.getElementById('downloadBtn');
    const retryBtn = document.getElementById('retryBtn');
    const closeModal = document.getElementById('closeModal');
    const createForm = document.getElementById('createForm');
    const editForm = document.getElementById('editForm');

    document.querySelectorAll('.view-image-btn').forEach(btn => {
        btn.addEventListener('click', () => {
            const imgUrl = btn.dataset.img;
            const mode = btn.dataset.mode;
            modalImage.src = imgUrl;
            downloadBtn.href = imgUrl;
            retryBtn.dataset.mode = mode;
            modal.classList.add('show');
        });
    });

    function hideModal() {
        modal.classList.remove('show');
    }

    closeModal.addEventListener('click', hideModal);
    modal.addEventListener('click', (e) => {
        if (e.target === modal) hideModal();
    });

    retryBtn.addEventListener('click', () => {
        const mode = retryBtn.dataset.mode;
        hideModal();
        if (mode === 'create' && createForm) {
            createForm.scrollIntoView({ behavior: 'smooth', block: 'center' });
            const ta = createForm.querySelector('textarea[name="prompt"]');
            if (ta) ta.focus();
        } else if (mode === 'edit' && editForm) {
            editForm.scrollIntoView({ behavior: 'smooth', block: 'center' });
        }
    });
</script>

</body>
</html>
"""


# ================== Routes ==================
@app.route("/", methods=["GET"])
def index():
    uid = get_current_user_id()
    user_accs = get_user_accounts(uid)

    simple_accounts = []
    for acc in user_accs:
        simple_accounts.append(
            type(
                "A",
                (),
                {
                    "email": acc.get("email"),
                    "use_count": acc.get("use_count", 0),
                    "created_at": acc.get("created_at", ""),
                },
            )
        )

    total_accounts = len(user_accs)
    total_uses = sum(a.get("use_count", 0) for a in user_accs)
    try:
        total_images = len(
            [
                f
                for f in os.listdir("generated_images")
                if os.path.isfile(os.path.join("generated_images", f))
            ]
        )
    except FileNotFoundError:
        total_images = 0

    created_image_path = session.pop("created_image_path", None)
    edited_image_path = session.pop("edited_image_path", None)

    return render_template_string(
        HTML_TEMPLATE,
        accounts=simple_accounts,
        created_image_path=created_image_path,
        edited_image_path=edited_image_path,
        stats={"accounts": total_accounts, "uses": total_uses, "images": total_images},
    )


@app.route("/create-image", methods=["POST"])
def create_image():
    prompt = request.form.get("prompt", "").strip()
    if len(prompt) < 3:
        flash("الوصف قصير جدًا.", "error")
        return redirect(url_for("index"))

    acc = get_or_create_account_for_user()
    if not acc:
        flash("لم أستطع إنشاء حساب جديد.", "error")
        return redirect(url_for("index"))

    increment_use(acc)

    task_id = create_or_edit_image(acc["session_token"], prompt)
    if not task_id:
        flash("فشل بدء إنشاء الصورة.", "error")
        return redirect(url_for("index"))

    url_img = check_status(task_id, acc["session_token"])
    if not url_img:
        flash("فشل توليد الصورة.", "error")
        return redirect(url_for("index"))

    filename = download_image(url_img, acc["email"])
    if filename:
        session["created_image_path"] = os.path.basename(filename)

    flash("✅ تم إنشاء الصورة.", "success")
    return redirect(url_for("index"))


@app.route("/edit-image", methods=["POST"])
def edit_image():
    if "image" not in request.files:
        flash("لم يتم رفع صورة.", "error")
        return redirect(url_for("index"))

    image_file = request.files["image"]
    prompt = request.form.get("prompt", "").strip()

    if not image_file or image_file.filename == "":
        flash("اختر ملف صورة.", "error")
        return redirect(url_for("index"))

    if len(prompt) < 3:
        flash("الوصف قصير جدًا.", "error")
        return redirect(url_for("index"))

    temp_name = f"{get_current_user_id()}_{int(time.time())}.jpg"
    temp_path = os.path.join("temp_images", temp_name)
    image_file.save(temp_path)

    acc = get_or_create_account_for_user()
    if not acc:
        os.remove(temp_path)
        flash("لم أستطع الحصول على حساب.", "error")
        return redirect(url_for("index"))

    increment_use(acc)

    uploaded_url = upload_image(temp_path)
    os.remove(temp_path)

    if not uploaded_url:
        flash("فشل رفع الصورة.", "error")
        return redirect(url_for("index"))

    task_id = create_or_edit_image(acc["session_token"], prompt, [uploaded_url])
    if not task_id:
        flash("فشل بدء التعديل.", "error")
        return redirect(url_for("index"))

    url_img = check_status(task_id, acc["session_token"])
    if not url_img:
        flash("فشل تعديل الصورة.", "error")
        return redirect(url_for("index"))

    filename = download_image(url_img, acc["email"])
    if filename:
        session["edited_image_path"] = os.path.basename(filename)

    flash("✅ تم تعديل الصورة.", "success")
    return redirect(url_for("index"))


@app.route("/create-account", methods=["POST"])
def create_account():
    uid = get_current_user_id()
    email, password, token = create_nanabanana_account()
    if not token:
        flash("فشل إنشاء الحساب.", "error")
        return redirect(url_for("index"))

    accounts = load_accounts()
    accounts.append(
        {
            "user_id": uid,
            "email": email,
            "password": password,
            "session_token": token,
            "use_count": 0,
            "created_at": datetime.now().isoformat(),
        }
    )
    save_accounts(accounts)

    flash(f"✅ تم إنشاء حساب جديد للبريد: {email}", "success")
    return redirect(url_for("index"))


@app.route("/images/<filename>")
def download_created_image(filename):
    path = os.path.join("generated_images", filename)
    if not os.path.exists(path):
        flash("الملف غير موجود.", "error")
        return redirect(url_for("index"))
    return send_file(path, as_attachment=False)


if __name__ == "__main__":
    print("🌐 NanoBanana Web يعمل على http://127.0.0.1:5000")
    app.run(host="0.0.0.0", port=5000, debug=True)