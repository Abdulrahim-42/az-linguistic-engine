# Server Python 3.11 Options

Bu sənəd universitet serverində `Python 3.11` əldə etmək üçün real variantları sadə şəkildə izah edir.

## Problem nədir

Hazırkı server:

- Ubuntu 24.04
- default `python3 = 3.12`

Bizim lokal işlək XTTS runtime isə:

- `TTS==0.22.0`
- `Python < 3.12`

üzərindədir.

Serverdə test zamanı açıq gördük ki:

- `TTS==0.22.0` `Python 3.12` ilə qurulmur

Yəni serverdə XTTS xəttini qaldırmaq üçün ayrıca `Python 3.11` lazımdır.

## Variant 1 — System-wide əlavə repo (deadsnakes PPA)

Bu variantda serverə əlavə PPA qoşulur və sonra `python3.11` qurulur.

Üstünlüklər:

- rahatdır
- sürətlidir
- `apt` ilə idarə olunur

Mənfi tərəflər:

- universitet serverində üçüncü tərəf repo əlavə olunur
- sistem səviyyəsində dəyişiklik edir
- ehtiyatlı mühit üçün bir az risklidir

Bu variant yalnız admin razılığı ilə uyğundur.

## Variant 2 — User-space quraşdırma (tövsiyə olunur)

Bu variantda sistem Python-u dəyişmirik.

Əvəzində:

- `Python 3.11` user qovluğunda ayrıca qurulur

Bu, məsələn:

- `pyenv`
və ya
- source build

ilə edilə bilər.

Üstünlüklər:

- sistem Python-u toxunulmaz qalır
- serverdə risk az olur
- universitet serveri üçün daha təhlükəsizdir

Mənfi tərəflər:

- bir az daha uzun çəkir
- bir neçə build dependency tələb edir

## Variant 3 — 3.12 ilə davam etmək

Bu variant artıq praktik olaraq uyğun deyil.

Səbəb:

- `TTS==0.22.0` `Python 3.12` ilə qurulmur

Yəni bu variant XTTS üçün bağlanıb.

## Mənim tövsiyəm

Universitet serveri olduğu üçün ən düzgün yol:

- `Python 3.11`-i system-wide yox
- user-space şəkildə qurmaqdır

Yəni:

- əsas OS Python 3.12 olduğu kimi qalsın
- XTTS üçün ayrıca 3.11 quraşdırılsın
- `ml-engine` həmin interpreter ilə ayrıca venv qursun

## Nəticə

Ən təhlükəsiz və peşəkar yol:

1. sistem Python-a toxunmamaq
2. ayrıca `Python 3.11` qurmaq
3. XTTS runtime-ı onun üzərində qaldırmaq

Bu, həm lokal işlək mühitə yaxın qalır, həm də serveri az risklə idarə etməyə kömək edir.
