# البنية / Architecture

## الفكرة في سطر

قاعدة تقنية واحدة تُنتج نسختين، والفرق بينهما في طبقة صغيرة فوق القاعدة. أي إصلاح
في القاعدة يصل إلى النسختين معاً، وأي خصوصية لنسخة تبقى في مجلدها.

One technical base produces both editions. The difference between them is a thin
overlay, so a fix in the base lands in both and edition-specific behaviour stays
in its own folder.

## الطبقات

```
base/live-build/            القاعدة المشتركة (تُنسخ أولاً)
  auto/config               قرارات بناء الـISO كلها هنا
  config/package-lists/     base, desktop, arabic, installer
  config/includes.chroot/   ملفات تُوضع داخل الصورة كما هي
  config/hooks/normal/      خطافات تعمل داخل chroot أثناء البناء
  config/hooks/live/        خطاف يعمل عند الإقلاع داخل الجلسة الحية
  calamares/                المثبّت المشترك + علامتان
editions/lab/live-build/    طبقة «معمل» (تُنسخ فوق القاعدة)
editions/shield/live-build/ طبقة «درع»
```

`base/tools/build.sh` ينسخ القاعدة إلى `build/<edition>/` ثم ينسخ الطبقة فوقها،
ثم يضيف التطبيقات من `apps/`، ثم يشغّل `live-build` هناك. المستودع نفسه لا يتلوث
بمخلفات البناء.

## لماذا Debian وليس Ubuntu

سياسة كانونيكال تمنع توزيع بناء معدّل تحت علامات أوبنتو. ديبيان قاعدة يمكن
إعادة توزيعها بحرية، وفيها ما نحتاجه: `live-build`، `Calamares`، دعم عربي كامل،
ودورة إصدارات مستقرة (bookworm + LTS).

## خط الإنتاج خطوة بخطوة

1. **التحقق من الحزم**: `base/tools/verify-packages.py` يقرأ فهرس ديبيان المنشور
   ويتأكد أن كل اسم في قوائم الحزم موجود فعلاً. يفشل قبل البناء لا بعده.
2. **تجميع الشجرة**: القاعدة ثم الطبقة ثم التطبيقات.
3. **`lb config`**: يقرأ `auto/config` ويحدد التوزيعة، المعمارية، الإقلاع
   (syslinux + grub-efi)، وسائط الإقلاع (`boot=live` مع اللغة العربية).
4. **`lb build`**: bootstrap لنظام ديبيان مصغّر، تثبيت الحزم، تشغيل الخطافات،
   ضغط نظام الملفات إلى squashfs، بناء صورة ISO هجينة.
5. **الفحص البنيوي**: وجود سجل إقلاع El Torito وملف `filesystem.squashfs`،
   وبصمة SHA-256.
6. **اختبار القبول**: إقلاع الـISO في QEMU وقراءة سطر الاختبار الذاتي من المنفذ
   التسلسلي.

## الخطافات (hooks) ومتى تعمل

| الخطاف | متى | ماذا يفعل |
| --- | --- | --- |
| `0100-arabic-defaults` | بناء، داخل chroot | يولّد الـlocale، يخبئ الخطوط، يتحقق أن Naskh يُحلّ فعلاً، يضبط لوحة المفاتيح |
| `0200-apps` | بناء | يثبّت تطبيقات Python ويشغّلها فعلياً داخل الصورة؛ خطأ صياغة يفشل البناء |
| `0300-lab-edition` | بناء، نسخة معمل | مستخدم labhub، وحدات systemd، nginx للمرآة والمحتوى، مصدر apt محلي، سكربت التجديد |
| `0400-shield-hardening` | بناء، نسخة درع | قواعد auditd، sysctl، nftables، pwquality، تحديثات تلقائية، قفل الشاشة، إزالة القياس عن بعد |
| `0500-shield-audit-panel` | بناء، نسخة درع | لوحة الإدارة ووحداتها، أدوات التصدير على PATH |
| `0700-desktop-language` | بناء | يولّد تخطيط اللوحة من التطبيقات الموجودة فعلاً، يتحقق من الاثنين واجهةً (GTK)، من الـlocales، ومن ترجمات العربية، ويكتب `/etc/labshield/language-support` |
| `0900-cleanup` | بناء | تنظيف السجلات والكاش، كتابة بصمة النسخة |
| `0100-labshield-selftest` | إقلاع الجلسة الحية | يقيس الذاكرة، اللغة، الخط، المثبّت، خدمة المعمل، المرآة، تشفير LUKS، ويكتب سطراً واحداً للمنفذ التسلسلي |

