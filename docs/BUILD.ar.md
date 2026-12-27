# بناء «معمل» و«درع» من الصفر

هذا الدليل يبدأ من جهاز ديبيان أو أوبونتو لا شيء عليه، وينتهي بملفَي ISO قابلين
للإقلاع، كل واحد مُختبَر في QEMU ومعه بصمته. كل أمر وكل مسار مذكور بالاسم. النسخة
الإنجليزية في `docs/BUILD.en.md`.

الطريق القصير: ثبّت الحزم في الخطوة 2، ثم:

```sh
sudo base/tools/build.sh --edition lab --out dist --acceptance
```

---

## 1. ما الذي تبنيه

مستودع واحد ينتج صورتين من قاعدة مشتركة واحدة:

| النسخة | الاسم | ما هي | أين توجد اختلافاتها |
| --- | --- | --- | --- |
| `lab` | «معمل» | جهاز معمل دراسي: لوحة إدارة، مرآة محتوى بلا إنترنت، برامج تعليمية | `editions/lab/live-build/` و`apps/labhub/` |
| `shield` | «درع» | جهاز تحت ضوابط حماية بيانات: تشفير القرص، تدقيق، جدار ناري، لوحة امتثال | `editions/shield/live-build/` و`apps/shield_admin/` و`apps/audit_export/` |

كل ما عدا ذلك مشترك ويسكن في `base/`. الصورة «حية»: الجهاز يقلع من الـISO ويعمل
في الذاكرة، وعلى سطح المكتب مثبّت رسومي اختياري (Calamares).

الصورة تسأل سؤالَي لغة قبل أن تبدأ الجلسة، وكل سؤال مستقل عن الآخر. التفصيل الكامل
في الخطوة 8.

---

## 2. ما تحتاجه

**الجهاز المضيف.** ديبيان 12 (bookworm) أو أوبونتو 24.04، بمعمارية `amd64`.
الصور تُبنى على ديبيان 12، ومشغّل الفحص في GitHub يعمل بأوبونتو، فكلاهما مجرَّب.

**الصلاحيات.** جذر. `live-build` ينشئ chroot وأجهزة loop ونقاط تركيب. لا يوجد
وضع بدون جذر.

**القرص.** 12 جيجابايت حرة تحت المستودع وتحت `/tmp`. البناء الأول ينزّل مئات
الحزم، والبناء التالي يعيد استخدام `build/<edition>/cache`.

**الشبكة.** مطلوبة في البناء الأول، وكل مرة يكون الكاش فيها فارغاً.

**الحزم.** هذه القائمة نفسها التي يثبّتها الفحص الآلي:

```sh
sudo apt-get update
sudo apt-get install -y --no-install-recommends \
  live-build debootstrap squashfs-tools xorriso \
  isolinux syslinux-common syslinux-efi syslinux-utils grub-efi-amd64-bin grub-pc-bin \
  mtools dosfstools qemu-system-x86 ovmf python3-yaml debian-archive-keyring
```

| الحزمة | لماذا |
| --- | --- |
| `live-build debootstrap` | أداة بناء الصورة نفسها |
| `squashfs-tools` | `mksquashfs` يبني ملف نظام الصورة، و`unsquashfs` يفحصه |
| `xorriso` | يكتب الـISO، ويعيد بناءه عند غياب سجل الإقلاع |
| `isolinux syslinux-common syslinux-utils` | ملفات المقلع و`isohybrid` للإقلاع من ذاكرة USB |
| `grub-efi-amd64-bin grub-pc-bin` | إقلاع EFI على الصورة نفسها |
| `mtools dosfstools` | التعامل مع قسم EFI |
| `qemu-system-x86` | اختبار الإقلاع والتصوير |
| `ovmf` | برنامج EFI الوهمي لـQEMU |
| `python3-yaml` | `tests/check_yaml.py` ومدقّق أسماء الحزم |

بايثون 3 موجود على المضيف أصلاً، والسكربتات تستخدمه مباشرة.

---

## 3. إحضار الشيفرة

```sh
git clone https://github.com/younus-ms/lab-shield-linux.git
cd lab-shield-linux
```

المستودع عام، فالأمر أعلاه لا يحتاج حساباً. ولإرسال تعديلات تحتاج صلاحية كتابة
عليه، ومفتاحاً أو رمزاً مضبوطاً للحساب.

