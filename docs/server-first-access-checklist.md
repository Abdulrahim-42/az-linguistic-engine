# Server First Access Checklist

Bu fayl universitet serverinə ilk dəfə qoşulanda nələri etməli olduğumuzu sadə və təhlükəsiz şəkildə göstərir.

## Məqsəd

İlk girişdə məqsəd deploy etmək deyil.

İlk məqsəd budur:

- serverin vəziyyətini anlamaq
- mövcud mühiti yoxlamaq
- bizə uyğun olub-olmadığını görmək
- heç nəyi korlamadan məlumat toplamaq

## İlk girişdə nə ETMƏMƏLİYİK

- dərhal layihəni quraşdırmamaq
- sistem paketlərini kor-koranə update etməmək
- mövcud servisləri dayandırmamaq
- PostgreSQL və ya Python-u səbəbsiz dəyişməmək
- müəllimin verdiyi serverdə təsadüfi cleanup etməmək
- parol, token, DB məlumatlarını repo və log fayllarına yazmamaq

## İlk girişdə nə etməliyik

### 1. Ümumi sistem məlumatı

Bu komandalarla ümumi vəziyyəti yoxlamaq:

```bash
uname -a
cat /etc/os-release
whoami
pwd
hostname
```

Məqsəd:

- Linux distribusiyasını görmək
- hansı user ilə daxil olduğumuzu bilmək
- server host adını öyrənmək

### 2. Disk və yaddaş vəziyyəti

```bash
df -h
free -h
```

Məqsəd:

- diskdə nə qədər boş yer var
- RAM kifayətdirmi

XTTS və audio dataset üçün bu hissə vacibdir.

### 3. CPU və GPU yoxlaması

```bash
lscpu
nvidia-smi
```

Əgər `nvidia-smi` işləmirsə:

- ya GPU yoxdur
- ya da driver hazır deyil

Bu nəticə çox vacibdir, çünki training və XTTS performansı buna bağlıdır.

### 4. Python və pip yoxlaması

```bash
python3 --version
which python3
pip3 --version
```

Bizə əsasən `Python 3.11` lazımdır.

Əgər başqa versiya varsa, sonra ayrıca virtual environment quracağıq.

### 5. FFmpeg yoxlaması

```bash
ffmpeg -version
which ffmpeg
```

Audio processing və XTTS üçün lazımdır.

### 6. Git yoxlaması

```bash
git --version
```

Layihəni serverə təmiz şəkildə gətirmək üçün lazımdır.

### 7. PostgreSQL vəziyyəti

Əgər serverdə PostgreSQL varsa:

```bash
psql --version
```

Sonra ehtiyac olsa:

```bash
systemctl status postgresql
```

Qeyd:

- ilk girişdə DB-yə toxunmuruq
- sadəcə mövcud olub-olmadığını görürük

### 8. Port və servis yoxlaması

```bash
ss -tulpn
```

Məqsəd:

- hansı portlar artıq istifadə olunur
- `5001`, `5432` kimi portlarda başqa servis varmı

### 9. Fayl yerləşdirmə qərarı

İlk girişdə bunu da müəyyənləşdirmək lazımdır:

- layihə hansı qovluqda saxlanılacaq
- dataset hansı diskdə saxlanılacaq
- artifacts ayrıca qovluqda olacaqmı

Məsləhət görülən məntiq:

- `app` ayrı
- `data` ayrı
- `artifacts` ayrı

## İlk girişdən sonra çıxarılacaq qərarlar

Bu suallara cavab tapılmalıdır:

- serverdə GPU varmı?
- Python 3.11 quruludurmu?
- FFmpeg varmı?
- PostgreSQL lokal olacaq, yoxsa ayrıca?
- dataset üçün disk sahəsi yetərlidirmi?
- layihəni harada yerləşdirəcəyik?

## İlk girişdən sonra HƏLƏ deploy ETMİRİK

Deploy üçün bundan sonra ayrıca mərhələ olacaq:

1. server inspection nəticəsini yazmaq
2. deployment plan çıxarmaq
3. əvvəl `ml-engine`
4. sonra `telegram-bot`

Yəni ilk giriş yalnız tanışlıq və qiymətləndirmə mərhələsidir.
