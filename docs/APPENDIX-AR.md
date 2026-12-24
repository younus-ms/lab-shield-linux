# الملحق العربي: شرح كل جزء من المشروع

هذا الملحق مكتوب لمن لم يبنِ صورة ISO من قبل، لكنه يعرف كيف يستخدم الطرفية. يشرح
كل ملف ولماذا وُجد، ثم خط البناء بالترتيب، ثم التشغيل اليومي، ثم الأعطال المعروفة.
كل ما هو مكتوب هنا مطابق للكود الموجود في المستودع. وما لم يُنفَّذ بعد مكتوب أنه
لم يُنفَّذ، لا أنه «قيد التطوير» بلا تفصيل.

> English summary: a walkthrough of every file and stage, written against the code
> that ships. Where something is not implemented yet, the text says so.

---

## 0. كيف تقرأ هذا الملحق

كل قسم يبدأ بملخص إنجليزي قصير، ثم الشرح العربي. الأوامر تُكتب بالإنجليزية لأنها
تُنفَّذ كما هي.

---

## 1. خريطة المستودع

> English: the tree splits into a shared base, two thin edition overlays, four
> Python apps, build tools, tests and docs.

```
lab-shield-linux/
├── VERSION                     رقم إصدار النسختين معاً
├── Makefile                    أوامر قصيرة للتحقق والاختبار والبناء
├── base/live-build/            القاعدة المشتركة بين النسختين
├── base/live-build/calamares/  المثبّت الرسومي وعلامتاه
├── base/tools/                 أدوات: بناء، تحقق، مرآة، اختبار قبول
├── editions/lab/               ما يخص «معمل» فقط
├── editions/shield/            ما يخص «درع» فقط
├── apps/                       التطبيقات التي تعمل داخل الصورة
├── tests/                      اختبارات تعمل دون جذر ودون جهاز افتراضي
└── docs/                       هذا الملف ورفاقه
```

القاعدة هي 80% من العمل. الطبقتان صغيرتان عمداً: قائمة حزم، ملف تقسيم، ملف علامة،
وملف يقول للخطافات أي نسخة هذه.

---

## 2. الملفات ملفاً ملفاً

### 2.1 `base/live-build/auto/config`

> English: the single place that decides the ISO's shape: distribution, architecture,
> bootloaders, live boot parameters, compression.

هذا الملف هو عقل البناء. يشغّل `lb config` بخيارات ثابتة:

| الخيار | القيمة | لماذا |
| --- | --- | --- |
| `--distribution` | `bookworm` | ديبيان 12، قاعدة حرّة قابلة لإعادة التوزيع |
| `--architectures` | `amd64` | معمارية أجهزة المعامل الشائعة |
| `--binary-images` | `iso-hybrid` | يقلع من قرص أو من ذاكرة USB |
| `--bootloaders` | `syslinux,grub-efi` | إقلاع قديم وحديث معاً |
| `--debian-installer` | `none` | المثبّت عندنا Calamares لا d-i |
| `--apt-recommends` | `false` | لا تُسحب توصيات غير لازمة على جهاز بذاكرة 2 جيجابايت |
| `--apt-indices` | `false` | الفهرس يُعاد بناؤه على الجهاز من المرآة |
| `--bootappend-live` | `boot=live components ... locale=ar_EG.UTF-8 keyboard-layouts=ara,us` | العربية من أول لحظة في الجلسة الحية |
| `--compression` | `xz` | أصغر حجماً، والبناء مرة واحدة |

آخر سطر `"$@"` يمرّر أي خيار إضافي، وهكذا تستطيع تجربة خيار دون تعديل الملف.

### 2.2 قوائم الحزم

> English: four shared lists plus one per edition. Every name is checked against the
> live Debian archive before a build starts.

| الملف | المحتوى | ملاحظة |
| --- | --- | --- |
| `base.list.chroot` | 31 حزمة أساسية: systemd، live-boot، شبكة، أدوات | أساس مشترك |
| `desktop.list.chroot` | XFCE خفيف مع LightDM | أثقل من نافذة، وأخف من GNOME |
| `arabic.list.chroot` | `task-arabic-desktop`، خطوط Noto وAmiri، ibus | العربية أولاً |
| `installer.list.chroot` | Calamares وإعدادات ديبيان الخاصة به | المثبّت |
| `editions/lab/.../lab.list.chroot` | LibreOffice، Tux Paint، GCompris، Thonny، nginx، dnsmasq | تعليمي |
| `editions/shield/.../shield.list.chroot` | cryptsetup، auditd، nftables، pwquality، chrony | ضوابط الجهاز |

قاعدة مهمة: كل حزمة تُكتب باسمها في ديبيان فقط. `base/tools/verify-packages.py`
يقرأ فهرس الأرشيف المنشور ويفشل قبل البناء إن كان اسم غير موجود. في أول تشغيل كشف
أن `fonts-noto-naskh-arabic` غير موجود كحزمة مستقلة في ديبيان 12، لأن خط Naskh
يأتي داخل `fonts-noto-core`، فحُذف الاسم وأُضيف فحص داخل الخطاف يتأكد أن الخط
يُحلّ فعلاً عبر `fc-match`.