---

## 4. خريطة المستودع

| المسار | ما هو |
| --- | --- |
| `VERSION` | الإصدار الذي يُطبع في اسم كل ISO |
| `Makefile` | أوامر سريعة: verify, lint, test, build-lab, build-shield, clean |
| `base/live-build/` | شجرة live-build المشتركة بين النسختين |
| `base/live-build/auto/config` | الملف الوحيد الذي يحدّد شكل الـISO |
| `base/live-build/config/package-lists/*.list.chroot` | حزم مشتركة بين النسختين |
| `base/live-build/config/hooks/normal/*.hook.chroot` | خطافات الـchroot، تُنفَّذ بترتيب الاسم |
| `base/live-build/config/hooks/live/*.hook.live` | خطافات تعمل في الجلسة الحية |
| `base/live-build/config/includes.chroot/` | ملفات تُنسخ كما هي إلى الصورة |
| `base/live-build/calamares/` | إعداد المثبّت الرسومي |
| `base/tools/build.sh` | سكربت البناء، وهو ما تشغّله |
| `base/tools/acceptance-qemu.sh` | يقلع الـISO ويفحص ما يصرّح به الضيف |
| `base/tools/capture-shots.sh` | يقلع الـISO بشاشة ويصوّرها |
| `base/tools/verify-packages.py` | يتأكد من كل اسم حزمة في أرشيف ديبيان |
| `editions/lab/live-build/` | طبقة «معمل»: قائمة حزمها وعلامتها وإعداد مثبّتها |
| `editions/shield/live-build/` | طبقة «درع» بالشكل نفسه |
| `apps/labhub/` | خادم إدارة المعمل وصفحته |
| `apps/shield_admin/` | لوحة ضوابط «درع» وفحوصها وصفحتها |
| `apps/audit_export/` | مصدّر حزم سجلات التدقيق |
| `apps/arabic_tools/` | أدوات التاريخ الهجري والنص العربي |
| `tests/` | اختبارات الوحدة، واختبار «معمل» الكامل، وفحص YAML |
| `docs/` | هذا الدليل وبقية التوثيق |
| `.github/workflows/build.yml` | البناء الآلي: بناء، فحص، إقلاع، تصوير |

البناء لا يكتب داخل المستودع إلا في `build/` (مؤقت وكاش) و`dist/` (المخرجات).
`make clean` يحذفهما.

---

## 5. كيف يُضبط live-build

ملف إعداد واحد: `base/live-build/auto/config`. مشترك عن قصد، فأي إصلاح يصل إلى
النسختين. اسم النسخة يصله كمتغيّر بيئة من `base/tools/build.sh`.

الإعدادات المهمة:

| الخيار | قيمته هنا | لماذا |
| --- | --- | --- |
| `--mode debian` | `debian` | live-build عادي، بلا مسارات أوبونتو |
| `--distribution` | `bookworm` | ديبيان 12 |
| `--archive-areas` | `main non-free-firmware` | فيرموير بلا `contrib` |
| `--security false` | معطّل | الصورة الحية تُبنى من جديد ولا تُرقَّع في مكانها |
| `--binary-images` | `iso` | ملف واحد هجين، قرص وUSB |
| `--bootloader` | `syslinux,grub-efi` | BIOS وEFI من الملف نفسه |
| `--apt-recommends false` | معطّل | يبقي الصورة قرب 1.2 جيجابايت بدل 2 |
| `--bootappend-live` | `console=tty0 console=ttyS0,115200n8 locale=ar_EG.UTF-8 keyboard-layouts=us,ara keyboard-options=grp:alt_shift_toggle` | طرفية تسلسلية للفحص، عربية افتراضية، ولوحة لاتينية أولاً والعربية على Alt+Shift |
| `--cache true --cache-stages "bootstrap rootfs"` | مفعّل | البناء الثاني أسرع بكثير |

لـ`--apt-recommends false` نتيجة يجب معرفتها: `xfce4` لا يجلب خادم X معه، ولهذا
يُذكر `xserver-xorg` صراحةً في
`base/live-build/config/package-lists/desktop.list.chroot`. بدونه يبدأ lightdm
وتبقى الشاشة سوداء.

