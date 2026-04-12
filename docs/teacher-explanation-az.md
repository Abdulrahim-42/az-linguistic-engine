# Layihədə İstifadə Etdiyimiz Düsturların və Məntiqin Sadə İzahı

Bu faylı müəllim üçün sadə dildə yazıram ki, layihədə istifadə etdiyimiz hesablamalar və onların məqsədi aydın olsun.

## Layihənin əsas məqsədi

Bizim məqsədimiz odur ki:

- istifadəçilər Telegram bot vasitəsilə Azərbaycan dilində səs göndərsin
- həmin səslər yoxlanılsın
- uyğun olan səslər seçilsin
- sistem bu səslərdən öyrənsin
- sonda ayrıca bir nəfərin səsi yox, ümumi bir kişi səsi və ümumi bir qadın səsi yaransın

Yəni məqsəd bir nəfərin səsini klonlamaq deyil.

Məqsəd:

- çox adamın kişi səslərindən yekun kişi səsi
- çox adamın qadın səslərindən yekun qadın səsi

yaratmaqdır.

## Niyə düsturlar istifadə olunur

Səs layihəsində hər şeyi gözlə ölçmək olmur. Sistemə gələn datanın və yaranan nəticənin nə dərəcədə yaxşı olduğunu təxmini ölçmək lazımdır.

Bu düsturlar ona görə istifadə olunur ki:

- səs datasının keyfiyyəti qiymətləndirilsin
- modelin öyrənmə vəziyyəti izlənilsin
- yekun səs mühərrikinin nə qədər hazır olduğu görünsün

Bu hesablamalar riyazi baxımdan “tam elmi son düstur” deyil, daha çox praktiki mühəndislik qiymətləndirməsidir.

## 1. Engine score nədir

Bu, yekun kişi və ya qadın səs mühərrikinin ümumi vəziyyətini göstərən baldır.

Sadə dillə:

- sample sayı çoxdursa yaxşıdır
- fərqli speaker sayı çoxdursa yaxşıdır
- reference səs sayı yetərlidirsə yaxşıdır
- tələffüz və ritm yaxşıdırsa yaxşıdır
- loss aşağıdırsa yaxşıdır

Bunların hamısı birləşdirilib yekun bir bal çıxarılır.

Bu bala biz `engine_score` deyirik.

## 2. Sample score nədir

Bu, sistemdə neçə dənə uyğun səs toplandığını ölçür.

Sadə məntiq:

- sample azdırsa sistem zəifdir
- sample çoxdursa sistem daha yaxşı öyrənə bilər

Bizdə bunu belə hesablayırıq:

`sample_score = total_samples / 50`

Amma bu bal `1.0`-dan yuxarı çıxmır.

Yəni:

- 50 və daha çox yaxşı sample varsa, bu hissə tam bal sayılır

## 3. Speaker count score nədir

Bu, neçə fərqli insanın səsinin istifadə olunduğunu göstərir.

Sadə məntiq:

- tək bir nəfərdən gələn səs yaxşı ümumiləşmir
- çox fərqli adamdan gələn səs daha balanslı model yaradır

Biz bunu belə hesablayırıq:

`speaker_count_score = speaker_count / 5`

Yenə də maksimum `1.0` olur.

Yəni:

- 5 və daha çox fərqli speaker yaxşı vəziyyət sayılır

## 4. Reference score nədir

Bu, canlı səs yaratmaq üçün istifadə etdiyimiz reference səs sayını göstərir.

Sadə dillə:

- sistem mətni səsə çevirəndə bəzi real səs nümunələrindən istiqamət alır
- bu nümunələr nə qədər yetərli olsa, çıxış bir o qədər sabit olur

Ona görə reference sayı da ayrıca ölçülür.

## 5. Speaker balance score nədir

Bu çox vacibdir.

Əgər datasetdə bir nəfərin səsi həddindən artıq çoxdursa, yekun kişi səsi əslində həmin bir nəfərə həddindən artıq oxşamağa başlayar.

Biz bunu istəmirik.

Ona görə sistem baxır:

- səslər balanslı paylanıb?
- yoxsa bir nəfər çox üstünlük təşkil edir?

Əgər bir nəfər həddindən artıq çoxdursa, `speaker_balance_score` aşağı düşür.

Bu o deməkdir ki, dataset balanssızdır.

## 6. Loss nədir