### 2.3 الملفات التي تُوضع في الصورة `config/includes.chroot/`

> English: files copied verbatim into the image. No script runs here, so what you
> read is what lands on disk.

| الملف | ما يفعله |
| --- | --- |
| `etc/default/locale` | `LANG=ar_EG.UTF-8`، والإنجليزية في `LANGUAGE` كبديل |
| `etc/locale.gen` | يولّد `ar_EG` و`ar_SA` و`en_US` |
| `etc/default/keyboard` | `ara,us` مع `Alt+Shift` للتبديل |
| `etc/fonts/conf.d/69-arabic-preferred.conf` | يجعل Naskh الخط المفضل للعربية بدل خط لاتيني بلا حروف عربية كاملة |
| `etc/xdg/autostart/arabic-prayer.desktop` | يشغّل تنبيه الصلاة عند الدخول |
| `etc/skel/.config/arabic-tools/config.json` | مدينة افتراضية القاهرة وطريقة الهيئة المصرية |
| `usr/local/bin/arabic-tools` | غلاف ينادي `/usr/lib/arabic-tools/cli.py` |
| `usr/local/bin/labshield-help` | صفحة مساعدة قصيرة بالعربية |
| `etc/issue` | شاشة الدخول النصية |

### 2.4 الخطافات `config/hooks/`

> English: build-time hooks run inside the chroot; the live hook runs inside the
> booted live session and prints one machine-readable line to the serial console.

**خطافات البناء (normal):**

1. `0100-arabic-defaults.hook.chroot`
   يولّد الـlocale، يخبئ الخطوط، **يتحقق** أن `Noto Naskh Arabic` يُحلّ ويطبع تحذيراً
   إن لم يكن، يضبط متغيرات ibus، يضبط لوحة المفاتيح، ويتأكد من وجود جدول الشهور
   الهجرية ويطبع عدد أشهره.
2. `0200-apps.hook.chroot`
   ينسخ صلاحيات التنفيذ، يشغّل `py_compile`، ثم **يشغّل التطبيق فعلياً** داخل الصورة:
   `cli.py hijri` و`cli.py prayer --city cairo --json`، ولنسخة معمل يشغّل
   `labhub_server.py --help`، ولنسخة درع يشغّل `checks.py --root /`. أي خطأ صياغة
   أو وحدة ناقصة تُفشل البناء هنا لا على جهاز المعلم.
3. `0300-lab-edition.hook.chroot` (نسخة معمل فقط)
   مستخدم نظام `labhub`، مجلدات `/var/lib/labhub` و`/srv/labhub/content`، قالب
   `/etc/labhub/agent.json`، وحدات systemd، `labhub-enrol` للانضمام، `labhub-status`،
   موقع nginx يخدم المرآة والمحتوى، مصدر apt محلي، `lab-mirror-refresh`، إعداد
   `dnsmasq` غير مُفعّل، ومجلد المقررات.
4. `0400-shield-hardening.hook.chroot` (نسخة درع فقط)
   قواعد auditd، إعداد الاحتفاظ بالسجلات، sysctl، nftables، pwquality، التحديثات
   التلقائية، قفل الشاشة عبر dconf، umask، إزالة حزم القياس عن بعد، إيقاف خادم SSH
   إن وُجد، AppArmor، chrony، وملف `build-profile.json` يسجّل الضوابط المطبقة.
5. `0500-shield-audit-panel.hook.chroot` (نسخة درع فقط)
   لوحة الإدارة ووحداتها، `shield-checks` و`shield-export` و`shield-verify` على PATH،
   وملف يشرح كيف تُقرأ كلمة المرور الأولى.
6. `0900-cleanup.hook.chroot`
   تنظيف الحزم والسجلات، تصفير `machine-id`، وكتابة `/etc/labshield/version`.

**خطاف الإقلاع (live):**

`0100-labshield-selftest.hook.live` يعمل داخل الجلسة الحية بصلاحية جذر عند كل إقلاع.
يقيس: الذاكرة الكلية، اللغة الافتراضية، هل يُحلّ خط Naskh، هل Calamares موجود،
حالة `labhub-server` (نسخة معمل)، هل `apt-get update` ينجح من المرآة المحلية،
هل `cryptsetup luksFormat` و`open` ينجحان على ملف مؤقت (نسخة درع)، حالة auditd،
وعدد سلاسل nftables. ثم يكتب سطراً واحداً:

```
LABSHIELD-SELFTEST: {"edition":"lab","mem_total_mb":1968,...}
```

هذا السطر هو ما يقرأه سكربت القبول. الاختبار يقيس ولا يدّعي: لو لم يكن شيء موجوداً
يكتب ذلك في السطر.

### 2.5 المثبّت `base/live-build/calamares/`

> English: Calamares configs. The shared files set Arabic defaults; each edition
> overrides the partition module and the branding.