طبقة النسخة تُنسخ فوق القاعدة قبل البناء:

```sh
cp -a base/live-build/.              build/<edition>/
cp -a editions/<edition>/live-build/. build/<edition>/
```

أي أن ما في `editions/<edition>/live-build/` يتغلّب على المسار نفسه في `base/`،
وبهذا تُضبط علامة النسخة (`etc/labshield/edition`) وقائمة حزمها.

---

## 6. بناء نسخة

```sh
sudo base/tools/build.sh --edition lab --out dist
sudo base/tools/build.sh --edition shield --out dist
```

وأضف `--acceptance` ليقلع الناتج في QEMU في نهاية البناء:

```sh
sudo base/tools/build.sh --edition lab --out dist --acceptance
```

| الخيار | معناه |
| --- | --- |
| `--edition lab\|shield` | أي نسخة (مطلوب) |
| `--out DIR` | أين يذهب الـISO والسجلات (افتراضياً `dist`) |
| `--acceptance` | إقلاع الـISO في QEMU بعد البناء |
| `--skip-verify` | تجاوز فحص أسماء الحزم عبر الشبكة (بناء بلا إنترنت) |
| `--memory MB` | ذاكرة إقلاع الفحص (افتراضياً 2048) |

و`make build-lab` و`make build-shield` يفعلان الشيء نفسه مع `--acceptance`.

البناء البارد يستغرق 25 إلى 40 دقيقة على جهاز حديث، معظمها تنزيل الحزم وفكّها.
والبناء الدافئ بالكاش من 10 إلى 20 دقيقة.

ما يخرج في `dist/`:

| الملف | ما فيه |
| --- | --- |
| `lab-shield-<edition>-<version>-<date>-amd64.iso` | الصورة |
| `....iso.sha256` | بصمتها، يكتبها البناء |
| `build-<edition>.log` | سجل live-build الكامل |
| `structure-<edition>.txt` | سجل إقلاع الـISO وقائمة أعلاه |
| `inside-<edition>.txt` | نظام ملفات الصورة، مقتصراً على ملفات المشروع |
| `build-info-<edition>.json` | الحجم والبصمة والإصدار والأساس |
| `boot-<edition>.log` | خرج الإقلاع التسلسلي |
| `acceptance-<edition>.json` | نتيجة ذلك الإقلاع محلَّلة |
| `rebuild-<edition>.log` و`patch-<edition>.log` | يظهران فقط إذا اضطر البناء لإصلاح سجل الإقلاع أو قائمة الإقلاع |

إذا انقطع البناء، فـ`build/<edition>/` مؤقت ويُحذف بأمان.

---

## 7. اختبار الـISO في QEMU

هذا هو الأمر نفسه الذي يشغّله الفحص الآلي:

```sh
./base/tools/acceptance-qemu.sh \
  --iso dist/lab-shield-lab-0.3.1-20261225-amd64.iso \
  --edition lab \
  --log dist/boot-lab.log \
  --report dist/acceptance-lab.json \
  --memory 2048 --timeout 900
```

يقلع بـ`-display none` ويقرأ الطرفية التسلسلية. الصورة تشغّل اختباراً ذاتياً عند
الإقلاع وتطبع سطر JSON واحداً `LABSHIELD-SELFTEST: {...}`، والسكربت يحلّله إلى
`acceptance-<edition>.json`.

شكل النجاح:

```
PASS booted
PASS locale ar_EG.UTF-8
PASS labhub active
PASS mirror answers apt
...
```

والسكربت يثبت أيضاً أن الضيف وصل إلى فضاء المستخدم. يجرّب تسريع العتاد أولاً ثم
يعود إلى المحاكاة، فيعمل على جهاز بلا `/dev/kvm` ولو ببطء.

الحقول المفيدة في JSON الاختبار الذاتي عند وجود خلل: `locale`، `locale_file`،
`cmdline_locale`، `language_default`، `language_session`،
`program_language_default`، `program_language_session`، `chooser`،
`session_entry`، `whisker_menu`، `panel_config`، `ar_translations`،
`desktop_version`.

---

## 8. سؤالا اللغة، وأين تُكتب كل إجابة

هذا أكثر ما يُسأل عنه، لذا كُتب بالتفصيل.

