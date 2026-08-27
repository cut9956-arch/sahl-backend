# عقل منصة سهل — Backend (تحضير اختبار القدرات العامة)

Backend فعلي وقابل للتشغيل فورًا، مبني بمكتبات Python الأساسية فقط
(بدون أي تبعيات خارجية) — لا يحتاج `pip install` لأي شيء.

تم اختباره فعليًا بدورة كاملة: تسجيل → تقييم تكيّفي بخوارزمية Elo →
بناء مسار → تحديث فوري عند إكمال درس، وكلها تعمل بشكل صحيح.

---

## التشغيل

```bash
# 1) تهيئة قاعدة البيانات وتحميل المهارات والأسئلة (مرة واحدة)
python3 init_db.py

# 2) تشغيل الخادم
python3 server.py
```

الخادم يعمل على: `http://localhost:8000`

---

## هيكل الملفات

| الملف | الوظيفة |
|---|---|
| `schema.sql` | تعريف الجداول (مطابق لنموذج البيانات في وثيقة التصميم) |
| `elo.py` | خوارزمية Elo: تحديث القدرة، تحويلها لمستوى، إعادة معايرة صعوبة الأسئلة |
| `db.py` | الاتصال بقاعدة بيانات SQLite |
| `seed_data.py` | المهارات الست (لفظي/كمي) و15 سؤال تشخيصي |
| `init_db.py` | ينشئ قاعدة البيانات ويحمّل البيانات الأولية |
| `server.py` | الخادم + كل الـ API endpoints |

---

## الـ Endpoints

### نظام الهوية (جديد)

**تسجيل طالب جديد:**
```bash
curl -X POST localhost:8000/api/auth/register \
  -d '{"username":"sara_q","password":"secret123","goal":"admission","weekly_time_available":90}'
```
يرجع `token` استخدمه في كل الطلبات اللاحقة كترويسة: `Authorization: Bearer <token>`

**تسجيل دخول:**
```bash
curl -X POST localhost:8000/api/auth/login \
  -d '{"username":"sara_q","password":"secret123"}'
```

**تسجيل خروج:**
```bash
curl -X POST localhost:8000/api/auth/logout \
  -H "Authorization: Bearer <token>"
```

### تأسيس حساب المشرف (مرة واحدة فقط)

أولاً، اضبط متغير بيئة `ADMIN_BOOTSTRAP_SECRET` بقيمة سرية من عندك (في إعدادات الاستضافة).
بعدها نادِ هذا المسار مرة واحدة فقط:
```bash
curl -X POST localhost:8000/api/admin/bootstrap \
  -H "X-Bootstrap-Secret: <نفس القيمة السرية>" \
  -d '{"username":"admin1","password":"كلمة مرور قوية 8 أحرف+"}'
```
بعدها سجّل دخول عادي بـ `/api/auth/login` واستخدم `token` مع كل مسارات `/api/admin/*`.

### إدارة المحتوى (مشرف فقط، تحتاج `Authorization: Bearer <admin_token>`)

```bash
# رفع فيديو
curl -X POST localhost:8000/api/admin/videos -H "Authorization: Bearer <token>" \
  -d '{"skill_id":"algebra","title":"شرح الجبر","video_url":"https://...","description":"..."}'

# عرض كل الفيديوهات
curl localhost:8000/api/admin/videos -H "Authorization: Bearer <token>"

# حذف فيديو
curl -X DELETE localhost:8000/api/admin/videos/<video_id> -H "Authorization: Bearer <token>"

# إضافة سؤال اختبار مستوى
curl -X POST localhost:8000/api/admin/questions -H "Authorization: Bearer <token>" \
  -d '{"skill_id":"algebra","difficulty":500,"text":"...","options":["أ","ب","ج","د"],"correct_index":1}'

# حذف سؤال
curl -X DELETE localhost:8000/api/admin/questions/<question_id> -H "Authorization: Bearer <token>"
```

**مسار عام (بدون صلاحية) لعرض فيديوهات مهارة معينة للطالب:**
```bash
curl localhost:8000/api/skills/algebra/videos
```

### 1. تسجيل طالب جديد (الطريقة القديمة، بدون حساب دائم)
```bash
curl -X POST localhost:8000/api/students/onboarding \
  -d '{"goal":"admission","weekly_time_available":90}'
```

### 2. بدء التقييم التشخيصي
```bash
curl -X POST localhost:8000/api/assessment/start \
  -d '{"student_id":"<STUDENT_ID>"}'
```

### 3. الإجابة على سؤال
```bash
curl -X POST localhost:8000/api/assessment/<ASSESSMENT_ID>/answer \
  -d '{"question_id":"q12","answer":2,"response_time_ms":4200}'
```
يتكرر 8 مرات (`MAX_Q` قابل للتعديل في `server.py`)، ثم يعود `status: completed`.

### 4. عرض المسار
```bash
curl localhost:8000/api/students/<STUDENT_ID>/path
```

### 5. عرض القدرات الحالية (للتصحيح فقط)
```bash
curl localhost:8000/api/students/<STUDENT_ID>/abilities
```