| الملف | ما يفعله |
| --- | --- |
| `settings.conf` | ترتيب صفحات المثبّت ونمط العمل |
| `modules/welcome.conf` | شاشة الترحيب، وتخطّي فحص الإنترنت لأن التثبيت يعمل دون إنترنت |
| `modules/locale.conf` | `ar_EG` و`ar` افتراضياً |
| `modules/keyboard.conf` | `ara,us` مع `Alt+Shift` |
| `modules/partition.conf` | التقسيم الافتراضي: مسح القرص، ext4، تبديل صغير |
| `modules/users.conf` | حساب محلي، كلمة مرور 12 حرفاً على الأقل، بلا دخول تلقائي |
| `modules/finished.conf` | زر إعادة التشغيل |
| `branding/lab/` و`branding/shield/` | الاسم والصور والألوان وشاشة الشرائح |

`editions/shield/live-build/calamares/modules/partition.conf` يقلب التشفير إلى
`enableLuksAutomatedPartitioning: true` مع `luksGeneration: luks2`، ونسخة معمل
تُبقيه `false` لأن جهاز المعمل مشترك وفقدان كلمة سر التشفير يعني إعادة تثبيت.

### 2.6 طبقتا النسختين `editions/`

> English: each edition is a small overlay: package list, partition default,
> installer settings, and a marker file the hooks read.

| الملف | ما يفعله |
| --- | --- |
| `config/package-lists/*.list.chroot` | حزم النسخة |
| `calamares/modules/partition.conf` | التشفير افتراضي أو لا |
| `calamares/settings.conf` | أي علامة يستخدم المثبّت |
| `config/includes.chroot/etc/labshield/edition` | كلمة واحدة: `lab` أو `shield`، وهي ما تقرأه الخطافات |
| `config/includes.chroot/etc/labshield/version-number` | رقم الإصدار داخل الصورة |

الفكرة: الخطافات لا تعرف النسخة من اسم الملف، بل من هذا الملف. لذلك يمكن بناء
نسخة ثالثة لاحقاً بإضافة مجلد وكتابة كلمة واحدة.

### 2.7 أدوات البناء `base/tools/`

> English: four scripts: build, verify package names, build an offline mirror, and
> boot-test the ISO.

| السكربت | ما يفعله | يحتاج جذراً؟ |
| --- | --- | --- |
| `build.sh` | يجمع الشجرة، يتحقق، يشغّل live-build، يفحص الـISO، يكتب بيانات البناء | نعم |
| `verify-packages.py` | يتحقق من كل اسم حزمة في فهرس ديبيان المنشور | لا |
| `mirror-build.py` | يبني مرآة apt كاملة من قائمة حزم | لا |
| `acceptance-qemu.sh` | يقلع الـISO في QEMU ويكتب سجل الإقلاع التسلسلي وتقريراً؛ سطر الاختبار الذاتي تشخيص لا حكم | لا (يحتاج qemu) |

### 2.8 التطبيقات `apps/`

> English: four Python applications, standard library only, so they run on a lab
> machine with no internet and no extra packages.

| التطبيق | الملفات | ما يفعله |
| --- | --- | --- |
| `arabic_tools` | `praytimes.py`, `hijri.py`, `cli.py`, `prayer_notify.py`, `hijri_table.json` | مواقيت الصلاة فلكياً، التقويم الهجري من جدول شهور، تنبيه سطح المكتب |
| `labhub` | `labhub_server.py`, `labhub_agent.py`, `ui/index.html`, `units/` | إدارة معمل كامل من جهاز واحد |
| `shield_admin` | `checks.py`, `shield_admin.py`, `ui/index.html`, `units/` | فحص الضوابط وعرضها وتصدير السجلات |
| `audit_export` | `audit_export.py` | حزمة سجلات قابلة للتحقق |

كلها بلا مكتبات خارجية: لا `pip`، لا `npm`، لا اتصال شبكي إلا ما تختاره أنت.
هذا قرار متعمد: أقل سطح هجوم، وأسهل تدقيق، ويعمل على جهاز بلا إنترنت.

### 2.9 الاختبارات `tests/`

> English: 25 unit tests plus a full end-to-end test of labhub. All run without
> root, without a VM and without network.

| الملف | يغطي |
| --- | --- |
| `test_arabic_tools.py` | 11 اختباراً: مواقيت مقابل قيم مسجّلة، ترتيب، الهجري، واجهة الأوامر |
| `test_shield.py` | 14 اختباراً: فحوص الضوابط تنقلب عند كسرها، وتبديل zram لا يُحسب عطلاً، وتصدير التدقيق وكشف التعديل |
| `labhub_e2e.py` | خادم ووكيل حقيقيان: تسجيل، أمر، تنفيذ، نتيجة، رفض، تجهيز حساب، تدقيق |
| `shield_fixture.py` | يبني شجرة جذر اصطناعية متصلّبة للاختبار واللقطات |
| `ui_shot.py` | يلتقط لقطة للواجهتين عبر Chrome بلا واجهة |
| `check_yaml.py` | يحلّل كل ملفات YAML |
| `run-all.sh` | يشغّل كل ما سبق |

### 2.10 سير عمل GitHub Actions `.github/workflows/build.yml`

> English: one lint job, then a matrix build job that builds the ISO, audits the
> image's own filesystem before booting it, boots it in QEMU, and uploads artifacts.

تفصيله في القسم 6.

---

## 3. خط البناء من البداية للنهاية

> English: nine stages, in order, with what each one produces.