**من يسأل.** `/usr/local/bin/labshield-language-console` يشغّله
`labshield-language.service`، وهو مرتّب `Before=lightdm.service` ويعمل على
`/dev/tty1`. أي أن السؤال على الطرفية قبل وجود أي سطح مكتب. يسأل مرتين: أولاً لغة
واجهة النظام، ثم لغة البرامج. كل سؤال ينتظر 25 ثانية ثم يُبقي اللغة التي كانت.
المفتاحان `1` و`2` للجواب.

**ماذا يكتب.** إعدادان مستقلان في مكانين، يقرأ كل واحد منهما قارئ مختلف:

| السؤال | يُكتب في | من يقرأه |
| --- | --- | --- |
| لغة واجهة النظام (سطح المكتب، اللوحة، القوائم، النوافذ، مدير الملفات) | `/etc/default/locale` (`LANG` و`LANGUAGE`) و`/etc/labshield/language` و`/run/labshield/language` | PAM يسلّم `LANG` لكل برنامج في الجلسة، ومنه سطح المكتب وكل ما يفتحه |
| لغة البرامج (صفحة لوحة النسخة، والبرامج التي تفتحها الجلسة) | `/etc/labshield/program-language` و`/run/labshield/program-language` و`/etc/firefox-esr/policies.json` (`intl.locale.requested`) | `apps/labhub/labhub_server.py` و`apps/shield_admin/shield_admin.py` عند تقديم الصفحة، والمتصفح لواجهته |

لا يمسّ أيٌّ من الكتابين الآخر. سطح مكتب إنجليزي مع لوحة عربية تركيبة مدعومة،
والعكس كذلك.

**كيف تقرّر لوحة الخادم.** الدالة `session_language()` في الخادمين، بهذا الترتيب:

1. متغيّر البيئة `LABSHIELD_LANG` إذا كان `en` أو `ar` (مفيد لاختبار صفحة بلا
   إعادة إقلاع)،
2. `/run/labshield/program-language`،
3. `/etc/labshield/program-language`،
4. وإلا `en`، فالقيمة الناقصة أو المجهولة تعطي إنجليزية لا خليطاً.

**تغيير الافتراضي في الصورة.** يُكتب الافتراضي وقت البناء في
`base/live-build/config/hooks/normal/0700-desktop-language.hook.chroot`:

```sh
if [ ! -s /etc/labshield/language ]; then
	printf 'ar\n' > /etc/labshield/language
fi
if [ ! -s /etc/labshield/program-language ]; then
	cp /etc/labshield/language /etc/labshield/program-language
fi
```

لتشحن افتراضياً مختلفاً، عدّل سطر `printf`، أو ضع ملفاً في
`editions/<edition>/live-build/config/includes.chroot/etc/labshield/program-language`
يحتوي `en` أو `ar`. سكربت السؤال يقرأ الملفين نفسهما كقيمة احتياطية، فالافتراضي
المضبوط هنا هو ما يُبقي عليه السؤال غير المُجاب.

**تغييره بلا إعادة بناء.** في قائمة التطبيقات مدخل «Language / اللغة»، وهو
`/usr/local/bin/labshield-language-switch`. يسأل السؤالين نفسهما، ويكتب الجوابين
في `/run/labshield/` وفي `~/.config/labshield/` وفي `/etc/labshield/`، ثم يعيد
تشغيل الجلسة لتعود كل النوافذ باللغة الجديدة.

**منتقي اللغة على سطح المكتب** هو `/usr/local/bin/labshield-language`، نافذة GTK
صغيرة تقبل `--what system|program` و`--default` و`--print-default`. سكربت
الطرفية ومدخل القائمة يستخدمانه، ولهذا تتطابق صياغة السؤالين في كل مكان.

**لوحة المفاتيح.** كما هي عن قصد: لاتينية أولاً، والعربية على `Alt+Shift`
(`keyboard-layouts=us,ara keyboard-options=grp:alt_shift_toggle` في
`base/live-build/auto/config`).

---

## 9. إضافة حزمة أو حذفها

الحزم في ملفات `*.list.chroot`، اسم حزمة في كل سطر، والتعليق بـ`#`:

