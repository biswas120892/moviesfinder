
# 🎬 Movie Search + Streaming Bot — Railway Deploy Button সহ

**Features:** English-only details, multi-embed Watch Now (AutoEmbed, 2Embed, VidSrc, EmbedSu, MultiEmbed), premium **Your File** (deep-link to @link_provided_god_bot), 18+ filter, whitelist, auto-delete, VAST-ready wrapper.

---

## ⚡ 1-Click Deploy on Railway (GitHub লাগবে)
এই ZIP ফাইলটা আগে GitHub-এ আপলোড করো (একটা নতুন repo)।
তারপর README-তে নিচের বাটনটা রেখে দাও এবং ক্লিক করো:

[![Deploy on Railway](https://railway.app/button.svg)](https://railway.app/template/new?referralCode=deploy&plugins=nixpacks)

> Button ক্লিকের পরে: **New Project → Deploy** → (build শেষ হলে) bot 24/7 চালু।

**Railway files:** `Procfile`, `railway.json` ইতিমধ্যে আছে — কিছু বদলাতে হবে না।

---

## 🛠 Local/Manual Deploy (Railway UI)
1) Railway → **New Project** → **Empty Project**
2) **Add Service** → **Deploy from GitHub** (তুমি যেই repo-তে এই কোড push করেছো)
3) Deploy complete হলে Logs-এ `Bot started...` টাইপ দেখলেই কাজ শেষ।

---

## 🔑 Config
`config.json` এ তোমার দেওয়া টোকেন/কি বসানো আছে। চাইলে `ADMINS`-এ তোমার Telegram numeric ID যোগ করো।

---

## ▶ Run Locally (optional)
```
pip install -r requirements.txt
python main.py
```

## 🧩 Commands
/start /latest /trending /upcoming /series <name> /setage <age> /subscribe /premiumstatus  
Admin: /grantpremium <user_id>

## ⚠️ Notes
- Bot Token পাবলিক repo-তে রাখলে সিকিউরিটি রিস্ক। প্রাইভেট repo ব্যবহার করাই ভালো।
- আমরা কনটেন্ট **হোস্ট করি না**, শুধু external embeds দেখাই।
