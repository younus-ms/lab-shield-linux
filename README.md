# lab-shield-linux — «معمل» و«درع»

نسختان لينكس من قاعدة واحدة: **«معمل»** لمعامل المدارس والمعاهد، و**«درع»** لأجهزة
المنشآت التي تعمل على حماية البيانات. القاعدة ديبيان 12 (bookworm) لأن سياسة
كانونيكال تمنع إعادة توزيع بناء معدّل تحت علامة أوبنتو، والديبيان قاعدة حرّة
قابلة لإعادة التوزيع. لا يوجد اسم أوبنتو ولا شعارها في أي ملف هنا.

Two Linux editions from one base: **«معمل» (Lab)** for school and training labs,
and **«درع» (Shield)** for organisations working on data protection. The base is
Debian 12, because Canonical's policy forbids redistributing a modified build
under Ubuntu's marks. No Ubuntu name or logo appears anywhere in this tree.

## لقطتان من البرنامجين وهما يعملان / Two real screenshots

| لوحة «معمل» | لوحة «درع» |
| --- | --- |
| ![لوحة معمل](docs/images/labhub-ui.png) | ![لوحة درع](docs/images/shield-admin-ui.png) |

لقطتان من التطبيقين أثناء تشغيلهما فعلاً، لا من رسم تصميمي. لقطة «معمل» بعد
اختبار شامل حقيقي (`tests/labhub_e2e.py`): أربعة أجهزة مسجّلة وأمر نُفِّذ ونتيجته
رجعت. لقطة «درع» على شجرة جذر اختبارية (`tests/shield_fixture.py`)، لأن فحوص
الضوابط تقرأ نظام ملفات حقيقياً.

Both screenshots are of the running applications, not mockups. The Lab shot follows
the real end-to-end test (`tests/labhub_e2e.py`): four registered machines, one
command executed and its result returned. The Shield shot runs its checks against
the synthetic root that `tests/shield_fixture.py` builds.

## ما في كل نسخة / What each edition contains

**«معمل» (Lab)** لمعمل تعليمي على ذاكرة 2 جيجابايت:

- ديبيان 12 بسطح XFCE، والعربية هي لغة النظام والخطوط والتقويم الافتراضية.
- `apps/labhub/`: إدارة المعمل من جهاز واحد. خادم ووكيل وواجهة عربية: تسجيل
  الأجهزة، جرد كل جهاز (نظام، ذاكرة، مساحة، المستخدم)، أوامر من قائمة بيضاء ثابتة
  تُنفَّذ بلا shell، وسجل تدقيق لكل إجراء.
- `apps/arabic_tools/`: مواقيت الصلاة والتقويم الهجري، بلا إنترنت.
- مرآة حزم محلية (`base/tools/mirror-build.py`) لمعمل بلا إنترنت.
- مثبّت Calamares رسومي، وسطح مكتب فيه اختصارات المعمل.

**«درع» (Shield)** لجهاز يعمل تحت ضوابط حماية البيانات:

- تشفير القرص افتراضياً في المثبّت، و`auditd` و`nftables` ومزامنة وقت.
- `apps/shield_admin/`: لوحة عربية تعرض حالة اثني عشر ضابطاً على الجهاز نفسه،
  وتقول ما وجده كل فحص، وتُظهر بوضوح ما لم يُطبَّق.
- `apps/audit_export/`: تصدير سجلات التدقيق كحزمة يمكن التحقق منها وكشف تعديلها.
- لا قياس عن بُعد ولا حسابات سحابية.

اللوحتان مزدوجتا اللغة (عربي/إنجليزي)، ولكل منهما مفتاح تبديل داخل الصفحة،
والافتراضي في الصورة عربي.

Both panels are bilingual with a switch inside the page; Arabic is the default in
the image.

## التشغيل على لينكس بلا صلاحية جذر / Run it on Linux, no root

يحتاج بايثون 3 فقط. لا حزم إضافية ولا إنترنت:

```sh
git clone https://github.com/younus-ms/lab-shield-linux.git
cd lab-shield-linux

bash run.sh demo   # لوحتا «معمل» و«درع» محلياً / both panels, local
bash run.sh test   # كل الاختبارات المحلية / the whole local test suite
```

(`run.sh` يعمل بـ`bash run.sh`، أو بـ`./run.sh` بعد `chmod +x run.sh` مرة واحدة.)

`run.sh demo` يفتح «معمل» على <http://127.0.0.1:8099> و«درع» على
<http://127.0.0.1:8100>، والمستخدم `admin`، وكلمة السر تُطبع في الطرفية عند
التشغيل. البيانات في `/tmp/labshield-demo`؛ احذف المجلد لبداية نظيفة. لا شيء
يستمع خارج `127.0.0.1`.

`run.sh` opens the Lab panel on port 8099 and the Shield panel on port 8100, user
`admin`, with the password printed in the terminal. Data lives in
`/tmp/labshield-demo`. Nothing listens outside `127.0.0.1`.

`bash run.sh test` runs what the CI runs before a build: `make lint`, the 37 unit
tests, the YAML check and the real end-to-end lab test.

## بناء الصورة / Build the ISO

على ديبيان 12 أو أوبنتو 24.04 بصلاحية جذر، و12 جيجابايت مساحة حرة:

```sh
sudo apt-get install -y --no-install-recommends \
  live-build debootstrap squashfs-tools xorriso isolinux syslinux-common \
  syslinux-utils grub-efi-amd64-bin grub-pc-bin mtools dosfstools \
  qemu-system-x86 ovmf python3-yaml debian-archive-keyring

sudo base/tools/build.sh --edition lab    --out dist --acceptance
sudo base/tools/build.sh --edition shield --out dist --acceptance
```

`--acceptance` يقلع الصورة في QEMU بعد البناء ويطبع تقريراً. البناء البارد يستغرق
25 إلى 40 دقيقة، والدافئ 10 إلى 20. مخرجات `dist/`: ملف ISO، وبصمة sha256، وسجل
الإقلاع، وتقرير القبول.

The same build runs in GitHub Actions: `.github/workflows/build.yml`
(`workflow_dispatch`, input `edition: lab | shield | both`) builds, audits the
image's own filesystem, boots it in QEMU and attaches the ISO to a release.
`docs/BUILD.en.md` and `docs/BUILD.ar.md` have every command and every path.

## ما تم التحقق منه / What is verified

| ما تم التحقق منه / verified | كيف / how |
| --- | --- |
| الصورة تُبنى، والنسختان معاً | GitHub Actions، تشغيل `51634073157`: بناء وفحص ملفات الصورة وإقلاع للنسختين |
| الصورة تقلع في جهاز افتراضي | إقلاعان حقيقيان في QEMU بذاكرة 2048 ميجابايت، بلا تسريع عتاد: وصلت النسختان إلى جلسة حية وطبعت سطر اختبار ذاتي |
| الضيف يعمل بـsystemd وخدماته تعمل | `init: systemd`، و`labhub_unit: active`، والذاكرة المرئية 1966 ميجابايت |
| أسماء الحزم كلها في أرشيف ديبيان 12 | `make verify`: 78 اسماً، صفر مفقود |
| مواقيت الصلاة | 11 اختباراً، مطابقة لواجهة Aladhan بفارق دقيقتين كحد أقصى في ثلاثة تواريخ |
| التقويم الهجري | جدول شهور 1446–1452 من تقويم Aladhan، مع بديل حسابي خارج المدى |
| مدير المعمل (خادم + وكيل) | اختبار شامل حقيقي: تسجيل، أمر، تنفيذ، نتيجة، سجل تدقيق |
| فحوص «درع» الاثنا عشر | 8 اختبارات على شجرة جذر اصطناعية، وتشغيل على نظام حقيقي |
| تصدير سجلات التدقيق | تصدير، تحقق، وكشف تعديل بعد التصدير |
| بناء مرآة حزم دون إنترنت | مرآة حقيقية من ديبيان 12، ثم `apt-get update` و`apt-get download` منها |
| ملفات المثبّت Calamares | تحقق YAML لكل ملف، وصور العلامة مولّدة |

