# پرامپت تصاویر برای اسلایدها

اسلایدها الان تصویر پیش‌فرضِ هم‌رنگ پالت دارند (ساخته‌شده با `gen_placeholder_art.py`). اگر خواستید با هوش مصنوعی تصویر بسازید:
در PowerPoint روی تصویر راست‌کلیک کنید ← **Change Picture** ← **From a File**. اندازه و جای تصویر حفظ می‌شود.

**نکات برای همه‌ی پرامپت‌ها**
- روی تصویر **متن ننویسید** (مدل‌ها فارسی و حروف را خراب می‌کنند). متن را خودمان در اسلاید داریم.
- نسبت تصویر باید همان نسبتِ ذکرشده باشد (یا بزرگ‌تر بسازید و در PowerPoint کراپ کنید).
- پالت: Celadon `#BBD8B3` · Sunflower Gold `#F3B61F` · Old Gold `#A29F15` · Black Cherry `#510D0A` · Pitch Black `#191102`
- پس‌زمینه باید روشن باشد (برای ویدیوپروژکتور).

**Negative prompt مشترک:** `text, letters, watermark, logo, photo-realistic faces, dark background, neon, gradient clutter, 3d render`

---

## ۱) اسلاید عنوان (نسبت ۵.۶ : ۷.۵ — عمودی، مثلاً 1680×2250)
فایل جایگزین: `images/slot1_title.png`

```
Flat editorial vector illustration, portrait orientation, light celadon green background (#BBD8B3).
A large stylized vinyl record made of concentric circles in sunflower gold (#F3B61F) and black cherry (#510D0A)
in the upper area, thin concentric rings around it, and below it a row of tall rounded equalizer bars in
black cherry, pitch black (#191102), old gold (#A29F15) and sunflower gold.
Minimal, geometric, clean shapes, generous empty space, no text, matte paper texture, subtle.
```

## ۲) اسلاید «ماتریس / سیستم پیشنهاددهنده» (نسبت ۵.۰ : ۵.۳ — تقریباً مربعی، مثلاً 1500×1590)
فایل جایگزین: `images/slot2_recommender.png`  (در نسخه‌ی پیوست، اسلاید «سیستم پیشنهاددهنده چیست؟»)

```
Flat vector illustration, square-ish composition, very light mint background (#E8F2E4).
A 4x4 grid of rounded square music tiles, each tile showing a minimal vinyl-record icon, colors limited to
celadon green, pale yellow, sunflower gold, black cherry and pitch black.
One tile in the center-right is larger and highlighted with a gold outline, suggesting "the recommended pick".
Clean, geometric, no text, no people.
```

## ۳) اسلاید «حلقه‌ی بازخورد» (نسبت ۵.۰ : ۵.۳، مثلاً 1500×1590)
فایل جایگزین: `images/slot3_feedback_loop.png`

```
Flat vector infographic-style illustration, light mint background (#E8F2E4).
Four circular nodes (gold, old-gold olive, black cherry, pitch black) placed at the top, right, bottom and left
of a circle, connected by thick curved arrows forming a clockwise loop; each node contains a tiny vinyl icon.
A soft celadon circle with a gold dot in the center. Minimal, geometric, no text.
```
> اگر می‌خواهید مفهومی‌تر باشد: به‌جای نودها، یک «گوش‌دادن‌کننده» ← «پیشنهاددهنده» ← «لاگ» بکشید (باز هم بدون متن).

## ۴) اسلاید پایانی (نسبت ۵.۶ : ۷.۵ — عمودی، مثلاً 1680×2250)
فایل جایگزین: `images/slot4_closing.png`

```
Flat editorial vector illustration, portrait orientation, light celadon background.
Large concentric circles radiating from the center in pale mint, pale yellow, celadon, sunflower gold and a
small black cherry core, like sound waves or a vinyl record seen from above.
At the bottom a row of slim rounded equalizer bars in pitch black, black cherry and old gold.
Calm, hopeful mood, minimal, no text.
```

---

## اختیاری (اگر وقت دارید)
- **دم‌پایی/تصویر بخش‌ها (۱۶:۹ یا مربع):** `Abstract flat illustration of a long-tail popularity curve: a few very tall gold bars on the left and a long tail of tiny celadon bars to the right, light background, no text.` — برای اسلاید سوگیری محبوبیت مناسب است.
- **Spark/کلان‌داده:** `Flat vector illustration of data flowing from one big block into four parallel lanes and merging again, colors celadon, gold, black cherry, light background, no text.`