1. **التحقق من البيئة**: `build.sh` يتأكد أنك جذر وأن `lb` و`debootstrap` و`xorriso`
   و`mksquashfs` موجودة، وإلا يشرح ما ينقص ويخرج.
2. **تجميع الشجرة**: ينسخ `base/live-build/` إلى `build/<edition>/`، ثم ينسخ
   `editions/<edition>/live-build/` فوقه. الملف الذي يوجد في الطبقة يحل محل مثيله
   في القاعدة.
3. **إضافة المثبّت والتطبيقات**: `calamares/` تُنسخ إلى
   `config/includes.chroot/etc/calamares/`، والتطبيقات إلى
   `config/includes.chroot/usr/lib/`.
4. **التحقق من الحزم**: `verify-packages.py` على قوائم الحزم بعد الدمج.
5. **`lb config`**: يقرأ `auto/config` ويكتب إعدادات البناء.
6. **`lb build`**: أربع مراحل داخلية: bootstrap (نظام ديبيان مصغّر)، chroot
   (تثبيت الحزم وتشغيل الخطافات)، binary (ضغط squashfs وتجهيز الإقلاع)، ثم ISO.
   هنا تُنزَّل الحزم من ديبيان، ولهذا يحتاج البناء الأول إنترنت.
7. **الفحص البنيوي**: `xorriso` يتأكد من سجل إقلاع El Torito ووجود
   `filesystem.squashfs`، وتُحسب بصمة SHA-256.
8. **تسمية المخرجات**: `lab-shield-<edition>-<version>-<date>-amd64.iso` مع ملف
   بصمة وملف `build-info-<edition>.json`.
9. **القبول، على مرحلتين** (إن طُلب `--acceptance`): إقلاع في QEMU بذاكرة 2
   جيجابايت يكتب `boot-<edition>.log`، ثم قراءة ما تحقّق داخل الجلسة الحية.
   المرحلة الأولى هي سجل الإقلاع الحقيقي: هل وصل الضيف إلى فضاء المستخدم؟ والثانية
   فحوص تُجرى على ملفات الصورة نفسها بلا إقلاع، وهي في سير العمل قبل الإقلاع.
   سطر الاختبار الذاتي يُقرأ ويُذكر، لكنه ليس بوابة: غيابه يُكتب ولا يُسقط المهمة.
   ما أُثبت فعلاً وما لم يُثبت مسجّل في `docs/VERIFICATION.md`.

زمن البناء المتوقع على جهاز حديث: 20 إلى 40 دقيقة أول مرة، وأقل بعد ذلك بفضل الكاش.

---

## 4. المرآة دون إنترنت: كيف تُبنى وكيف تُستخدم

> English: `mirror-build.py` resolves the dependency closure of a package list
> against the Debian index, downloads only those .deb files, and writes a real apt
> repository. The image already points apt at it.

### 4.1 لماذا مرآة لا مجرد نسخة من الحزم

المعمل بلا إنترنت لا يستطيع `apt-get install`. الحل ليس قائمة أوامر محفوظة، بل
مستودع حزم كامل: فهرس `Packages` وبصمات و`Release`، فيعمل `apt` كما يعمل مع ديبيان
تماماً، بما في ذلك حل التبعيات.

### 4.2 كيف تُبنى

```sh
sudo lab-mirror-refresh
# أو يدوياً على أي جهاز فيه إنترنت:
python3 base/tools/mirror-build.py --suite bookworm --out /srv/lab-mirror \
    --packages-file /usr/share/labshield/mirror-packages.txt
```

ما يحدث بالترتيب:

1. تنزيل `dists/bookworm/main/binary-amd64/Packages.xz` من ديبيان وقراءته.
2. قراءة قائمة الحزم المطلوبة (`mirror-packages.txt`، وهي كل حزم الصورة).
3. حساب الإغلاق التبعي: لكل حزمة، تُضاف تبعياتها مهما تعمّقت. عند وجود بديل
   (`a | b`) يُؤخذ الأول المتاح. أي حزمة لا تُحلّ تُكتب في `unresolved` ولا تُسقَط
   بصمت.
4. تنزيل ملفات `.deb` فقط، والتحقق من بصمة SHA-256 لكل ملف مقابل الفهرس.
5. بناء `pool/` ثم `Packages` و`Packages.gz` عبر `dpkg-scanpackages`، ثم `Release`
   ببصمات MD5 وSHA-256.
6. كتابة `mirror-manifest.json` فيه العدد والتبعيات غير المحلولة وحجم التنزيل
   وسطر مصدر apt الجاهز.

### 4.3 كيف يستخدمها جهاز المعمل

داخل الصورة يوجد `/etc/apt/sources.list.d/lab-mirror.list`:

```
deb [trusted=yes] file:/srv/lab-mirror lab main
```

فيصبح `sudo apt-get update` و`sudo apt-get install <حزمة>` يعملان بلا إنترنت.

`trusted=yes` لأن المرآة غير موقّعة: مفتاح توقيع محلي يحتاج إدارته على كل جهاز،
وهي نسخة محلية من ديبيان في شبكة مغلقة. إن كان في المعمل خادم متصل بالإنترنت،
الأفضل توقيع المرآة بمفتاح محلي وإزالة `trusted=yes`. هذا مذكور في ملف المصدر نفسه.

