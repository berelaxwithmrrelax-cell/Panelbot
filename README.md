# ⭐ Star Panel Referral Bot — Complete Setup Guide

## 📁 Folder Structure
```
my_bot/
├── bot.py
├── .env                 ← SECRET (GitHub pe mat daalo!)
├── .gitignore
├── requirements.txt
├── README.md
└── Star__2___1_.html    ← Apna panel file
```

---

## 🛠️ Setup (Step by Step)

### Step 1 — Install karo
```bash
pip install python-telegram-bot[job-queue]==20.7 python-dotenv==1.0.0
```

### Step 2 — Bot ko channels ka Admin banao ✅
- Dono channels mein ja
- Bot ko **Admin** add karo (bas Read Messages permission kaafi hai)

### Step 3 — Run karo
```bash
python bot.py
```

---

## 👤 User Commands
| Command | Kaam |
|---------|------|
| `/start` | Bot shuru karo |
| `/daily` | Roz 0.5 point lo |
| `/leaderboard` | Top referrers dekho |

---

## 👑 Admin Commands
| Command | Kaam |
|---------|------|
| `/stats` | Poori statistics |
| `/users` | Last 10 users |
| `/ban [id]` | User ban karo |
| `/unban [id]` | User unban karo |
| `/checkuser [id]` | Kisi ki details |
| `/suspicious` | Flagged users |
| `/broadcast` | Sabko message |
| `/broadcastjoin` | Sirf no-panel users ko |

---

## 🔒 Anti-Cheat Features
- Self referral block
- Ek user sirf ek hi baar point de sakta hai
- Referred user ko dono channels join karne ke baad hi point milta hai
- Banned users bot use nahi kar sakte

---

## ☁️ 24/7 Hosting (Free)
**Railway.app (Recommended):**
1. railway.app pe account banao
2. New Project → Deploy from GitHub
3. Environment Variables mein `.env` ka content daalo
4. Deploy!

---

## ⚠️ Important
- `.env` file **kabhi** GitHub pe mat daalo
- `bot_data.db` automatically ban jaati hai (database)
- Panel file `Star__2___1_.html` same folder mein honi chahiye