| الملف | يسري على |
| --- | --- |
| `base/live-build/config/package-lists/base.list.chroot` | النسختين |
| `base/live-build/config/package-lists/desktop.list.chroot` | النسختين |
| `base/live-build/config/package-lists/arabic.list.chroot` | النسختين |
| `base/live-build/config/package-lists/installer.list.chroot` | النسختين |
| `editions/lab/live-build/config/package-lists/lab.list.chroot` | «معمل» فقط |
| `editions/shield/live-build/config/package-lists/shield.list.chroot` | «درع» فقط |

أضف السطر، ثم تأكّد أن الاسم موجود فعلاً في ديبيان قبل أن تصرف بناءً كاملاً:

```sh
make verify
```

يشغّل `base/tools/verify-packages.py --suite bookworm` على أرشيف ديبيان الحي ويفشل
على أي اسم لا يجده. خطأ إملائي يُكتشف هنا يكلّف ثانية، ويُكتشف في `lb build`
يكلّف البناء.

الحذف هو حذف السطر. تحذيران:

* قد يعتمد عليه شيء آخر. و`--apt-recommends false` يخفي ذلك، لأن apt لن يضيف
  الاعتماد الناقص كتوصية.
* `apps/shield_admin/checks.py` في نسخة «درع» يفحص حزمه هو. حذف إحداها يحوّل ذلك
  الضابط إلى نتيجة «غير مطبَّق»، وهي نتيجة صادقة لكنها ظاهرة.

---

## 10. الإصدار والبصمة

الإصدار من ملف `VERSION` في جذر المستودع، ويُطبع في اسم الـISO وفي عنوان قائمة
الإقلاع وفي `/etc/labshield/version-number` داخل الصورة.

ارفع الإصدار مع كل تغيير تنشره. إعادة البناء بالاسم نفسه تُغيّر البايتات خلف رابط
وزّعته سابقاً بصمت، فتصبح بصمة أعطيتها أمس لا تطابق اليوم.

```sh
printf '0.3.2\n' > VERSION
```

**فخ يستحق المعرفة.** `git` يقرّر أولاً هل تغيّر الملف من حجمه ووقت تعديله. تعديل
يبقي الحجم كما هو، مثل `0.3.0` إلى `0.3.1`، قد لا يراه `git add` فيخرج الإيداع
بلا التغيير. بعد إيداع رفع الإصدار، تحقّق من القيمة المُودَعة لا من الملف على القرص:

```sh
git show HEAD:VERSION
```

إن ظهرت القيمة القديمة، `touch` الملف ثم أودِع مرة أخرى.

البصمة يكتبها البناء:

```sh
(cd dist && sha256sum lab-shield-lab-0.3.1-20261225-amd64.iso > lab-shield-lab-0.3.1-20261225-amd64.iso.sha256)
```

وإن احتجت حسابها يدوياً لأي سبب، فذلك السطر هو المهمة كلها. انشر `.sha256` بجوار
الـISO، لا بدلاً منه.

---

## 11. النشر

لكل نسخة وسم إصدار ثابت، فإعادة البناء تستبدل الملف بدل تكديس الإصدارات:

* الوسم `iso-lab` يحمل `lab-shield-lab-<version>-<date>-amd64.iso` وبصمته
* الوسم `iso-shield` يحمل `lab-shield-shield-<version>-<date>-amd64.iso` وبصمته

الفحص الآلي يفعل ذلك في خطوة «attach the ISO to a release» بـ`gh release upload
--clobber`. ويدوياً:

```sh
gh release view iso-lab || gh release create iso-lab --title "lab-shield lab live image"
gh release upload iso-lab dist/lab-shield-lab-0.3.1-20261225-amd64.iso \
  dist/lab-shield-lab-0.3.1-20261225-amd64.iso.sha256 --clobber
```

ملف الإصدار هو نقطة التسليم الدائمة. تخزين الـartifacts في الخطة المجانية محدود،
ولهذا يُسمح لخطوة رفع الـartifact في الفحص الآلي بالفشل؛ المهم هو الرفع إلى
الإصدار.

إذا عدّلت `.github/workflows/build.yml` برمز وصول شخصي، يُرفض الدفع ما لم يحمل
الرمز نطاق `workflow`. بلا هذا النطاق، عدّل الملف من محرّر GitHub في المتصفح،
فالإيداع يتم بجلسة متصفحك.

---

