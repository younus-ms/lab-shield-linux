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

## اللغة وسطح المكتب

السؤال عن اللغة يأتي قبل مدير العرض، لا بعده. وحدة `labshield-language.service`
تعمل قبل `lightdm` على الطرفية الأولى، ترسم شاشة فيها:

```
1)  English
2)  العربية
```

وتقرأ مفتاحاً واحداً بمهلة 25 ثانية، ثم تكتب `LANG` و`LANGUAGE` في
`/etc/default/locale` والجواب في `/etc/labshield/language`. بعدها يقلع
lightdm كما كان ويكتب الدخول التلقائي للمستخدم `lab` في جلسة إكسفس القياسية،
فيرث كل برنامج في الجلسة اللغة عبر PAM: اللوحة، القوائم، الحوارات، مدير
الملفات، المتصفح، وصفحة اللوحة الخاصة بالنسخة.

لماذا على الطرفية وليس في نافذة؟ لأن أول محاولة استعملت جلسة مخصّصة في
`/usr/share/xsessions` تفتح نافذة GTK قبل الجلسة. في الإقلاع الحقيقي شغّل
lightdm جلسته الترحيبية بدل الجلسة المخصّصة، فبقيت النافذة خلف شاشة الدخول
ولم يرها أحد. السؤال قبل مدير العرض لا يعتمد على تعاون أحد.

تغيير اللغة لاحقاً من قائمة التطبيقات ← «اللغة» يستعمل نافذة GTK (هنا توجد
جلسة كاملة)، يكتب نفس الملفين، ويعيد تشغيل الجلسة. لا إعادة بناء.

سطح المكتب نفسه إكسفس كما هو، مع تخطيط لوحة واحد يولّده الخطاف `0700`: قائمة
تطبيقات قابلة للبحث (whisker)، مشغّلات سريعة، قائمة نوافذ، منطقة إشعارات،
ساعة، وأزرار النافذة على اليمين، بسمة وأيقونات Adwaita. العربية تُقلب اللوحة
تلقائياً إلى RTL، فلا يوجد تخطيط ثانٍ يُصان.

صفحتا اللوحتين (`labhub` و`shield-admin`) تحملان كل نصّهما بالعربية
والإنجليزية، ومنه ما وجده الفحص نفسه (`detail_ar` في `checks.py`). الخادم
يحقن لغة الجلسة في الصفحة (`__LABSHIELD_LANG__`)، وللمستخدم مفتاح لغة في رأس
الصفحة. `tests/test_language.py` يفشل إذا بقي نص بلا ترجمة.

The language question runs before the display manager, not inside it: a oneshot
unit draws English/Arabic on tty1, reads one key, and writes the locale into
/etc/default/locale. lightdm then autologs the live user into the stock XFCE
session and PAM hands the language to everything in it. A custom xsessions entry
was tried first and lightdm answered it with its greeter, so the question was
invisible; asking before lightdm depends on nobody's cooperation.

## ما يفعله التطبيق وماذا لا يفعل

- `labhub`: تسجيل أجهزة، جرد، أوامر من قائمة بيضاء، تجهيز حسابات طلاب، سجل تدقيق.
  **لا** يشارك الشاشة، **لا** يفتح سطح مكتب بعيد، **لا** ينفّذ أمراً خارج القائمة.
- `shield_admin`: يقرأ حالة الجهاز فعلياً ويقول «غير معروف» حين لا يستطيع الحكم.
  **لا** يقول «ممتثل»، ولا يمنح شهادة.
- `audit_export`: يجمع السجلات مع بصمات، ويكشف أي تغيير بعد التصدير. **لا** يثبت
  أن السجلات لم تُعدّل قبل التصدير.