### 4.4 بقية أجهزة المعمل

جهاز المعلم يشغّل nginx ويقدّم `/srv/lab-mirror` على المسار `/mirror/`. بقية
الأجهزة تكتب في مصدرها:

```
deb [trusted=yes] http://<عنوان-جهاز-المعلم>/mirror lab main
```

### 4.5 التجديد

مؤقت systemd أسبوعي (`lab-mirror-refresh.timer`) يشغّل السكربت. إن لم يكن هناك
شبكة يطبع «no network: keeping the existing mirror» وينتهي بلا ضرر.

### 4.6 التحقق من المرآة

```sh
python3 base/tools/mirror-build.py --verify /srv/lab-mirror
```
يتأكد من وجود الفهرس و`Release` وعدد ملفات `.deb`. وقد جُرّب فعلياً: مرآة من 10
حزم، ثم `apt-get update` و`apt-get download htop` منها بنجاح.

---

## 5. مدير المعمل: التجهيز والاستخدام

> English: one machine runs the server and the panel; every other machine runs the
> agent. Commands are a fixed whitelist, accounts are provisioned from the panel,
> and every action is written to an audit log.

### 5.1 الأدوار

- **جهاز المعلم**: يشغّل `labhub-server` و`nginx` والمرآة.
- **أجهزة الطلاب**: تشغّل `labhub-agent`، وهو وكيل صغير ينتظر الأوامر.
- **اللوحة**: صفحة ويب عربية على المنفذ 8099.

### 5.2 التجهيز على جهاز المعلم

```sh
sudo systemctl enable --now labhub-server
sudo journalctl -u labhub-server -n 30
```

في السجل أول مرة: كلمة مرور المدير المولّدة، ومفتاح المعمل (`lab key`). المفتاح
هو ما يسمح لجهاز بالانضمام؛ لا تُعطه إلا لأجهزة المعمل.

تغيير كلمة المرور:

```sh
sudo systemctl stop labhub-server
sudo python3 /usr/lib/labhub/labhub_server.py --data /var/lib/labhub --set-password 'كلمة-قوية'
sudo systemctl start labhub-server
```

### 5.3 انضمام جهاز طالب

```sh
sudo labhub-enrol http://10.0.0.5:8099 <مفتاح-المعمل> A
```

الوكيل يسجّل نفسه، يحصل على رمز خاص به (`/var/lib/labhub-agent/token` بصلاحية
600)، ثم يستطلع الخادم كل 15 ثانية. الجهاز يظهر في اللوحة باسمه وذاكرته ومساحته
الحرة والمستخدم المسجّل.

### 5.4 إرسال أمر

من اللوحة: اختر «كل الأجهزة» أو قاعة أو جهازاً واحداً، اختر الأمر، اضغط «تنفيذ».
الأوامر المتاحة: معلومات، قفل الشاشة، تسجيل خروج، إعادة تشغيل، إيقاف، تحديث قوائم
الحزم، تحديث النظام، تجديد المرآة، تنظيف المؤقت.

الأمان في هذه النقطة مقصود ومزدوج:

1. الخادم يرفض أي اسم أمر غير موجود في قائمته (`HTTP 400`).
2. الوكيل يحتفظ بقائمته المحلية الخاصة، ويرفض أي اسم لا يعرفه حتى لو أرسله الخادم،
   وينفّذ `argv` محلياً لا يُرسَل عبر الشبكة. أي أن اختراق الخادم لا يمنح تنفيذ
   أوامر عشوائية على الأجهزة.

الأوامر التي تحتاج جذراً ترفض العمل إن لم يكن الوكيل جذراً، وتقول ذلك في النتيجة.
هذا مُختبر: في الاختبار الشامل رفض الوكيل إنشاء حساب لأنه لم يكن جذراً، وأبلغ
بالرفض بدل أن يتظاهر بالنجاح.

### 5.5 تجهيز حسابات الطلاب

من اللوحة: اسم المستخدم والاسم الكامل، ثم «تجهيز الحساب». يُخزَّن الطلب، ويصل
للأجهزة في الاستطلاع التالي، وينشئ الوكيل الحساب بـ`useradd -m`. إن كان الوكيل
بلا جذر يرفض ويُبلّغ.

### 5.6 سجل التدقيق

كل إجراء يُكتب في `/var/lib/labhub/audit.jsonl`: التسجيل، إرسال الأمر، النتيجة،
تغيير القاعة، إضافة محتوى، تجهيز حساب، تغيير كلمة المرور. السجل نصي بسطر JSON لكل
حدث، ويُقرأ بأي أداة.

### 5.7 المحتوى التعليمي

ضع الملفات في `/srv/labhub/content`، أو سجّلها من اللوحة لتحسب بصمتها. تُقدَّم
للطلاب على `http://<عنوان-الجهاز>/content/`.

### 5.8 ما لا يفعله مدير المعمل

لا بث شاشة، لا سطح مكتب بعيد، لا تصفح ملفات أجهزة الطلاب، لا تنفيذ أمر حر.
هذه ليست نواقص مخفية، بل قرار: أقل صلاحية، أقل مسؤولية.

---