`loss` modelin nə qədər səhv etdiyini göstərən dəyərdir.

Sadə dillə:

- loss böyükdürsə, sistem hələ yaxşı öyrənməyib
- loss kiçikdirsə, sistem daha yaxşı vəziyyətdədir

Yəni:

- loss azalırsa, bu yaxşı əlamətdir

Bizim sistemdə hazırda bu hissə tam real deep learning loss deyil, amma trainer gedişini izləmək üçün istifadə olunur.

## 7. Speaker consistency score nədir

Bu bal onu göstərir ki, yaranan səs eyni səs xarakterini nə qədər sabit saxlayır.

Sadə misal:

- səs bir yerdə qalın, bir yerdə tam başqa xarakterdə çıxırsa, consistency zəifdir
- səs daha stabil və vahiddirsə, consistency yaxşıdır

Bu bal artdıqca sistemin səs sabitliyi daha yaxşı sayılır.

## 8. Pronunciation score nədir

Bu bal tələffüz keyfiyyətini göstərir.

Sadə dillə:

- sözlər daha düzgün səslənirsə, bu bal artır
- tələffüz qarışıqdırsa, bal aşağı olur

Bu hissə Azərbaycan dili üçün çox vacibdir.

Çünki məqsəd sadəcə səs çıxarmaq deyil, düzgün Azərbaycan dili səsi yaratmaqdır.

## 9. Prosody alignment score nədir

Bu bal intonasiya, ritm, pauza və ümumi danışıq axınını göstərir.

Sadə misal:

- sual cümləsi ilə xəbər cümləsi eyni səslənməməlidir
- pauzalar, vurğular və ritm uyğun olmalıdır

Əgər bu uyğunluq yaxşıdırsa, `prosody_alignment_score` yüksək olur.

## 10. Stability score nədir

Bu bal hər speaker üçün ayrıca hesablanır.

Bu, aşağıdakı hissələrə baxır:

- speaker consistency
- pronunciation
- prosody
- loss

Yəni speaker üzrə ümumi öyrənmə stabilliyini göstərir.

Sonra bu speaker stabilliklərinin ortası götürülür.

Bu da bizə ümumi sistem stabilliyi haqqında fikir verir.

## 11. Readiness level nədir

Sonda sistem yekun nəticəyə baxıb bir səviyyə çıxarır:

- `strong`
- `usable`
- `early`
- `weak`

Sadə mənası:

- `strong` -> çox yaxşı vəziyyət
- `usable` -> işləkdir, amma hələ tam son mərhələ deyil
- `early` -> ilkin mərhələdir
- `weak` -> hələ zəifdir

Hazırda kişi səsi üçün nəticə:

- sistem işləyir
- amma daha çox data toplamaq lazımdır

## 12. Hazırkı kişi səsi üçün nəticə nədir

Hazırkı kişi xəttində:

- sistem işləkdir
- botda kişi səsi çıxır
- trainer mərhələsi keçilib
- final engine manifest yaradılıb
- evaluation da çıxarılıb

Amma hələ bəzi risklər var:

- sample sayı azdır
- speaker sayı azdır
- bir speaker çox üstünlük təşkil edir
- tələffüz və stabillik hələ artırılmalıdır

Yəni kişi səsi:

- istifadə oluna bilər
- amma hələ son ideal vəziyyət deyil

## 13. Bu düsturların müəllim üçün ən vacib mənası

Bu layihədə düsturların məqsədi odur ki:

- səs toplama prosesini idarə etmək
- keyfiyyəti ölçmək
- modelin inkişafını izləmək
- “hazırdır ya yox” sualına sayla cavab vermək

Yəni bu düsturlar layihədə qərar verməyə kömək edir.

Məsələn:

- bu dataset training üçün yetərlidirmi?
- bu kişi səsi artıq deploy üçün uyğundurmu?
- daha çox speaker lazımdırmı?
- tələffüz hələ zəifdirmi?

Bu suallara təxmini riyazi cavab verilir.

## 14. Qısa yekun

Bu layihədə istifadə etdiyimiz düsturların əsas işi budur:

- gələn səsləri ölçmək
- öyrənmə keyfiyyətini izləmək
- yekun kişi və qadın səsi yaratmaq üçün sistemin nə qədər hazır olduğunu göstərmək

Yəni düsturlar layihənin içində “ölçü və nəzarət mexanizmi” rolunu oynayır.