## اللغتان: النظام والبرامج

لغتان مستقلتان، لا لغة واحدة:

| الإعداد | ما يحكمه | أين يُحفظ | من يقرأه |
| --- | --- | --- | --- |
| لغة النظام | سطح المكتب، اللوحة، القوائم، الحوارات، مدير الملفات | `/etc/default/locale` و`/etc/labshield/language` | PAM، فيرثه كل برنامج في الجلسة |
| لغة البرامج | لوحتا `labhub` و`shield-admin`، وواجهة المتصفح الذي تفتحه الجلسة | `/etc/labshield/program-language` | خادم اللوحة عند تقديم الصفحة، وسياسة المتصفح `intl.locale.requested` |

فمثلاً سطح مكتب إنجليزي مع لوحات عربية هو تركيبة مقصودة وممكنة: الجلسة كلها
`en_US`، والصفحة تُقدَّم بالعربية، والمتصفح بواجهة عربية. ولا يكتب أحدهما فوق
الآخر: لكل إعداد ملفه.

السؤالان يُطرحان على الطرفية الأولى قبل `lightdm`، واحداً بعد الآخر، كل واحد
بمهلة 25 ثانية وافتراضه المحفوظ. وحدة `labshield-language.service` تشغّلها
قبل مدير العرض، فالسؤال لا يعتمد على تعاون lightdm (وهو ما جرّبناه وفشل: جلسة
مخصّصة في `/usr/share/xsessions` قابلها lightdm بشاشته الترحيبية، فبقيت النافذة
خلفها).

تغيير أي من اللغتين لاحقاً من قائمة التطبيقات ← «اللغة» يطرح السؤالين مرة أخرى
بنافذة GTK، يكتب الملفين، ويعيد تشغيل الجلسة. لا إعادة بناء.

حين لا توجد ترجمة لغة ما لبرنامج، يعود البرنامج إلى الإنجليزية بدل أن يخلط
لغتين: `session_language()` في الخادمين تُرجع `en` لأي قيمة غير معروفة.

سطح المكتب نفسه إكسفس كما هو، مع تخطيط لوحة واحد يولّده الخطاف `0700`: قائمة
تطبيقات قابلة للبحث (whisker)، مشغّلات سريعة، قائمة نوافذ، منطقة إشعارات،
ساعة، وأزرار النافذة على اليمين، بسمة وأيقونات Adwaita.

صفحتا اللوحتين تحملان كل نصّهما بالعربية والإنجليزية، ومنه ما وجده الفحص نفسه
(`detail_ar` في `checks.py`)، وتُقلب الصفحة إلى RTL كاملة — تخطيطاً ونصاً —
عندما تكون لغة البرامج عربية. `tests/test_language.py` يفشل إذا بقي نص بلا
ترجمة.

Two independent settings: the system language (desktop, panel, menus, dialogs,
file manager) goes to /etc/default/locale and reaches the session through PAM;
the program language (the edition's panels and the browser the session opens)
goes to /etc/labshield/program-language and is read by the panel server when it
serves the page. An English desktop with Arabic panels is a supported
combination. Both are asked on the console before lightdm, and both can be
changed later from the Applications menu. A program with no translation for the
chosen language falls back to English rather than mixing two.

## ما يفعله التطبيق وماذا لا يفعل

- `labhub`: تسجيل أجهزة، جرد، أوامر من قائمة بيضاء، تجهيز حسابات طلاب، سجل تدقيق.
  **لا** يشارك الشاشة، **لا** يفتح سطح مكتب بعيد، **لا** ينفّذ أمراً خارج القائمة.
- `shield_admin`: يقرأ حالة الجهاز فعلياً ويقول «غير معروف» حين لا يستطيع الحكم.
  **لا** يقول «ممتثل»، ولا يمنح شهادة.
- `audit_export`: يجمع السجلات مع بصمات، ويكشف أي تغيير بعد التصدير. **لا** يثبت
  أن السجلات لم تُعدّل قبل التصدير.
