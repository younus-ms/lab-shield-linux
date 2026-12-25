# البناء / Building

الدليل الكامل من الصفر: [`BUILD.ar.md`](BUILD.ar.md) بالعربية، و[`BUILD.en.md`](BUILD.en.md)
بالإنجليزية. وهذه الصفحة ملخّص سريع.

## المتطلبات

- ديبيان 12 (أو أي توزيعة فيها `live-build` 3.x) مع صلاحية جذر.
- حزم البناء: `live-build debootstrap squashfs-tools xorriso`.
- للاختبار: `qemu-system-x86` (و`/dev/kvm` إن توفر، وإلا يعمل QEMU بمحاكاة أبطأ).
- ذاكرة القرص: 12 جيجابايت حرة على الأقل، والبناء الأول يحتاج إنترنت لتنزيل الحزم.

## أمر واحد

```sh
sudo base/tools/build.sh --edition lab --out dist --acceptance
```

المخرجات في `dist/`:

| الملف | ما فيه |
| --- | --- |
| `lab-shield-lab-0.3.1-<تاريخ>-amd64.iso` | الصورة |
| `....iso.sha256` | البصمة |
| `build-lab.log` | سجل البناء الكامل |
| `structure-lab.txt` | فحص سجل الإقلاع وsquashfs |
| `boot-lab.log` | خرج الإقلاع التسلسلي |
| `acceptance-lab.json` | نتيجة اختبار القبول |
| `build-info-lab.json` | الحجم والبصمة والإصدار |

## البناء في GitHub Actions

الملف `.github/workflows/build.yml` يبني على مشغّل فيه جذر، ثم يفحص ملفات الصورة
قبل إقلاعها، ثم يقلعها في QEMU، ويرفع الـISO والسجلات كـartifacts. لا يوضع أي ملف
ثنائي في المستودع.

- التشغيل اليدوي: Actions ثم `build-iso` ثم `Run workflow`، واختر `lab` أو `shield`
  أو `both`. اختيار `both` يبني النسختين في تشغيل واحد، وهو الأرخص عند تغيير شيء
  مشترك بينهما.
- الدفع إلى `main` يبني «معمل» فقط، لأن الدقائق في المستودعات الخاصة تُحسب.
- الكاش يحفظ حزم `live-build` بين التشغيلات، فيصبح البناء التالي أسرع.
- **الفحص قبل الإقلاع بوابة**: خطوة `audit the image's own filesystem` تقرأ ملفات
  الصورة نفسها (PID 1، الحزم، اللغة، الخط، علامة النسخة، الوحدات المفعّلة). أي سطر
  `FAIL` يوقف المهمة، فلا يُقلع إلا على صورة نجحت.
- الإقلاع مسقوف بـ900 ثانية، والبوابة أن الضيف وصل إلى فضاء المستخدم. سطر الاختبار
  الذاتي يُقرأ ويُكتب في الملخص، لكنه تشخيص لا بوابة.
- ما أُثبت فعلاً على النسختين، وما لم يُثبت بعد، مسجّل في `docs/VERIFICATION.md`.

## أخطاء شائعة وحلولها

| الرسالة | المعنى | الحل |
| --- | --- | --- |
| `missing build tool: lb` | live-build غير مثبت | `apt-get install live-build` |
| `this needs root` | شُغّل بدون sudo | `sudo base/tools/build.sh ...` |
| `missing package` من سكربت التحقق | اسم حزمة غير موجود في ديبيان | صحّح الاسم في `package-lists` |
| `no ISO` | فشل lb build | انظر آخر 60 سطراً من `dist/build-lab.log` |
| `NOTE: no self-test line` | الصورة أقلعت لكن الاختبار لم يطبع سطره | تشخيص لا فشل: راجع `boot-<edition>.log` وتأكد أن `console=ttyS0` يعمل |
| `offline audit failed` | فحص ملفات الصورة وجد خللاً قبل الإقلاع | اقرأ جدول الفحص في صفحة التشغيل؛ السطر الذي عليه `FAIL` يسمّي الخلل |
| `WARNING: Noto Naskh Arabic does not resolve` | خط عربي ناقص | راجع `arabic.list.chroot` |

## إعادة البناء النظيف

```sh
make clean
```

يحذف `build/` و`dist/`. الكاش يُحفظ داخل `build/` لذا يُحذف أيضاً.

## تصوير الشاشة بالإنجليزية والعربية / Photographing both languages

الصورة تسأل عن اللغة قبل الجلسة، فتُقلع مرتين وتُصوَّر في كل مرة:

```
bash base/tools/capture-shots.sh --iso dist/lab.iso --edition lab --out shots --lang en --tag en
bash base/tools/capture-shots.sh --iso dist/lab.iso --edition lab --out shots --lang ar --tag ar
```

`--lang` يجيب السؤال كما يجيبه إنسان (مفتاح 1 أو 2)، ثم يسجّل الدخول إلى اللوحة
حتى تُصوَّر اللوحة نفسها لا نافذة كلمة السر. سطر `LABSHIELD-SESSION:` في السجل
التسلسلي هو الدليل على اللغة التي قامت بها الجلسة فعلاً.