### 6. إكمال درس (تكيّف فوري)
```bash
curl -X POST localhost:8000/api/lessons/complete \
  -d '{"student_id":"<STUDENT_ID>","skill_id":"algebra","performance":"strong"}'
```
`performance` تكون `"strong"` أو `"shaky"`.

### 7. إعادة معايرة صعوبة الأسئلة (Batch Job)
```bash
curl -X POST localhost:8000/api/admin/recalibrate
```
في الإنتاج هذا يعمل عبر مجدول دوري (cron/scheduler) كل 24 ساعة، لا عند كل طلب.

---

## ملاحظة تقنية مهمة من الاختبار الفعلي

عتبة إعادة الترتيب (`REORDER_THRESHOLD = 35`) **مصممة بقصد لتكون محافظة**:
درس واحد بأداء "قوي" أو "متعثر" عاديّ ينتج تغييرًا بحدود 15-25 نقطة فقط،
وهذا **لا** يكفي لتفعيل إعادة الترتيب — وهذا صحيح ومطلوب، لأنه يمنع
اهتزاز المسار (Path Thrashing) الذي حذّرنا منه في وثيقة التصميم.

مهم: **مسار الطالب دائمًا محدّث فعليًا** — نداء `GET /path` يعيد ترتيب
المهارات دائمًا حسب القدرة الحالية الفعلية بغض النظر عن قيمة `path_updated`.
حقل `path_updated` هو فقط إشارة واجهة ("هل نُعلم الطالب بتغيير ملحوظ؟")،
وليس بوابة تحكم في صحة الترتيب نفسه.

لرؤية `path_updated: true` فعليًا، يحتاج الطالب نتيجة **مفاجئة بشكل كبير**
(مثلًا إجابة صحيحة على سؤال أصعب بكثير من مستواه الحالي بشكل متكرر) —
جرّب ضبط `REORDER_THRESHOLD` لقيمة أقل (مثل 15) في بيئة الاختبار لرؤية
السلوك بسهولة أكبر.

---

## النشر على استضافة حقيقية (Railway)

الكود جاهز للنشر مباشرة — يقرأ منفذ الاتصال من متغير البيئة `PORT`
تلقائيًا (تحقنه منصات الاستضافة بنفسها)، ويحتوي على `Procfile`.

### الخطوات

1. **ارفع المشروع إلى GitHub**
   ```bash
   cd sahl-backend
   git init
   git add .
   git commit -m "عقل منصة سهل - نسخة أولى"
   # أنشئ مستودعًا فارغًا على GitHub ثم:
   git remote add origin <رابط_مستودعك>
   git push -u origin main
   ```

2. **أنشئ مشروعًا في Railway**
   - سجّل دخول في [railway.app](https://railway.app) بحساب GitHub
   - New Project → **Deploy from GitHub repo** → اختر مستودعك
   - Railway يتعرف على المشروع كـ Python تلقائيًا ويستخدم `Procfile` لتشغيله

3. **فعّل تخزينًا دائمًا لقاعدة البيانات (مهم جدًا)**
   بدون هذه الخطوة، أي إعادة نشر (redeploy) تمسح بيانات الطلاب لأن
   حاويات Railway الافتراضية بلا تخزين دائم.
   - من إعدادات الخدمة (Settings) → **Volumes** → أنشئ Volume واربطه بمسار مثل `/data`
   - أضف متغير بيئة: `DB_PATH=/data/sahl.db`

4. **ولّد رابطًا عامًا**
   - Settings → **Networking** → **Generate Domain**
   - ستحصل على رابط مثل: `https://sahl-backend-production.up.railway.app`

5. **حدّث الواجهة الأمامية**
   في ملف `sahl-qudurat-live.jsx`، غيّر:
   ```js
   const BASE_URL = "https://sahl-backend-production.up.railway.app";
   ```

### بديل: Render
نفس الفكرة تقريبًا (Deploy from GitHub → Procfile يُكتشف تلقائيًا)، لكن
تخزين القرص الدائم يُسمى هناك **Persistent Disk** بدل Volume، ويُضاف من
تبويب **Disks** في إعدادات الخدمة.

---

## للانتقال إلى إنتاج أكبر حجمًا

هذا الإصدار يستخدم SQLite وخادم HTTP بسيط لسهولة التشغيل الفوري بدون تبعيات،
وهو مناسب تمامًا للنماذج الأولية وعدد محدود من المستخدمين المتزامنين.
عند نمو المنصة فعليًا، يُنصح بـ:
- استبدال SQLite بـ PostgreSQL المُدار (كلا المنصتين تقدمانه بضغطة زر، ويتطلب تعديل `db.py` فقط)
- استخدام إطار عمل مثل FastAPI بدل `http.server` (تعامل أفضل مع الحمل العالي والتحقق التلقائي من المدخلات)
- تنفيذ إعادة بناء المسار بشكل غير متزامن (queue/background job) كما هو موضح في وثيقة التصميم
- إضافة مصادقة (authentication) على كل الـ endpoints بدل الاعتماد على `student_id` فقط
