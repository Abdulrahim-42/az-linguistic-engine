# Server Package Install Plan

Bu sənəd universitet serverində ilk real quraşdırma mərhələsi üçündür.

Məqsəd:

- lazımi paketləri quraşdırmaq
- artıq və lazımsız paketlərdən qaçmaq
- sistemi qarışdırmadan mərhələli qurmaq

## Əsas prinsip

İlk mərhələdə yalnız bunları quraşdırırıq:

- layihəni işlətmək üçün mütləq lazım olanlar
- audio processing üçün lazım olanlar
- Python virtual environment qurmaq üçün lazım olanlar

Hələlik qurmuruq:

- Docker
- Redis
- Celery
- Nginx
- GPU paketləri

## 1. Minimum sistem paketləri

Serverdə ilk mərhələdə bu paketlər lazımdır:

```bash
sudo apt update
sudo apt install -y git ffmpeg python3-venv python3-pip build-essential
```

### Niyə lazımdır

- `git` -> repo gətirmək üçün
- `ffmpeg` -> audio processing və XTTS üçün
- `python3-venv` -> virtual environment yaratmaq üçün
- `python3-pip` -> Python paketlərini qurmaq üçün
- `build-essential` -> bəzi Python paketləri compile tələb edə bilər

## 2. PostgreSQL üçün ilkin seçim

Əgər PostgreSQL-i bu serverdə quracağıqsa:

```bash
sudo apt install -y postgresql postgresql-contrib postgresql-client
```

Əgər hələ DB-ni dərhal bu serverdə qurmuruqsa, minimum olaraq:

```bash
sudo apt install -y postgresql-client
```

### Niyə

- `postgresql` -> lokal DB server
- `postgresql-client` -> `psql` və yoxlama üçün

## 3. Python strategiyası

Hazırda serverdə `Python 3.12` var.

Lokal işlək XTTS runtime isə `3.11` üzərində test olunub.

Ona görə ən təhlükəsiz tövsiyə:

- imkan varsa serverdə ayrıca `Python 3.11` qurulsun

Amma bunu ilk paket mərhələsində dərhal etmirik.

Əvvəl minimum paketləri qururuq, sonra Python qərarı veririk.

## 4. ML Engine üçün Python paketləri

Hazırkı əsas runtime tələbləri bunlardır:

- `fastapi`
- `uvicorn`
- `pydantic`
- `requests`
- `numpy`
- `soundfile`
- `pydub`
- `psycopg[binary]`
- `webrtcvad-wheels`
- `torchcodec`
- `torch==2.5.1`
- `torchaudio==2.5.1`
- `transformers==4.41.2`
- `TTS==0.22.0`

Bu siyahı hazırda bu fayldadır:

- [requirements-xtts-runtime.txt](c:/Users/ASUS/Desktop/text-to-speech/apps/ml-engine/requirements-xtts-runtime.txt)

## 5. Telegram bot üçün Python paketləri

Bot üçün əsas paketlər:

- `python-telegram-bot`
- `python-dotenv`
- `pydub`
- `requests`
- `psycopg[binary]`

Bu siyahı bu fayldadır:

- [requirements.txt](c:/Users/ASUS/Desktop/text-to-speech/apps/telegram-bot/requirements.txt)

## 6. Hazırda aktiv olmayan və ya ikinci dərəcəli paketlər

Bəzi paketlər hazır requirements içində olsa da, cari məhsul istiqamətində əsas xətt deyil:

- `cloudinary`
- `edge-tts`

Səbəb:

- `edge-tts` artıq əsas kişi səs xəttində istifadə olunmur
- `cloudinary` də hazırkı aktiv TTS xəttinin mərkəzində deyil

Yəni server quraşdırmada prioritet belədir:

- əsas runtime işləsin
- sonra lazımdırsa bu paketlərə baxarıq

## 7. İlk icra sırası

Serverdə paket quraşdırma ardıcıllığı belə olmalıdır:

### Step 1

```bash
sudo apt update
```

### Step 2

```bash
sudo apt install -y git ffmpeg python3-venv python3-pip build-essential
```

### Step 3

DB qərarına görə bunlardan biri:

```bash
sudo apt install -y postgresql postgresql-contrib postgresql-client
```

və ya

```bash
sudo apt install -y postgresql-client
```

## 8. Bu mərhələdən sonra nə olacaq

Paketlər qurulandan sonra növbəti mərhələ:

- repo setup
- `.env` hazırlığı
- Python env qurulması
- `ml-engine`
- `telegram-bot`

Yəni bu sənəd yalnız ilk `apt` quraşdırma mərhələsini əhatə edir.