## 6. سير العمل في GitHub Actions وكيف يُقرأ

> English: lint first, then a matrix build. Each matrix leg builds one edition,
> audits the image's filesystem offline, boots it in QEMU, and uploads the ISO
> plus logs.

### 6.1 المهمتان

1. **`lint`** (دقائق قليلة): صياغة Python، صياغة shell لكل السكربتات والخطافات،
   تحليل كل ملفات YAML.
2. **`build`** (مرة لكل نسخة): يبني ثم يقلع ثم يتحقق ثم يرفع.

### 6.2 خطوات مهمة البناء بالترتيب

| الخطوة | ماذا تفعل | لماذا |
| --- | --- | --- |
| `checkout` | تنزيل المستودع | البداية |
| `free disk space` | حذف أدوات غير لازمة من المشغّل | البناء يحتاج مساحة |
| `cache live-build packages` | استرجاع كاش الحزم | يقصّر البناء التالي |
| `install build tools` | تثبيت live-build وqemu وغيرها | البيئة |
| `verify package names` | التحقق من كل اسم حزمة | يفشل قبل البناء لا بعده |
| `build ISO` | `sudo base/tools/build.sh` | البناء |
| `audit the image's own filesystem` | فحص الصورة قبل إقلاعها | بوابة: لا إقلاع إلا على صورة نجحت |
| `boot the ISO and check it` | `acceptance-qemu.sh` بسقف 900 ثانية | الإثبات الحقيقي: الضيف وصل |
| `upload ISO and logs` | رفع artifacts | التسليم |
| `job summary` | كتابة ملخص في صفحة التشغيل | قراءة سريعة |

### 6.3 كيف تقرأ النتيجة

- صفحة التشغيل فيها ثلاثة أشياء تُقرأ: جدول الفحص خارج الإقلاع، ثم JSON الاختبار
  الذاتي، ثم `build-info-<edition>.json` بالحجم والبصمة.
- جدول الفحص يُقرأ أولاً: هو ما تحقّق من ملفات الصورة نفسها. أي سطر فيه `FAIL`
  يوقف المهمة قبل الإقلاع، فإقلاع لم يحدث يعني أن الصورة لم تجتز الفحص.
- `"ok": true` و`"problems": []` تعني أن كل تأكيدات النسخة نجحت داخل الجلسة الحية.
- سطر `LABSHIELD-SELFTEST:` في `boot-<edition>.log` هو دليل القراءة، وغيابه لا يُسقط
  المهمة: البوابة أن الضيف وصل إلى فضاء المستخدم.
- إن ظهرت مشكلة، `problems` تسمّيها بالحرف، و`boot-<edition>.log` فيه خرج الإقلاع
  الكامل، وفيه سطر `LABSHIELD-SELFTEST:` كما طُبع من داخل الصورة.
- الـISO يُنزَّل من قسم Artifacts في صفحة التشغيل، لا من المستودع.

### 6.4 التكلفة

المستودع خاص، فالدقائق تُحسب. لذلك:

- الدفع إلى `main` يبني «معمل» فقط.
- «درع» تُبنى عند اختيارها يدوياً من `Run workflow`.
- الكاش يقلّل زمن البناء، وبالتالي الدقائق.

---

## 7. تغيير هوية النسخة دون كسر البناء

> English: rename in four places, replace two images, and keep the edition marker
> intact. Then re-run verify and lint before building.

### 7.1 الاسم الظاهر

| ما تريد تغييره | الملف |
| --- | --- |
| اسم النسخة في المثبّت | `base/live-build/calamares/branding/<edition>/branding.desc` (مفاتيح `productName` و`versionedName`) |
| اسم مُدخل الإقلاع | نفس الملف، مفتاح `bootloaderEntryName` |
| عنوان القرص | `base/live-build/auto/config` عبر `EDITION_LABEL` في `build.sh` |
| شاشة الترحيب النصية | `config/includes.chroot/etc/issue` |
| اسم ملف الـISO | `build.sh` في متغير `TARGET` |

### 7.2 الصور والألوان

استبدل `logo.png` (256×256) و`welcome.png` (800×400) في
`base/live-build/calamares/branding/<edition>/`، وعدّل `sidebarBackground` في
`branding.desc`. الصور الحالية مولّدة بأشكال هندسية بلا نص، لتجنب مشاكل رسم
العربية داخل الصور.

### 7.3 الحزم

عدّل `editions/<edition>/live-build/config/package-lists/*.list.chroot` ثم:

```sh
make verify
```

لا تُضف حزمة قبل التأكد أنها موجودة في ديبيان 12.

### 7.4 الافتراضيات

| الافتراضي | الملف |
| --- | --- |
| اللغة والمنطقة | `includes.chroot/etc/default/locale` و`calamares/modules/locale.conf` |
| لوحة المفاتيح | `includes.chroot/etc/default/keyboard` و`calamares/modules/keyboard.conf` |
| التشفير افتراضياً | `editions/<edition>/live-build/calamares/modules/partition.conf` |
| مدينة مواقيت الصلاة | `includes.chroot/etc/skel/.config/arabic-tools/config.json` |

### 7.5 ما لا تلمسه

