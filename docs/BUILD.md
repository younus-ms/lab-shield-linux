# البناء / Building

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
| `lab-shield-lab-0.1.0-<تاريخ>-amd64.iso` | الصورة |
| `....iso.sha256` | البصمة |
| `build-lab.log` | سجل البناء الكامل |
| `structure-lab.txt` | فحص سجل الإقلاع وsquashfs |
| `boot-lab.log` | خرج الإقلاع التسلسلي |
| `acceptance-lab.json` | نتيجة اختبار القبول |
| `build-info-lab.json` | الحجم والبصمة والإصدار |

## البناء في GitHub Actions

الملف `.github/workflows/build.yml` يبني على مشغّل فيه جذر، ثم يقلع الصورة في QEMU
ويشغّل نفس اختبار القبول، ويرفع الـISO والسجلات كـartifacts. لا يوضع أي ملف ثنائي
في المستودع.

- التشغيل اليدوي: Actions ثم `build-iso` ثم `Run workflow`، واختر `lab` أو `shield`
  أو `both`.
- الدفع إلى `main` يبني «معمل» فقط، لأن الدقائق في المستودعات الخاصة تُحسب.
- الكاش يحفظ حزم `live-build` بين التشغيلات، فيصبح البناء التالي أسرع.

## أخطاء شائعة وحلولها

| الرسالة | المعنى | الحل |
| --- | --- | --- |
| `missing build tool: lb` | live-build غير مثبت | `apt-get install live-build` |
| `this needs root` | شُغّل بدون sudo | `sudo base/tools/build.sh ...` |
| `missing package` من سكربت التحقق | اسم حزمة غير موجود في ديبيان | صحّح الاسم في `package-lists` |
| `no ISO` | فشل lb build | انظر آخر 60 سطراً من `dist/build-lab.log` |
| `FAIL: no self-test line` | الصورة أقلعت لكن الاختبار لم يصل | زد `--timeout`، وتأكد أن `console=ttyS0` يعمل |
| `WARNING: Noto Naskh Arabic does not resolve` | خط عربي ناقص | راجع `arabic.list.chroot` |

## إعادة البناء النظيف

```sh
make clean
```

يحذف `build/` و`dist/`. الكاش يُحفظ داخل `build/` لذا يُحذف أيضاً.