## 12. العقبات التي واجهناها فعلاً

كل واحدة منها كلّفت وقتاً حقيقياً، وهي بترتيب احتمال لقائها.

**1. خطافات لا تُنفَّذ.** live-build في ديبيان يقرأ
`config/hooks/normal/*.hook.chroot`. أما live-build 3.0~a57 في أوبونتو فيقرأ فقط
`config/hooks/*.chroot` في المستوى الأعلى ويتجاهل `normal/` بصمت. العلامة بناء
يطبع «Begin executing hooks...» ثم لا يفعل شيئاً: لا عربية، لا وحدات، لا لوحة.
`base/tools/build.sh` ينسخ كل `normal/*.hook.chroot` مستوى واحداً إلى الأعلى قبل
البناء، فيعمل التخطيطان. وإذا شغّلت `lb build` بنفسك، تخسر ذلك النسخ.

**2. لا سجل إقلاع.** على بعض المضيفين ينتج live-build صورة بلا سجل El Torito، فلا
تقلع. `build.sh` يفحص وجود سجل إقلاع حقيقي (`xorriso -report_el_torito`)، وإن غاب
يعيد بناء الـISO بـ`xorriso -as mkisofs` مع isolinux. يحتاج ذلك المسار `isolinux`
و`syslinux-utils`؛ بدونهما تحصل على تحذير وملف لا يقلع.

**3. قائمة الإقلاع تنتظر إلى ما لا نهاية.** الصورة الحية تأتي بـ`timeout 0`، وهو
صحيح لإنسان وخاطئ لكل إقلاع آلي. `build.sh` يرقّعه إلى `timeout 50` (خمس ثوان)
داخل الـISO النهائي.

**4. شاشة سوداء بعد مدير العرض.** `--apt-recommends false` يعني أن `xfce4` لا
يجلب خادم X. ولهذا يُذكر `xserver-xorg` صراحةً في `desktop.list.chroot`. إن قلّصت
تلك القائمة، فأبقه.

**5. فحص الخط العربي.** `fonts-noto-core` يحوي Naskh Arabic، والخطاف يتحقق منه
بـ`fc-match` بدل الثقة باسم الحزمة. إن ظهر تحذير من الفحص، فسطح المكتب سيعرض
مربّعات بدل حروف عربية.

**6. بوابة فحص تعرف نسخة واحدة.** خطوة الفحص في الفحص الآلي تقرأ ملفات الصورة
نفسها. فحص مكتوب على `usr/lib/labhub/ui/index.html` يفشل في كل بناء لنسخة «درع»،
لأن تلك النسخة بلا labhub. صار الفحص يختار المسار حسب النسخة:

```yaml
if [ "${{ matrix.edition }}" = "lab" ]; then
  check "the panel page reads the program language" "unsquashfs -cat /tmp/fs.squashfs usr/lib/labhub/ui/index.html 2>/dev/null | grep -q LABSHIELD_LANG"
else
  check "the panel page reads the program language" "unsquashfs -cat /tmp/fs.squashfs usr/lib/shield/ui/index.html 2>/dev/null | grep -q LABSHIELD_LANG"
fi
```

أي بوابة جديدة تقرأ ملفاً داخل الصورة عليها أن تجيب السؤال نفسه للنسختين.

**7. الإجابة عن السؤال الثاني على الطرفية التسلسلية.** سكربت السؤال يطبع
`LABSHIELD-LANGUAGE-ASK system` و`LABSHIELD-LANGUAGE-ASK program` على `/dev/ttyS0`.
العلامة الأولى تصل دائماً. الثانية لا: بحلول ذلك الوقت يكون getty قد امتلك المنفذ،
وقد تضيع الكتابة. سكربت تصوير ينتظر العلامة الثانية ينتظر نافذة السؤال نفسها (25
ثانية) حتى تنتهي، ثم يرسل مفتاحه إلى لا شيء، فتبقى لغة البرامج على افتراضيها بلا
أي إشارة. لذلك يجيب `base/tools/capture-shots.sh` على تأخير ثابت أربع ثوانٍ بعد
الجواب الأول، ويثبت النتيجة من سطر الجلسة:

```
LABSHIELD-SESSION: language=en program=ar lang=en_US.UTF-8
```