`editions/<edition>/live-build/config/includes.chroot/etc/labshield/edition` يجب أن
يبقى `lab` أو `shield`. الخطافات تقرأه، ولو حُذف فستعمل بعض الخطافات في النسخة
الخطأ.

بعد أي تعديل:

```sh
make lint && make verify
```

---

## 8. الأعطال المعروفة وعلاجها

> English: the failures we already know, with the exact fix. Anything not listed
> here has not been seen yet.

| العرض | السبب المحتمل | العلاج |
| --- | --- | --- |
| `missing build tool: lb` | live-build غير مثبت | `apt-get install live-build debootstrap squashfs-tools xorriso` |
| `this needs root` | نُفِّذ بلا sudo | `sudo base/tools/build.sh ...` |
| `missing package` في التحقق | اسم حزمة غير موجود في ديبيان | صحّح الاسم في القائمة، وأعد `make verify` |
| `no ISO` بعد البناء | فشل `lb build` | آخر 60 سطراً من `dist/build-lab.log` |
| تحذير `Noto Naskh Arabic does not resolve` | حزمة الخطوط ناقصة | أضف `fonts-noto-core` وتأكد من `fc-match` |
| `NOTE: no self-test line` | الصورة أقلعت لكن الاختبار الذاتي لم يطبع سطره | تشخيص لا فشل: راجع `boot-<edition>.log`، وتأكد من `console=ttyS0` في وسائط الإقلاع |
| `offline audit failed: N check(s)` | فحص الصورة نفسه وجد خللاً قبل الإقلاع | اقرأ الجدول في صفحة التشغيل؛ السطر الذي عليه `FAIL` يسمّي الخلل |
| `FAIL: the guest never reached userspace` | الإقلاع بدأ ولم يصل الضيف إلى فضاء المستخدم | آخر 40 سطراً من `boot-<edition>.log`: عادةً وحدة معطّلة أو PID 1 خاطئ |
| `edition reported 'lab'` في نسخة درع | ملف `edition` نُسخ خطأ | تأكد أن الطبقة الصحيحة هي التي نُسخت فوق القاعدة |
| `labhub is 'inactive'` | الوحدة لم تُفعّل أو المنفذ مشغول | `systemctl status labhub-server` و`journalctl -u labhub-server` |
| `mirror check: no mirror at /srv/lab-mirror` | المرآة لم تُبنَ | `sudo lab-mirror-refresh` |
| `Conflicting distribution` من apt | اسم `Suite` في `Release` لا يطابق المصدر | أعد بناء المرآة بالنسخة الحالية من `mirror-build.py` |
| `WARNING: dconf update failed` أثناء البناء | dconf يعمل داخل chroot بلا قاعدة | غير ضار، والملف يُقرأ عند أول دخول |
| `WARNING: nginx config test failed` | حزمة nginx لم تُثبَّت بعد ترتيب الخطاف | راجع ترتيب الخطافات ووجود `nginx-light` |
| قواعد auditd لا تُطبَّق فوراً | `-e 2` يجعل القواعد غير قابلة للتغيير حتى إعادة التشغيل | أعد التشغيل، أو استخدم `auditctl -R` قبل `-e 2` للتجربة |
| لوحة درع تطلب كلمة مرور غير معروفة | كلمة المرور تُطبع مرة واحدة عند أول تشغيل | `journalctl -u shield-admin -n 30` أو `--set-password` |
| الوكيل يعيد `refused: creating accounts needs root` | الوكيل يعمل بمستخدم عادي | شغّل `labhub-agent` بجذر، أو أنشئ الحسابات يدوياً |

---

## 9. ما يفعله «درع» وما تبقّى على المنشأة

> English: device controls versus legal duties. The machine does not make an
> organisation compliant with Egypt's PDPL 151/2020; it supports the organisation's
> own work. Reference: the regulator's FAQ at https://pdpc.gov.eg/faq.
> What was actually tested, and on what, is in `docs/VERIFICATION.md`; that file is
> the record, not this appendix.

القانون 151 لسنة 2020 ولائحته التنفيذية 816 لسنة 2025 يفرضان التزامات على
«مستخدم البيانات» (المنشأة)، لا على الجهاز. الجدول التالي يفصل بين ما يقدّمه
الجهاز فعلاً وما يجب على المنشأة عمله بنفسها.

### 9.1 الضوابط التي يوفّرها الجهاز

