import json
from datetime import datetime, timezone
from db import get_connection

SKILLS = [
    {"id": "analogy",  "name": "التناظر اللفظي",   "section": "لفظي", "unit_title": "إتقان التناظر اللفظي"},
    {"id": "complete",  "name": "إكمال الجمل",      "section": "لفظي", "unit_title": "استراتيجيات إكمال الجمل"},
    {"id": "reading",  "name": "استيعاب المقروء",   "section": "لفظي", "unit_title": "تحليل نصوص استيعاب المقروء"},
    {"id": "arith",     "name": "الحساب",           "section": "كمي",  "unit_title": "أساسيات الحساب السريع"},
    {"id": "algebra",  "name": "الجبر",             "section": "كمي",  "unit_title": "حل المعادلات الجبرية"},
    {"id": "data",      "name": "تحليل البيانات",    "section": "كمي",  "unit_title": "قراءة الجداول والرسوم البيانية"},
]

QUESTIONS = [
    {"id": "q1", "skill": "analogy", "difficulty": 350, "text": "أكمل التناظر:\n(كتاب : قراءة) :: (قلم : ...)",
     "options": ["حبر", "كتابة", "ورقة", "مكتب"], "correct": 1},
    {"id": "q2", "skill": "analogy", "difficulty": 550, "text": "أكمل التناظر:\n(طبيب : مستشفى) :: (معلّم : ...)",
     "options": ["كتاب", "مدرسة", "سبورة", "طالب"], "correct": 1},
    {"id": "q3", "skill": "analogy", "difficulty": 720, "text": "أكمل التناظر:\n(بخيل : تقتير) :: (شجاع : ...)",
     "options": ["جبن", "إقدام", "تردد", "خوف"], "correct": 1},
    {"id": "q4", "skill": "complete", "difficulty": 380, "text": "أكمل الجملة:\nحرص الطالب على المذاكرة يوميًا حتى ... النجاح.",
     "options": ["فقد", "حقق", "خسر", "أجّل"], "correct": 1},
    {"id": "q5", "skill": "complete", "difficulty": 580, "text": "أكمل الجملة:\nرغم ... الطقس، أصرّ الفريق على إكمال الرحلة.",
     "options": ["اعتدال", "سوء", "صفاء", "دفء"], "correct": 1},
    {"id": "q6", "skill": "complete", "difficulty": 730, "text": "أكمل الجملة:\nظلّ العالِم ... بأبحاثه سنوات طويلة قبل أن يُعلن اكتشافه.",
     "options": ["منشغلًا", "معرضًا", "غافلًا", "متجاهلًا"], "correct": 0},
    {"id": "q7", "skill": "reading", "difficulty": 450,
     "text": "النص: «تعتمد النباتات الصحراوية على جذور عميقة للوصول إلى الماء الجوفي، مما يمكّنها من البقاء رغم قلة الأمطار.»\nسبب بقاء النباتات الصحراوية حسب النص هو:",
     "options": ["قلة حاجتها للماء", "جذورها العميقة", "تحمّلها الحرارة", "أوراقها الصغيرة"], "correct": 1},
    {"id": "q8", "skill": "reading", "difficulty": 680,
     "text": "النص: «لم يكن اختراع الطباعة مجرد تطور تقني، بل شكّل نقطة تحوّل أتاحت نشر المعرفة على نطاق واسع لم يسبق له مثيل.»\nالفكرة الرئيسية للنص هي:",
     "options": ["الطباعة اختراع تقني بسيط", "الطباعة غيّرت طريقة انتشار المعرفة", "المعرفة كانت منتشرة قبل الطباعة", "الطباعة لم تكن مهمة تاريخيًا"], "correct": 1},
    {"id": "q9", "skill": "arith", "difficulty": 350, "text": "ما ناتج: 3/4 من العدد 60؟",
     "options": ["40", "45", "48", "50"], "correct": 1},
    {"id": "q10", "skill": "arith", "difficulty": 580, "text": "سلعة سعرها 200 ريال، خُفّض سعرها 15%. ما السعر الجديد؟",
     "options": ["170", "175", "180", "185"], "correct": 1},
    {"id": "q11", "skill": "arith", "difficulty": 720, "text": "إذا كانت نسبة أ إلى ب هي 3:5، ومجموعهما 96، فما قيمة ب؟",
     "options": ["36", "48", "60", "72"], "correct": 2},
    {"id": "q12", "skill": "algebra", "difficulty": 400, "text": "حل المعادلة: 2س + 6 = 20",
     "options": ["5", "6", "7", "8"], "correct": 2},
    {"id": "q13", "skill": "algebra", "difficulty": 620, "text": "إذا كان س² = 49، فما القيم الممكنة لـ س؟",
     "options": ["7 فقط", "-7 فقط", "7 أو -7", "لا يوجد حل"], "correct": 2},
    {"id": "q14", "skill": "data", "difficulty": 430, "text": "جدول مبيعات: يناير 40، فبراير 55، مارس 45. ما متوسط المبيعات للأشهر الثلاثة؟",
     "options": ["45", "46.6", "48", "50"], "correct": 1},
    {"id": "q15", "skill": "data", "difficulty": 660, "text": "في رسم بياني دائري، قطاع يمثل 25% من الإجمالي البالغ 800. ما قيمة هذا القطاع؟",
     "options": ["150", "175", "200", "225"], "correct": 2},
]


def seed():
    conn = get_connection()
    cur = conn.cursor()

    for s in SKILLS:
        cur.execute(
            """INSERT OR IGNORE INTO skills (id, name, section, unit_title, prerequisite_skill_ids)
               VALUES (?, ?, ?, ?, ?)""",
            (s["id"], s["name"], s["section"], s["unit_title"], "[]"),
        )

    for q in QUESTIONS:
        cur.execute(
            """INSERT OR IGNORE INTO questions (id, skill_id, difficulty_rating, text, options, correct_index, type)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (q["id"], q["skill"], q["difficulty"], q["text"], json.dumps(q["options"], ensure_ascii=False), q["correct"], "mcq"),
        )

    conn.commit()
    conn.close()
    print(f"تم تحميل {len(SKILLS)} مهارات و {len(QUESTIONS)} أسئلة.")


if __name__ == "__main__":
    seed()
