# AZ Linguistic Engine - Tam İdarəetmə Bələdçisi (GUIDE.md)

Bu sənəd Azərbaycan dili üçün yaratdığınız süni intellekt sistemini tam idarə etmək, işlətmək və gələcəkdə inkişaf etdirmək üçün hazırlanmışdır.

## 1. Sistemin Məntiqi: "Necə İşləyir?"

Bu layihə **iki əsas beyindən** ibarətdir:

1.  **Node.js (Bot & API)**:
    *   İstifadəçi ilə əlaqə qurur (Telegram Bot).
    *   Sorğuları qəbul edir.
    *   Python mühərrikinə "Məni analiz et" və ya "Bunu səsə çevir" deyir.
2.  **Python (AI Engine)**:
    *   Dili başa düşür (NLP): Sözləri hecalara bölür, kök və şəkilçini tapır.
    *   Danışır (TTS): Mətni səs faylına çevirir.

**Axın belədir:**
`İstifadəçi (Telegram)` -> `Node Bot` -> `Python Engine` -> `Cavab (Səs/Analiz)` -> `Node Bot` -> `İstifadəçi`

---

## 2. Sıfırdan İşə Salma (Addım-addım)

Kompüterinizi yenidən başlatdınız və ya layihəni təzə açdınız. Nə etməlisiniz?
Sizə **iki terminal (pəncərə)** lazımdır.

### Terminal 1: Python Beynini İşə Salın
Bu terminal həmişə açıq qalmalıdır ki, sistem "düşünə" bilsin.

1.  Qovluğa daxil olun:
    ```bash
    cd AZ-AI-ECOSYSTEM\python-engine
    ```
2.  Lazımi kitabxanaları yükləyin (ilk dəfə üçün):
    ```bash
    pip install -r requirements.txt
    ```
3.  Serveri başladın:
    ```bash
    # PYTHONPATH=. vacibdir ki, Python modulları bir-birini görsün
    $env:PYTHONPATH="."
    python -m uvicorn api.server:app --host 0.0.0.0 --port 5001
    ```
    *Gözləyin: "Uvicorn running on http://0.0.0.0:5001" yazısını görəndə hazırdır.*

### Terminal 2: Telegram Botunu İşə Salın
Bu terminal botu Telegram-a bağlayır.

1.  Qovluğa daxil olun:
    ```bash
    cd AZ-AI-ECOSYSTEM\node-api
    ```
2.  Lazımi paketləri yükləyin (ilk dəfə üçün):
    ```bash
    npm install
    ```
3.  Botu başladın:
    ```bash
    npm start
    ```
    *Gözləyin: "Node API listening on port 3000" və ya "Bot işləyir..." yazısını görəndə hazırdır.*

**Təbrik edirik!** İndi Telegram-da botunuza yazın, cavab verəcək.

---

## 3. Səs Əlavə Etmək (Custom TTS)

Botun sizin səsinizlə danışmasını istəyirsinizsə:

1.  **Səs Faylını Hazırlayın**:
    *   "Salam, mən Azərbaycan dili botuyam" deyərək səsinizi yazın.
    *   Faylın adı mütləq `sample.ogg` olmalıdır (Telegram OGG formatını sevir, amma MP3 də olar, sadəcə kodda OGG axtarılır).
2.  **Qovluğa Yerləşdirin**:
    *   Kişi səsi üçün: `AZ-AI-ECOSYSTEM/datasets/speech_corpus/male/sample.ogg`
    *   Qadın səsi üçün: `AZ-AI-ECOSYSTEM/datasets/speech_corpus/female/sample.ogg`
3.  **Botda Yoxlayın**:
    *   Telegram-da `/engine neural` (və ya kodda default olaraq `tts` endpointi aktivdir) seçin.
    *   `/voice kişi` və ya `/voice qadın` yazın.
    *   Hər hansı söz yazın. Bot həmin `sample.ogg` faylını göndərəcək.

*Gələcəkdə bura minlərlə səs faylı qoyub, AI modelini öyrədəcəksiniz.*

---

## 4. Sistemi İnkişaf Etdirmək (Developer Guide)

Layihəni böyütmək üçün hara toxunmalısınız?

### A. Yeni Şəkilçi Əlavə Etmək (NLP)
Əgər bot hansısa sözü düzgün təhlil etmirsə (məsələn, "gələcəyəm"):
1.  Faylı açın: `AZ-AI-ECOSYSTEM/python-engine/data/suffixes.json`
2.  Siyahıya yeni şəkilçini əlavə edin: `"yəm", "əcək"` və s.
3.  Python terminalını `Ctrl+C` ilə dayandırıb yenidən başladın.

### B. Sözün Kökünü Düzəltmək (Lemmatization)
Əgər "gedirəm" sözünün kökünü "ged" yox, "get" kimi görməsini istəyirsinizsə:
1.  Faylı açın: `AZ-AI-ECOSYSTEM/python-engine/nlp/lemma.py`
2.  Lüğətə əlavə edin:
    ```python
    "ged": "get",
    ```

### C. Botun Cavablarını Dəyişmək
Əgər botun salamlaşmasını və ya mesaj formatını dəyişmək istəyirsinizsə:
1.  Faylı açın: `AZ-AI-ECOSYSTEM/node-api/src/bot/bot.js`
2.  `bot.on("message", ...)` hissəsini tapın və `bot.sendMessage` içindəki mətnləri dəyişin.
3.  Node terminalını `Ctrl+C` ilə dayandırıb `npm start` ilə yenidən başladın.

---

## 5. Gələcək Plan (Roadmap)

Bu layihəni nəhəng bir sistemə çevirmək üçün yol xəritəniz:

1.  **Mərhələ 1 (Hazırda buradasınız)**: Sadə NLP (kök/şəkilçi) və Hazır Səs faylı qaytaran sistem.
2.  **Mərhələ 2 (Real TTS)**:
    *   Python tərəfinə **Coqui TTS** və ya **VITS** modelini inteqrasiya edəcəyik.
    *   `/tts` endpointi sadəcə faylı oxumaq əvəzinə, mətni AI ilə real vaxtda səsə çevirəcək.
3.  **Mərhələ 3 (Dataset Tool)**:
    *   Minlərlə cümləni oxuyub səs yazmaq üçün bir alət quracağıq.
4.  **Mərhələ 4 (Tam AI)**:
    *   Sistem artıq sadəcə təhlil etməyəcək, suallara cavab verəcək (LLM inteqrasiyası).

Uğurlar! Hər hansı sualınız olsa, bu sənədə baxın.