| الضابط | التفصيل | كيف يُتحقق منه |
| --- | --- | --- |
| تشفير القرص الكامل | LUKS2 افتراضياً في المثبّت، والتبديل مشفّر | `shield-checks` يفحص جهاز الجذر و`/etc/crypttab` و`/proc/swaps` |
| سجلات تدقيق على مستوى النظام | auditd بقواعد مسمّاة: الهوية، تنفيذ الأوامر، التعديل على `/etc`، تغيير الوقت، تحميل الوحدات | `shield-checks` يعدّ القواعد ويتأكد من التفعيل |
| احتفاظ محدد بالسجلات | 8 ملفات × 16 ميجابايت مع تدوير | فحص `auditd.conf` |
| تصدير قابل للتحقق | حزمة ZIP فيها السجلات الخام وJSON وبصمات SHA-256 | `shield-verify <الحزمة>` |
| إزالة القياس عن بعد | لا popularity-contest ولا snapd ولا avahi ولا geoclue | فحص الحزم المثبتة |
| حسابات محلية فقط | لا sssd ولا ldap ولا winbind | فحص `nsswitch.conf` والحزم |
| تحديثات أمنية تلقائية | من أصول ديبيان، بلا إعادة تشغيل تلقائية | فحص الإعداد والوحدات |
| جدار ناري | nftables يرفض الوارد افتراضياً | فحص تحميل القواعد |
| تقليل سطح الهجوم | sysctl، AppArmor، لا خادم SSH، umask 027 | فحوص متعددة |
| سياسة كلمات مرور | 14 حرفاً على الأقل و3 أصناف | فحص `pwquality.conf` |
| قفل الشاشة | سياسة dconf إجبارية بعد 5 دقائق | فحص قاعدة dconf |
| مزامنة الوقت | chrony، لأن سجل تدقيق بوقت خاطئ بلا قيمة | فحص الوحدة |

### 9.2 الالتزامات التي تبقى على المنشأة

هذه ليست قائمة كاملة، وهي مبنية على ما ينشره الجهاز القومي لحماية البيانات
الشخصية في أسئلته الشائعة (https://pdpc.gov.eg/faq). المرجع الملزم هو القانون
واللائحة، ويُستحسن رأي مستشار قانوني.

| الالتزام | ما يعنيه عملياً |
| --- | --- |
| الترخيص أو التصريف من الجهاز القومي | المنشأة التي تعالج بيانات شخصية تحتاج ترخيصاً أو تصريحاً (مدة الترخيص ثلاث سنوات، والتصريح سنة، قابلة للتجديد)، والأنواع تشمل المتحكم/المعالج، والتسويق الإلكتروني، ونقل البيانات خارج مصر، واستخدام أدوات المراقبة البصرية |
| تعيين مسؤول حماية بيانات وتسجيله | شخص طبيعي يعيّنه الممثل القانوني، ويُسجَّل في سجل مسؤولي حماية البيانات لدى الجهاز القومي، ويتولى السياسات وتقييم الأثر وسجل أنشطة المعالجة والتدريب والتواصل مع الجهاز |
| الإشعار بالتسريب | إبلاغ الجهاز القومي خلال 72 ساعة من العلم بالتسريب، وإبلاغ أصحاب البيانات خلال 3 أيام من الإبلاغ |
| حقوق أصحاب البيانات | الإعلام، والوصول، والتصحيح، والمحو، والتقييد، والاعتراض، والنقل، وسحب الموافقة، والرد على الطلب خلال 6 أيام عمل |
| أساس قانوني للمعالجة والموافقة | موافقة صريحة أو أساس آخر يقرره القانون، وإشعار خصوصية قبل الجمع |
| البيانات الحساسة | الصحة (النفسية والجسدية والوراثية)، والبيومترية، والمالية، والمعتقدات الدينية، والآراء السياسية، والسجل الجنائي، وبيانات الأطفال: معالجة أشد ضبطاً وموافقة أخص |
| نقل البيانات خارج مصر | تصريح أو ترخيص نقل عبر الحدود، مع استيفاء شروط القانون أو استثناءاته |
| سجل أنشطة المعالجة وتقييم الأثر | توثيق المعالجة، وتقييم أثر حماية البيانات للعمليات عالية المخاطر |
| العقود مع المعالجين | التزامات تعاقدية مع من يعالج البيانات نيابة عن المنشأة |
| التدريب والتوعية | برامج تدريب للموظفين، وهي من مهام مسؤول حماية البيانات |

### 9.3 الصياغة الصحيحة في البيع والتسويق

الجهاز «يدعم ضوابط حماية البيانات» أو «جهاز عمل جاهز لمتطلبات حماية البيانات»،
ولا يُقال عنه «جهاز ممتثل» ولا «معتمد» ولا «مُشهَّد». وجود التشفير والسجلات لا
يُغني عن الترخيص ولا عن مسؤول حماية البيانات ولا عن الرد على أصحاب البيانات.

---

## 10. قاموس سريع

| المصطلح | معناه هنا |
| --- | --- |
| live-build | أداة ديبيان لبناء صور لينكس حيّة (تعمل من القرص بلا تثبيت) |
| squashfs | نظام ملفات مضغوط للقراءة فقط، وهو قلب الصورة الحية |
| Calamares | المثبّت الرسومي المستقل الذي تستخدمه ديبيان |
| LUKS2 | معيار تشفير أقراص في لينكس |
| auditd | خدمة تسجيل أحداث النظام الأمنية |
| nftables | جدار ناري في نواة لينكس |
| systemd unit | ملف يعرّف خدمة أو مؤقتاً للنظام |
| hook | سكربت يعمل في لحظة محددة أثناء البناء أو الإقلاع |
| overlay (طبقة) | مجلد يُنسخ فوق آخر، فيحل ملفه محل مثيله |
| artifact | ملف ناتج يرفعه GitHub Actions ليُنزَّل |
| مرآة (mirror) | نسخة محلية كاملة من مستودع حزم |
| وكيل (agent) | برنامج صغير على جهاز الطالب ينفّذ أوامر المعلم |