هذا السطر، يطبعه `/usr/local/bin/labshield-session-report`، يسمّي الإعدادين اللذين
قامت بهما الجلسة فعلاً. وهو الدليل. أما صورة طرفية سوداء فليست دليلاً.

**8. رفع إصدار لم يحدث.** راجع الخطوة 10: التعديلات التي تبقي الحجم كما هو قد لا
يراها git. تحقّق بـ`git show HEAD:VERSION` بعد الإيداع.

**9. جلسة X مخصّصة مع autologin في lightdm.** محاولة السؤال من داخل مدخل
`xsessions` مخصّص، مع توجيه `autologin-session=` في lightdm إليه، انتهت بأن عرض
lightdm شاشته الترحيبية بدل الجلسة. الآلية التي تعمل هي الموجودة في الشجرة: اسأل
على `tty1` من وحدة systemd مرتّبة `Before=lightdm.service`، اكتب الجوابين، ثم دع
lightdm يبدأ جلسة XFCE عادية.

**10. إطار أسود في QEMU.** مع `-display none` رجع الإطار أسود حتى لقائمة الإقلاع،
فلا شيء يُصوَّر. `capture-shots.sh` يضيف `-vnc 127.0.0.1:9 -vga std` ويأخذ صور
`screendump` عبر مقبس المراقبة. اختبار الإقلاع يبقى على `-display none` لأنه يقرأ
نصاً لا بكسل.

**11. مخرجات مملوكة للجذر.** البناء يعمل بـ`sudo`، فيصير `dist/` و`build/` مملوكين
للجذر. إن لم تستطع خطوة لاحقة بمستخدمك الكتابة فيهما:

```sh
sudo chown -R "$(id -u):$(id -g)" dist build
```

**12. حصة الـartifacts.** في الخطة المجانية قد يفشل رفع الـartifact في الفحص
الآلي برسالة «Artifact storage quota has been hit». تلك الخطوة
`continue-on-error: true` لهذا السبب: الـISO يصل إلى الإصدار، والتشغيل يبقى ناجحاً.

---

## 13. ما ليس مؤتمتاً

بصراحة، لأن التوثيق يجب ألا يَعِد بأكثر مما تثبته الاختبارات:

* **التثبيت** الكامل غير المراقَب على القرص. الجلسة الحية مُختبَرة، وتثبيت
  Calamares ليس كذلك.
* **العرض بعد تسجيل الدخول** في أي من اللوحتين. تسجيل الدخول الآلي لا يتجاوز
  مطالبة كلمة السر، فكل صورة تُظهر الصفحة خلف نافذة الدخول.
* أي شيء على **عتاد حقيقي**. كل الاختبارات في QEMU، بذاكرة 2 جيجابايت ورسوميات
  محاكاة.
* اتجاه **شريط لوحة XFCE**. صفحة اللوحة تنعكس للعربية، أما الشريط بأيقونات
  التشغيل فيبقى من اليسار إلى اليمين.

`docs/VERIFICATION.md` يحمل القائمة الحالية بما أُثبت وكيف.

---

## 14. مرجع سريع

```sh
# مرة واحدة
sudo apt-get install -y --no-install-recommends \
  live-build debootstrap squashfs-tools xorriso isolinux syslinux-common \
  syslinux-efi syslinux-utils grub-efi-amd64-bin grub-pc-bin mtools dosfstools \
  qemu-system-x86 ovmf python3-yaml debian-archive-keyring

# فحص سريع قبل البناء
make lint && make test && make verify

# البناء
sudo base/tools/build.sh --edition lab    --out dist --acceptance
sudo base/tools/build.sh --edition shield --out dist --acceptance

# اختبار ISO بلا إعادة بناء
./base/tools/acceptance-qemu.sh --iso dist/<iso> --edition lab \
  --log dist/boot-lab.log --report dist/acceptance-lab.json --memory 2048 --timeout 900

# تصوير الإعدادين متقاطعين
bash base/tools/capture-shots.sh --iso dist/<iso> --edition lab --out shots \
  --system-lang en --program-lang ar --tag sys-en-prog-ar --timeout 320
bash base/tools/capture-shots.sh --iso dist/<iso> --edition lab --out shots \
  --system-lang ar --program-lang en --tag sys-ar-prog-en --timeout 320

# تنظيف
make clean
```