**الصورة بُنيت وأقلعت مرتين في جهاز افتراضي (QEMU، ذاكرة 2048 ميجابايت، رسم
مُحاكى). لم تُشغَّل على أي عتاد حقيقي.**

**The ISO has been built and booted twice in a guest VM (QEMU, 2048 MB of RAM,
emulated graphics). It has never run on real hardware.**

| ما لم يُتحقق منه بعد / not verified yet | لماذا / why |
| --- | --- |
| عتاد حقيقي | لم تُلمس أي آلة؛ كل اختبار على جهاز افتراضي |
| تثبيت كامل على قرص | Calamares لم يُكمل تثبيتاً واحداً؛ الجلسة الحية هي المُختبَرة |
| الإقلاع عبر UEFI | الصورة BIOS/isolinux فقط؛ `grub-efi` في القائمة ولم يُختبر إقلاعه |
| المرآة كأثر مستقل | تُبنى محلياً وتُختبر، ولم تُرفع كأثر بناء |
| امتثال قانوني | لا ادعاء امتثال ولا شهادة؛ الضوابط أدوات على الجهاز والالتزامات على المنشأة |

التفصيل الكامل في [docs/VERIFICATION.md](docs/VERIFICATION.md). لا يُدَّعى في هذا
المستودع شيء عن أجهزة لم تُختبر، ولا عن امتثال قانوني.

## البنية / Layout

| المسار | ما فيه |
| --- | --- |
| `base/live-build/` | القاعدة المشتركة: `auto/config`، قوائم الحزم، الخطافات، ملفات توضع في الصورة |
| `base/live-build/calamares/` | المثبّت الرسومي: الإعدادات، العلامة، صور النسختين |
| `editions/lab/` | طبقة «معمل» فقط: حزم المعمل، إعدادات التقسيم، علامة «معمل» |
| `editions/shield/` | طبقة «درع» فقط: التصلّب، التشفير افتراضياً، علامة «درع» |
| `apps/arabic_tools/` | مواقيت الصلاة والتقويم الهجري، بلا إنترنت |
| `apps/labhub/` | إدارة المعمل من جهاز واحد: خادم + وكيل + واجهة عربية |
| `apps/shield_admin/` | لوحة «درع» العربية وفحوص الضوابط |
| `apps/audit_export/` | تصدير سجلات التدقيق كحزمة يمكن التحقق منها |
| `base/tools/` | سكربتات البناء والتحقق والمرآة وقبول الصورة |
| `docs/` | الشرح، ومنها الملحق العربي الكامل `APPENDIX-AR.md` |

## قواعد مثبتة في الشجرة / Rules baked into the tree

1. لا اسم أوبنتو ولا شعارها. القاعدة ديبيان.
2. العربية أولاً: لغة النظام، لوحة المفاتيح، الخطوط، التقويم الهجري، مواقيت الصلاة.
   والإنجليزية متاحة دائماً.
3. لا ادعاء امتثال. ضوابط «درع» أدوات على الجهاز، والالتزامات القانونية للمنشأة
   مذكورة في الملحق العربي مع مرجع الجهاز القومي.
4. لا ادعاء عن عتاد لم يُختبر. هدف 2 جيجابايت ذاكرة مذكور كهدف تصميمي، والقياس
   يأتي من اختبار الإقلاع.
5. كل خدمة تُسجَّل: مدير المعمل ولوحة «درع» يكتبان سجل تدقيق لكل إجراء.
6. المصدر والسكربتات في الشجرة دائماً، والـISO أثر بناء فقط ولا يُرفع مع الكود.

## الترخيص / Licence

كود هذا المستودع MIT (انظر `LICENSE`). الصورة المبنية تحتوي حزم ديبيان وCalamares
وغيرها، ولكل منها ترخيصه.
