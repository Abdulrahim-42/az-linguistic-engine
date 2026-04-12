# University Server Install Plan

Bu sənəd universitet serveri üçün konkret quraşdırma planıdır.

Hazırkı məqsəd:

- sistemi serverdə işlətmək
- botu tələbələr üçün canlı saxlamaq
- dataset toplamağa başlamaq
- processing və interim training məntiqini serverə keçirmək

Bu mərhələdə məqsəd tam son production infra qurmaq deyil.

## Hazırkı server reallığı

Hazırda bildiyimiz:

- OS: Ubuntu 24.04
- RAM: 15 GB
- disk boşluğu: çox yaxşıdır
- GPU: görünmür
- Python: 3.12 var
- `ffmpeg`: yoxdur
- `psql`: yoxdur

Bu o deməkdir ki, server:

- bot üçün uyğundur
- ML engine üçün uyğundur
- processing üçün uyğundur
- interim training üçün də istifadə oluna bilər
- amma ağır GPU training üçün son ideal yer deyil

## Bu mərhələdə nə quraşdırılacaq

### Sistem səviyyəsində

- `git`
- `ffmpeg`
- `python3-venv`
- `python3-pip`
- lazım olsa `postgresql` və ya ən azı `postgresql-client`

## Qovluq planı

Serverdə məsləhət görülən quruluş:

```text
/home/saytimiz/az-speech-system/
  apps/
  data/
  artifacts/
  docs/
  run/
  .env
```

Yəni:

- kod ayrı
- data ayrı
- generated artifacts ayrı

## Deployment strategiyası

Bu server üçün ən düzgün ardıcıllıq:

### Phase 1 — Inspection complete

Bu artıq edilib:

- OS baxıldı
- disk və RAM baxıldı
- Python yoxlandı
- GPU yoxlandı
- ffmpeg və psql yoxlandı

### Phase 2 — Runtime dependencies

Burada bunlar qurulacaq:

- `ffmpeg`
- Python virtual environments
- lazımi Python paketləri

### Phase 3 — Repository setup

Burada:

- repo serverə gətiriləcək
- `.env` yaradılacaq
- local storage path serverə uyğunlaşdırılacaq

### Phase 4 — Database strategy

Burada qərar veriləcək:

- PostgreSQL bu serverdə qurulacaq
və ya
- ayrıca serverdə qalacaq

Hazırkı praktik tövsiyə:

- ilkin mərhələdə bu serverdə PostgreSQL qurmaq daha sadədir

Çünki:

- bütün sistem bir yerdə olacaq
- debug daha rahat olacaq

### Phase 5 — Services

Burada ayrı-ayrılıqda iki servis qurulacaq:

- `ml-engine`
- `telegram-bot`

Məsləhət görülən model:

- `systemd` service ilə qalxsınlar
- server restart olsa, avtomatik açılsınlar

## Python strategiyası

Hazırda serverdə `Python 3.12` var.

Bizdə isə lokalda əsas işlək TTS runtime `3.11` üzərində qurulub.

Buna görə iki seçim var:

### Variant A

Serverdə də `Python 3.11` quraşdırmaq

Bu daha təhlükəsizdir, çünki lokal mühitə daha yaxındır.

### Variant B

`Python 3.12` ilə yeni uyğun runtime qurmaq

Bu daha risklidir.

Hazırkı tövsiyə:

- serverdə ayrıca `Python 3.11` qurmaq daha yaxşıdır

## PostgreSQL strategiyası

PostgreSQL hələ də lazımdır.

Onun işi:

- user metadata
- prompt metadata
- submissions
- processing jobs
- training jobs
- speaker / engine metadata

Audio fayllar isə DB-də olmayacaq.

Onlar:

- server diskində
- sonradan ayrıca storage-da

qalacaq.

Yəni model belədir:

- `PostgreSQL` -> metadata
- `data/` -> audio
- `artifacts/` -> generated outputs

## Serverdə ilkin işə düşəcək hissələr

Bu mərhələdə prioritet belədir:

1. `ml-engine`
2. `telegram-bot`
3. `PostgreSQL`
4. data storage path

## Male və female xətti

### Male

Hazırda kişi xətti daha hazırdır:

- `male final engine`
- evaluation
- final manifest
- inference bridge

Yəni serverdə ilk aktiv TTS xətti kimi kişi səsi daha rahat işlədilə bilər.

### Female

Qadın xətti üçün arxitektura hazırdır, amma data yoxdur.

Deməli:

- serverdə qadın xətti də kod olaraq olacaq
- amma real səs verə bilməsi qadın dataset toplandıqdan sonra olacaq

## Bu mərhələdə nə ETMƏYƏCƏYİK

- Docker-a keçməyəcəyik
- Redis/Celery qurmuruq
- Nginx məcburi deyil
- GPU cluster gəlməmiş ağır training optimizasiyasına girmirik

## Qısa real nəticə

Bu server üçün ən doğru plan belədir:

1. serveri hazırlamaq
2. `ffmpeg` və Python mühitini qurmaq
3. repo-nu gətirmək
4. PostgreSQL qərarını vermək
5. əvvəl `ml-engine`
6. sonra `telegram-bot`
7. sonra canlı test

## Növbəti addım

Bu plandan sonra ən doğru əməliyyat:

- server üçün package install mərhələsinə keçmək

Yəni:

- hansı `apt` paketləri qurulacaq
- sonra hansı Python env qurulacaq

ayrı siyahı ilə icra olunmalıdır.
