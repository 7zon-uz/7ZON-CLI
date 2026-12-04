<div align="center">

```
████████████
        ████    7ZON CLI
      ████
    ████        Terminaldagi AI yordamchingiz
  ████
████
████████████
```

# ⚡ 7ZON CLI

**Terminalda ishlaydigan AI agent: o'zbek tilida tushunadi, o'zi bajaradi.**

Vazifani oddiy so'z bilan ayting: 7ZON buyruqlarni ishga tushiradi, fayl yozadi va tahrirlaydi,
loyiha bo'ylab qidiradi, rasm va PDF'larni ko'radi, xatolarni tuzatadi. Har bir amaldan oldin ruxsat so'raydi.

[![CI](https://github.com/7zon-uz/7ZON-CLI/actions/workflows/ci.yml/badge.svg)](https://github.com/7zon-uz/7ZON-CLI/actions)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![Platformalar](https://img.shields.io/badge/macOS%20·%20Linux%20·%20Windows%20·%20Termux-ishlaydi-orange)
![License](https://img.shields.io/badge/license-MIT-green)

[O'rnatish](#-ornatish) · [Sozlash](#-sozlash) · [Ishlatish](#-ishlatish) · [Muammolar](#-muammolar-va-yechimlar) · [English](#english)

</div>

---

## 📋 Talablar

| | |
|---|---|
| **Python** | 3.10 yoki yangiroq |
| **Internet** | AI bilan ishlash uchun |
| **Gemini API kaliti** | Bepul: [aistudio.google.com/apikey](https://aistudio.google.com/apikey) |

O'rnatiladigan paketlar faqat sof Python'da yozilgan (`typer`, `rich`), shuning uchun kompilyatsiya talab qilinmaydi va o'rnatish odatda bir daqiqadan kam vaqt oladi.

---

## 📦 O'rnatish

Quyida o'z tizimingizni tanlang. Har bir bo'limda buyruqlarni ketma-ket yozasiz.

### 🍎 macOS (Terminal yoki iTerm)

**1. Python bor-yo'qligini tekshiring:**
```bash
python3 --version
```
Python yo'q bo'lsa, Homebrew orqali o'rnating:
```bash
brew install python
```

**2. 7ZON'ni o'rnating.** Tavsiya etilgan usul `pipx`, u 7ZON'ni alohida muhitga o'rnatadi:
```bash
brew install pipx && pipx ensurepath
```
```bash
pipx install https://github.com/7zon-uz/7ZON-CLI/archive/refs/heads/main.zip
```
<details><summary>pipx'siz o'rnatish</summary>

```bash
python3 -m pip install --user https://github.com/7zon-uz/7ZON-CLI/archive/refs/heads/main.zip
```
</details>

**3. Terminalni yopib, qayta oching** va tekshiring:
```bash
7zon --version
```

---

### 🐧 Linux (Ubuntu, Debian, Fedora, Arch va boshqalar)

**1. Python va pipx'ni o'rnating:**

| Distributiv | Buyruq |
|---|---|
| Ubuntu / Debian / Mint | `sudo apt update && sudo apt install -y python3 python3-pip pipx` |
| Fedora | `sudo dnf install -y python3 pipx` |
| Arch / Manjaro | `sudo pacman -S python python-pipx` |

```bash
pipx ensurepath
```

**2. 7ZON'ni o'rnating:**
```bash
pipx install https://github.com/7zon-uz/7ZON-CLI/archive/refs/heads/main.zip
```

**3. Terminalni qayta oching** va tekshiring:
```bash
7zon --version
```

> Linux'da parollar va tokenlar `~/.7zon/secrets.json` fayliga saqlanadi. Bu faylni faqat siz o'qiy olasiz (ruxsati `600`).

---

### 🪟 Windows (PowerShell yoki Windows Terminal)

**1. Python'ni o'rnating.** [python.org/downloads](https://www.python.org/downloads/) dan yuklab oling. O'rnatish oynasida **"Add python.exe to PATH"** belgisini albatta qo'ying.

Yoki PowerShell'da bitta buyruq bilan o'rnating:
```bash
winget install --id Python.Python.3.13 -e
```

**2. PowerShell'ni yopib, qayta oching** va 7ZON'ni o'rnating:
```bash
py -m pip install --user https://github.com/7zon-uz/7ZON-CLI/archive/refs/heads/main.zip
```

**3. Tekshiring:**
```bash
7zon --version
```

> 💡 Eng yaxshi ko'rinish uchun **Windows Terminal**'dan foydalaning (Windows 11'da standart holda bor).
> 7ZON buyruqlarni **PowerShell**'da bajaradi, parollarni esa **Windows Credential Manager**'da saqlaydi.

---

### 📱 Android (Termux)

**1. Termux'ni o'rnating.** Uni [F-Droid](https://f-droid.org/packages/com.termux/) yoki [GitHub](https://github.com/termux/termux-app/releases) dan oling. Google Play'dagi versiya eskirgan.

**2. Termux'da yozing:**
```bash
pkg update -y && pkg install -y python
```
```bash
pip install https://github.com/7zon-uz/7ZON-CLI/archive/refs/heads/main.zip
```

Yoki tayyor skript bilan o'rnating:
```bash
curl -fsSL https://raw.githubusercontent.com/7zon-uz/7ZON-CLI/main/install-termux.sh -o install-termux.sh && bash install-termux.sh
```

**3. Tekshiring:**
```bash
7zon --version
```

> 7ZON Termux'ni avtomatik taniydi: paketlarni `pkg install` bilan o'rnatadi, havolalarni `termux-open-url` bilan ochadi.
> Telefon xotirasiga kirish uchun bir marta `termux-setup-storage` buyrug'ini bering.

---

## 🔑 Sozlash

**1. Bepul Gemini kalitini oling:** [aistudio.google.com/apikey](https://aistudio.google.com/apikey) → **Create API key** → nusxalang.

**2. Kalitni 7ZON'ga kiriting.** Kalit yozilayotganda ekranda ko'rinmaydi, bu normal holat. Joylab, Enter bosing:
```bash
7zon config set-key
```

Yoki muhit o'zgaruvchisi orqali bering:

| Tizim | Buyruq |
|---|---|
| macOS / Linux / Termux | `export GEMINI_API_KEY="kalitingiz"` |
| Windows PowerShell | `$env:GEMINI_API_KEY="kalitingiz"` |

**3. Ixtiyoriy sozlamalar:**
```bash
7zon config set lang en                  # javob tili: uz | en | ru (standart: uz)
7zon config set model gemini-3.6-flash   # boshqa model (bo'sh qoldirilsa, standart model)
7zon config show                         # joriy sozlamalar
```

<details><summary>Claude modelidan foydalanish</summary>

```bash
pipx inject 7zon-cli anthropic      # yoki: pip install "7zon-cli[claude]"
7zon config set provider claude
7zon config set-key                 # kalitni console.anthropic.com dan oling
```
</details>

---

## 🚀 Ishlatish

### Agent rejimi
```bash
7zon
```
Logo chiqqandan keyin vazifani oddiy so'z bilan yozing:

```
Siz › shu papkada calc.py va uning pytest testlarini yarat, keyin testlarni ishga tushir
Siz › ValueError qaysi fayllarda ishlatilgan?
Siz › ~/Desktop/xato.png da nima bor? tuzatib ber
Siz › git o'rnat va githubga kir
Siz › eslab qol: men pnpm ishlataman
```

Har bir amaldan oldin 7ZON **↑/↓ strelkali menyu** orqali ruxsat so'raydi:
```
Ruxsat berasizmi?  (↑/↓ tanlash, Enter tasdiqlash)
  ❯ Ruxsat
    Barchasiga ruxsat, boshqa so'rama
    Ruxsat emas
```

| Chat buyrug'i | Vazifasi |
|---|---|
| `/help` | Buyruqlar ro'yxati |
| `/undo` | 7ZON qilgan oxirgi fayl o'zgarishini qaytarish |
| `/compress` | Uzun suhbatni qisqa xulosaga aylantirish (bu avtomatik ham bajariladi) |
| `/memory` | Eslab qolingan ma'lumotlar (`7ZON.md`) |
| `/clear` | Suhbatni tozalash |
| `/yolo` | Oddiy amallar uchun ruxsat so'ramaslik |
| `/exit` | Chiqish |

### Tezkor buyruqlar
| Buyruq | Vazifasi |
|---|---|
| `7zon ask "3000-portni band qilgan jarayonni o'chir"` | So'rovdan bitta buyruq yaratadi va tasdiqlasangiz bajaradi |
| `7zon fix -- npm run build` | Buyruqni ishga tushiradi, xato bo'lsa sababini va yechimini aytadi |
| `python app.py 2>&1 \| 7zon fix` | Tayyor xato matnini tahlil qiladi |
| `7zon explain "tar -xzvf a.tar.gz"` | Buyruqni qismlarga bo'lib tushuntiradi |
| `7zon -p "testlarni ishga tushir" --yolo` | Suhbatsiz bajaradi (skriptlar va CI uchun) |
| `7zon secret add GITHUB_TOKEN` | Parol yoki tokenni xavfsiz saqlaydi |

### Imkoniyatlar
- 🛠️ **Asboblar:** buyruq bajarish, fayl o'qish, yozish va tahrirlash, `glob` va `grep` qidiruvi, rasm va PDF ko'rish, internet sahifalarini o'qish.
- 🧠 **Xotira:** `7ZON.md` faylida saqlanadi. `AGENTS.md`, `CLAUDE.md` va `GEMINI.md` fayllarini ham o'qiydi.
- 🔐 **Maxfiy ma'lumotlar:** parol yashirin kiritiladi va AI uni ko'rmaydi. Natijada qiymat `****` bo'lib yashiriladi.
- 🌐 **Kirish:** GitHub, Vercel, Firebase va boshqa xizmatlarga rasmiy CLI orqali brauzerda kiradi.
- 📸 **Instagram:** rasmiy API orqali post, Reels, story, statistika va izohlar bilan ishlaydi.
- 🇺🇿 **Tillar:** o'zbek, ingliz va rus tillarida javob beradi.

---

## 🛡️ Xavfsizlik

- Buyruq va fayl o'zgarishlari **faqat sizning ruxsatingiz bilan** bajariladi.
- Xavfli buyruqlarda (`rm -rf /`, `mkfs`, `curl | sh`, `git push --force` va h.k.) qizil ogohlantirish chiqadi. Standart javob "Ruxsat emas" bo'ladi va bu buyruqlar YOLO rejimida ham so'raladi.
- Parollar quyidagi joylarda saqlanadi:

  | Tizim | Saqlash joyi |
  |---|---|
  | macOS | **Keychain** |
  | Windows | **Credential Manager** |
  | Linux / Termux | `~/.7zon/secrets.json` (ruxsati `600`) |

- AI'ga faqat OS nomi, shell, papka nomi va loyiha fayllarining **nomlari** yuboriladi. Fayl mazmuni faqat siz so'raganda yuboriladi.
- `/undo` buyrug'i 7ZON qilgan fayl o'zgarishlarini qaytaradi.

---

## 🔄 Yangilash va o'chirish

| | Yangilash | O'chirish |
|---|---|---|
| pipx (macOS / Linux) | `pipx install --force https://github.com/7zon-uz/7ZON-CLI/archive/refs/heads/main.zip` | `pipx uninstall 7zon-cli` |
| Windows | `py -m pip install --user --upgrade https://github.com/7zon-uz/7ZON-CLI/archive/refs/heads/main.zip` | `py -m pip uninstall 7zon-cli` |
| Termux | `pip install --upgrade https://github.com/7zon-uz/7ZON-CLI/archive/refs/heads/main.zip` | `pip uninstall 7zon-cli` |

Sozlamalar `~/.config/7zon/` papkasida, ishchi fayllar esa `~/.7zon/` papkasida turadi. 7ZON'ni butunlay o'chirish uchun bu papkalarni ham o'chiring.

---

## 🧯 Muammolar va yechimlar

| Muammo | Yechim |
|---|---|
| `7zon: command not found` | Terminalni yopib qayta oching. pipx bilan o'rnatgan bo'lsangiz, `pipx ensurepath` ni bajaring |
| Windows: `'7zon' is not recognized` | Python o'rnatilayotganda **Add to PATH** belgilanmagan. Python'ni qayta o'rnating yoki `py -m zon7` deb ishga tushiring |
| `error: externally-managed-environment` | `pip` o'rniga `pipx` dan foydalaning |
| Termux: o'rnatish uzoq davom etadi yoki xato beradi | Avval `pkg update -y && pkg upgrade -y` ni bajaring, keyin qayta urinib ko'ring |
| `Gemini bepul tarifining kunlik limiti tugadi` | Bepul tarifda har bir model uchun kunlik limit bor. Ertaga urinib ko'ring yoki AI Studio'da billing ulang |
| `Gemini serveri hozir band (503)` | 7ZON o'zi boshqa modelga o'tadi. Bir daqiqadan keyin yana urinib ko'ring |
| `API kalit noto'g'ri` | `7zon config set-key` bilan kalitni qaytadan kiriting |

---

## 🤝 Hissa qo'shish

```bash
git clone https://github.com/7zon-uz/7ZON-CLI && cd 7ZON-CLI
python3 -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\Activate.ps1
pip install -e ".[dev]"
pytest
```

Xato topsangiz yoki taklifingiz bo'lsa, [Issue oching](https://github.com/7zon-uz/7ZON-CLI/issues).

---

## English

**7ZON CLI** is an AI agent for your terminal. Describe a task in plain words (Uzbek, English or Russian) and it runs commands, writes and edits files, searches your project, looks at images and PDFs, and fixes errors. It asks before every action using an arrow-key menu, and secrets are typed into a hidden prompt the AI never sees. It works on macOS, Linux, Windows (PowerShell) and Android (Termux), and needs only pure-Python dependencies.

```bash
pipx install https://github.com/7zon-uz/7ZON-CLI/archive/refs/heads/main.zip   # Windows: py -m pip install --user <same URL>
7zon config set-key          # free Gemini key: https://aistudio.google.com/apikey
7zon config set lang en
7zon                         # start the agent
```

## License

[MIT](LICENSE) © 7ZON Team
