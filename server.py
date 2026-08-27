"""
عقل منصة سهل — خادم API
مطابق لتصميم الـ endpoints في وثيقة التصميم، مبني بمكتبات Python
الأساسية فقط (بدون تبعيات خارجية) ليعمل فورًا في أي بيئة.

تشغيل:
    python3 init_db.py     # مرة واحدة لإنشاء وتعبئة قاعدة البيانات
    python3 server.py      # تشغيل الخادم على المنفذ 8000
"""

import json
import os
import re
import uuid
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from db import get_connection
from elo import update_ability, map_ability_to_level, expected_score, recalibrate_difficulty
from auth import (
    hash_password, verify_password, new_user_id, create_session,
    get_user_from_token, extract_bearer_token, now as auth_now,
)

REORDER_THRESHOLD = 35  # نفس القيمة في التصميم: عتبة إعادة بناء المسار
ASSESSMENT_MAX_Q = 8


def now():
    return datetime.now(timezone.utc).isoformat()


# ============================================================
# دوال منطقية (تُطابق pseudocode وثيقة التصميم)
# ============================================================

def get_student_abilities(conn, student_id):
    rows = conn.execute(
        """SELECT sa.skill_id, sa.ability_score, s.name, s.section, s.unit_title
           FROM student_abilities sa JOIN skills s ON s.id = sa.skill_id
           WHERE sa.student_id = ?""",
        (student_id,),
    ).fetchall()
    return {r["skill_id"]: dict(r) for r in rows}


def select_next_question(conn, assessment):
    """اختيار السؤال التالي: أقل مهارة عدد أسئلة مُجابة، ثم أقرب صعوبة لقدرة الطالب."""
    asked_ids = json.loads(assessment["asked_question_ids"])
    student_id = assessment["student_id"]

    skills = conn.execute("SELECT id FROM skills").fetchall()
    counts = {s["id"]: 0 for s in skills}
    if asked_ids:
        placeholders = ",".join("?" * len(asked_ids))
        rows = conn.execute(
            f"SELECT skill_id FROM questions WHERE id IN ({placeholders})", asked_ids
        ).fetchall()
        for r in rows:
            counts[r["skill_id"]] += 1

    min_count = min(counts.values())
    candidate_skills = [sid for sid, c in counts.items() if c == min_count]
    target_skill = candidate_skills[0]  # حتمي هنا لتسهيل الاختبار (بدل عشوائي)

    ability_row = conn.execute(
        "SELECT ability_score FROM student_abilities WHERE student_id=? AND skill_id=?",
        (student_id, target_skill),
    ).fetchone()
    ability = ability_row["ability_score"] if ability_row else 500

    q_placeholder = ",".join("?" * len(asked_ids)) if asked_ids else None
    query = "SELECT * FROM questions WHERE skill_id = ?"
    params = [target_skill]
    if asked_ids:
        query += f" AND id NOT IN ({q_placeholder})"
        params += asked_ids
    pool = conn.execute(query, params).fetchall()
    if not pool:
        return None

    pool = sorted(pool, key=lambda q: abs(q["difficulty_rating"] - ability))
    return pool[0]


def build_path(conn, student_id):
    """يبني المسار: يرتّب المهارات من الأضعف قدرة إلى الأقوى."""
    abilities = get_student_abilities(conn, student_id)
    ordered = sorted(abilities.values(), key=lambda a: a["ability_score"])
    path = []
    for i, a in enumerate(ordered):
        path.append({
            "skill_id": a["skill_id"],
            "unit_title": a["unit_title"],
            "section": a["section"],
            "ability": a["ability_score"],
            "level": map_ability_to_level(a["ability_score"]),
            "status": "current" if i == 0 else "upcoming",
            "estimated_minutes": 20,
        })
    return path


# ============================================================
# الخادم
# ============================================================

ROUTES = []


def route(method, pattern):
    regex = re.compile("^" + pattern + "$")

    def decorator(fn):
        ROUTES.append((method, regex, fn))
        return fn
    return decorator


@route("POST", r"/api/students/onboarding")
def onboarding(handler, match, body):
    conn = get_connection()
    student_id = str(uuid.uuid4())
    conn.execute(
        "INSERT INTO students (id, goal, weekly_time_available, created_at) VALUES (?, ?, ?, ?)",
        (student_id, body.get("goal", ""), body.get("weekly_time_available", 90), now()),
    )
    # تهيئة قدرة افتراضية (500) لكل مهارة
    skills = conn.execute("SELECT id FROM skills").fetchall()
    for s in skills:
        conn.execute(
            """INSERT INTO student_abilities (student_id, skill_id, ability_score, confidence_level, last_updated)
               VALUES (?, ?, 500, 0, ?)""",
            (student_id, s["id"], now()),
        )
    conn.commit()
    conn.close()
    return 200, {"student_id": student_id, "next_step": "diagnostic_assessment"}


@route("POST", r"/api/assessment/start")
def assessment_start(handler, match, body):
    conn = get_connection()
    student_id = body["student_id"]
    assessment_id = str(uuid.uuid4())
    conn.execute(
        """INSERT INTO assessments (id, student_id, status, asked_question_ids, max_questions, created_at)
           VALUES (?, ?, 'in_progress', '[]', ?, ?)""",
        (assessment_id, student_id, ASSESSMENT_MAX_Q, now()),
    )
    conn.commit()
    assessment = conn.execute("SELECT * FROM assessments WHERE id=?", (assessment_id,)).fetchone()
    q = select_next_question(conn, assessment)
    conn.close()
    return 200, {
        "assessment_id": assessment_id,
        "question": question_public(q),
        "progress": f"0/{ASSESSMENT_MAX_Q}",
    }


@route("POST", r"/api/assessment/(?P<assessment_id>[\w-]+)/answer")
def assessment_answer(handler, match, body):
    conn = get_connection()
    assessment_id = match["assessment_id"]
    assessment = conn.execute("SELECT * FROM assessments WHERE id=?", (assessment_id,)).fetchone()
    if not assessment:
        conn.close()
        return 404, {"error": "assessment not found"}

    question_id = body["question_id"]
    answer_idx = body["answer"]
    response_time_ms = body.get("response_time_ms", 0)
    student_id = assessment["student_id"]

    q = conn.execute("SELECT * FROM questions WHERE id=?", (question_id,)).fetchone()
    correct = int(answer_idx) == q["correct_index"]

    ability_row = conn.execute(
        "SELECT ability_score FROM student_abilities WHERE student_id=? AND skill_id=?",
        (student_id, q["skill_id"]),
    ).fetchone()
    ability_before = ability_row["ability_score"]
    ability_after = update_ability(ability_before, q["difficulty_rating"], correct)

    conn.execute(
        """UPDATE student_abilities SET ability_score=?, last_updated=?
           WHERE student_id=? AND skill_id=?""",
        (ability_after, now(), student_id, q["skill_id"]),
    )
    conn.execute(
        """INSERT INTO response_log (student_id, question_id, is_correct, response_time_ms, ability_before, ability_after, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (student_id, question_id, int(correct), response_time_ms, ability_before, ability_after, now()),
    )

    asked_ids = json.loads(assessment["asked_question_ids"])
    asked_ids.append(question_id)
    conn.execute(
        "UPDATE assessments SET asked_question_ids=? WHERE id=?",
        (json.dumps(asked_ids), assessment_id),
    )
    conn.commit()

    if len(asked_ids) >= assessment["max_questions"]:
        conn.execute("UPDATE assessments SET status='completed' WHERE id=?", (assessment_id,))
        conn.commit()
        conn.close()
        return 200, {"status": "completed", "redirect": "/path-preview", "correct": correct}

    assessment = conn.execute("SELECT * FROM assessments WHERE id=?", (assessment_id,)).fetchone()
    next_q = select_next_question(conn, assessment)
    conn.close()
    return 200, {
        "correct": correct,
        "next_question": question_public(next_q),
        "progress": f"{len(asked_ids)}/{assessment['max_questions']}",
    }


@route("GET", r"/api/students/(?P<student_id>[\w-]+)/path")
def get_path(handler, match, body):
    conn = get_connection()
    student_id = match["student_id"]
    student = conn.execute("SELECT * FROM students WHERE id=?", (student_id,)).fetchone()
    if not student:
        conn.close()
        return 404, {"error": "student not found"}
    path = build_path(conn, student_id)
    conn.close()
    est_minutes = sum(u["estimated_minutes"] for u in path)
    weekly = student["weekly_time_available"]
    est_days = max(1, round(est_minutes / (weekly / 7))) if weekly else None
    return 200, {"estimated_total_minutes": est_minutes, "estimated_days": est_days, "units": path}


@route("GET", r"/api/students/(?P<student_id>[\w-]+)/abilities")
def get_abilities(handler, match, body):
    conn = get_connection()
    abilities = get_student_abilities(conn, match["student_id"])
    conn.close()
    return 200, {k: {"ability": v["ability_score"], "level": map_ability_to_level(v["ability_score"])}
                 for k, v in abilities.items()}


@route("POST", r"/api/lessons/complete")
def lesson_complete(handler, match, body):
    """محاكاة إكمال درس فعلي: تحديث فوري للقدرة + فحص عتبة إعادة الترتيب."""
    conn = get_connection()
    student_id = body["student_id"]
    skill_id = body["skill_id"]
    performance = body["performance"]  # 'strong' | 'shaky'
    correct = performance == "strong"

    ability_row = conn.execute(
        "SELECT ability_score FROM student_abilities WHERE student_id=? AND skill_id=?",
        (student_id, skill_id),
    ).fetchone()
    ability_before = ability_row["ability_score"]
    # صعوبة افتراضية للدرس قريبة من قدرة الطالب الحالية
    lesson_difficulty = ability_before + (-60 if correct else 60)
    ability_after = update_ability(ability_before, lesson_difficulty, correct)

    conn.execute(
        "UPDATE student_abilities SET ability_score=?, last_updated=? WHERE student_id=? AND skill_id=?",
        (ability_after, now(), student_id, skill_id),
    )

    delta = abs(ability_after - ability_before)
    path_reordered = delta > REORDER_THRESHOLD

    conn.execute(
        """INSERT INTO lesson_completions (student_id, skill_id, performance, ability_before, ability_after, path_reordered, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (student_id, skill_id, performance, ability_before, ability_after, int(path_reordered), now()),
    )
    conn.commit()

    path = build_path(conn, student_id)
    conn.close()
    next_unit = next((u for u in path if u["status"] == "current"), None)
    return 200, {
        "ability_before": ability_before,
        "ability_after": ability_after,
        "delta": round(delta, 2),
        "path_updated": path_reordered,
        "next_unit": next_unit,
    }


@route("POST", r"/api/admin/recalibrate")
def recalibrate(handler, match, body):
    """Batch job: إعادة معايرة صعوبة الأسئلة بناءً على أداء الطلاب التراكمي."""
    conn = get_connection()
    questions = conn.execute("SELECT * FROM questions").fetchall()
    updated = []
    for q in questions:
        responses = conn.execute(
            "SELECT is_correct, ability_before FROM response_log WHERE question_id=?", (q["id"],)
        ).fetchall()
        if len(responses) < 3:  # MIN_SAMPLE_SIZE مخفّضة هنا لأغراض العرض التوضيحي
            continue
        actual_rate = sum(r["is_correct"] for r in responses) / len(responses)
        expected_rate = sum(
            expected_score(r["ability_before"], q["difficulty_rating"]) for r in responses
        ) / len(responses)
        new_difficulty = recalibrate_difficulty(q["difficulty_rating"], expected_rate, actual_rate)
        conn.execute("UPDATE questions SET difficulty_rating=? WHERE id=?", (new_difficulty, q["id"]))
        updated.append({"question_id": q["id"], "old": q["difficulty_rating"], "new": new_difficulty})
    conn.commit()
    conn.close()
    return 200, {"recalibrated": updated}


def question_public(q):
    """لا نُرجع correct_index للواجهة الأمامية أبدًا."""
    if q is None:
        return None
    return {
        "id": q["id"],
        "skill_id": q["skill_id"],
        "text": q["text"],
        "options": json.loads(q["options"]),
    }


# ============================================================
# نظام الهوية: تسجيل، دخول، خروج
# ============================================================

@route("POST", r"/api/auth/register")
def register(handler, match, body):
    username = (body.get("username") or "").strip()
    password = body.get("password") or ""
    if len(username) < 3 or len(password) < 6:
        return 400, {"error": "اسم المستخدم 3 أحرف على الأقل، وكلمة المرور 6 أحرف على الأقل"}

    conn = get_connection()
    existing = conn.execute("SELECT id FROM users WHERE username=?", (username,)).fetchone()
    if existing:
        conn.close()
        return 409, {"error": "اسم المستخدم مستخدم بالفعل"}

    user_id = new_user_id()
    conn.execute(
        "INSERT INTO users (id, username, password_hash, role, created_at) VALUES (?, ?, ?, 'student', ?)",
        (user_id, username, hash_password(password), auth_now()),
    )
    # إنشاء سجل الطالب المرتبط (نفس المعرّف) + تهيئة قدرات افتراضية
    conn.execute(
        "INSERT INTO students (id, goal, weekly_time_available, created_at) VALUES (?, ?, ?, ?)",
        (user_id, body.get("goal", ""), body.get("weekly_time_available", 90), auth_now()),
    )
    skills = conn.execute("SELECT id FROM skills").fetchall()
    for s in skills:
        conn.execute(
            """INSERT INTO student_abilities (student_id, skill_id, ability_score, confidence_level, last_updated)
               VALUES (?, ?, 500, 0, ?)""",
            (user_id, s["id"], auth_now()),
        )
    token = create_session(conn, user_id)
    conn.commit()
    conn.close()
    return 200, {"token": token, "student_id": user_id, "role": "student"}


@route("POST", r"/api/auth/login")
def login(handler, match, body):
    username = (body.get("username") or "").strip()
    password = body.get("password") or ""

    conn = get_connection()
    user = conn.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
    if not user or not verify_password(password, user["password_hash"]):
        conn.close()
        return 401, {"error": "اسم المستخدم أو كلمة المرور غير صحيحة"}

    token = create_session(conn, user["id"])
    conn.commit()
    conn.close()
    return 200, {"token": token, "student_id": user["id"], "role": user["role"]}


@route("POST", r"/api/auth/logout")
def logout(handler, match, body):
    token = extract_bearer_token(handler.headers)
    conn = get_connection()
    conn.execute("DELETE FROM sessions WHERE token=?", (token,))
    conn.commit()
    conn.close()
    return 200, {"ok": True}


def _require_role(conn, handler, role):
    """يتحقق من صلاحية الطلب؛ يرجع (user, None) أو (None, (status, payload)) عند الرفض."""
    token = extract_bearer_token(handler.headers)
    user = get_user_from_token(conn, token)
    if not user:
        return None, (401, {"error": "الجلسة غير صالحة، الرجاء تسجيل الدخول"})
    if role and user["role"] != role:
        return None, (403, {"error": "هذا الإجراء يتطلب صلاحية مشرف"})
    return user, None


# ============================================================
# تأسيس حساب المشرف (مرة واحدة فقط، محمي بكلمة سر بيئية)
# ============================================================

@route("POST", r"/api/admin/bootstrap")
def admin_bootstrap(handler, match, body):
    secret = os.environ.get("ADMIN_BOOTSTRAP_SECRET")
    provided = handler.headers.get("X-Bootstrap-Secret", "")
    if not secret or provided != secret:
        return 403, {"error": "كلمة سر التأسيس غير صحيحة أو غير مُفعّلة"}

    username = (body.get("username") or "").strip()
    password = body.get("password") or ""
    if len(username) < 3 or len(password) < 8:
        return 400, {"error": "اسم المستخدم 3 أحرف على الأقل، وكلمة مرور المشرف 8 أحرف على الأقل"}

    conn = get_connection()
    existing = conn.execute("SELECT id FROM users WHERE role='admin'").fetchone()
    if existing:
        conn.close()
        return 409, {"error": "يوجد حساب مشرف بالفعل"}

    user_id = new_user_id()
    conn.execute(
        "INSERT INTO users (id, username, password_hash, role, created_at) VALUES (?, ?, ?, 'admin', ?)",
        (user_id, username, hash_password(password), auth_now()),
    )
    conn.commit()
    conn.close()
    return 200, {"ok": True, "message": "تم إنشاء حساب المشرف، يمكنك تسجيل الدخول الآن"}


# ============================================================
# إدارة المحتوى: فيديوهات الدروس (مشرف فقط للكتابة)
# ============================================================

@route("POST", r"/api/admin/videos")
def create_video(handler, match, body):
    conn = get_connection()
    user, err = _require_role(conn, handler, "admin")
    if err:
        conn.close()
        return err
    video_id = str(uuid.uuid4())
    conn.execute(
        """INSERT INTO lesson_videos (id, skill_id, title, video_url, description, uploaded_by, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (video_id, body["skill_id"], body["title"], body["video_url"],
         body.get("description", ""), user["id"], auth_now()),
    )
    conn.commit()
    conn.close()
    return 200, {"id": video_id}


@route("GET", r"/api/admin/videos")
def list_videos_admin(handler, match, body):
    conn = get_connection()
    _, err = _require_role(conn, handler, "admin")
    if err:
        conn.close()
        return err
    rows = conn.execute("SELECT * FROM lesson_videos ORDER BY created_at DESC").fetchall()
    conn.close()
    return 200, {"videos": [dict(r) for r in rows]}


@route("DELETE", r"/api/admin/videos/(?P<video_id>[\w-]+)")
def delete_video(handler, match, body):
    conn = get_connection()
    _, err = _require_role(conn, handler, "admin")
    if err:
        conn.close()
        return err
    conn.execute("DELETE FROM lesson_videos WHERE id=?", (match["video_id"],))
    conn.commit()
    conn.close()
    return 200, {"ok": True}


@route("GET", r"/api/skills/(?P<skill_id>[\w-]+)/videos")
def list_videos_public(handler, match, body):
    """يستخدمها الطالب لمشاهدة فيديوهات مهارة معينة — لا يحتاج صلاحية مشرف."""
    conn = get_connection()
    rows = conn.execute(
        "SELECT id, title, video_url, description FROM lesson_videos WHERE skill_id=? ORDER BY created_at",
        (match["skill_id"],),
    ).fetchall()
    conn.close()
    return 200, {"videos": [dict(r) for r in rows]}


# ============================================================
# إدارة المحتوى: أسئلة اختبار المستوى (مشرف فقط للكتابة)
# ============================================================

@route("POST", r"/api/admin/questions")
def create_question(handler, match, body):
    conn = get_connection()
    _, err = _require_role(conn, handler, "admin")
    if err:
        conn.close()
        return err
    question_id = body.get("id") or str(uuid.uuid4())
    conn.execute(
        """INSERT INTO questions (id, skill_id, difficulty_rating, text, options, correct_index, type)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (question_id, body["skill_id"], body["difficulty"], body["text"],
         json.dumps(body["options"], ensure_ascii=False), body["correct_index"], body.get("type", "mcq")),
    )
    conn.commit()
    conn.close()
    return 200, {"id": question_id}


@route("GET", r"/api/admin/questions")
def list_questions_admin(handler, match, body):
    conn = get_connection()
    _, err = _require_role(conn, handler, "admin")
    if err:
        conn.close()
        return err
    rows = conn.execute("SELECT * FROM questions ORDER BY skill_id").fetchall()
    conn.close()
    result = []
    for r in rows:
        d = dict(r)
        d["options"] = json.loads(d["options"])
        result.append(d)
    return 200, {"questions": result}


@route("DELETE", r"/api/admin/questions/(?P<question_id>[\w-]+)")
def delete_question(handler, match, body):
    conn = get_connection()
    _, err = _require_role(conn, handler, "admin")
    if err:
        conn.close()
        return err
    conn.execute("DELETE FROM questions WHERE id=?", (match["question_id"],))
    conn.commit()
    conn.close()
    return 200, {"ok": True}


# ============================================================
# HTTP Handler
# ============================================================

class Handler(BaseHTTPRequestHandler):
    def _send(self, status, payload):
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization, X-Bootstrap-Secret")
        self.send_header("Access-Control-Allow-Methods", "GET,POST,DELETE,OPTIONS")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _dispatch(self, method):
        path = self.path.split("?")[0]
        body = {}
        if method == "POST":
            length = int(self.headers.get("Content-Length", 0))
            if length:
                try:
                    body = json.loads(self.rfile.read(length))
                except json.JSONDecodeError:
                    body = {}
        for m, regex, fn in ROUTES:
            if m != method:
                continue
            match = regex.match(path)
            if match:
                try:
                    status, payload = fn(self, match.groupdict(), body)
                except Exception as e:
                    status, payload = 500, {"error": str(e)}
                self._send(status, payload)
                return
        self._send(404, {"error": "not found", "path": path})

    def do_GET(self):
        self._dispatch("GET")

    def do_POST(self):
        self._dispatch("POST")

    def do_DELETE(self):
        self._dispatch("DELETE")

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization, X-Bootstrap-Secret")
        self.send_header("Access-Control-Allow-Methods", "GET,POST,DELETE,OPTIONS")
        self.end_headers()

    def log_message(self, format, *args):
        print(f"[{self.log_date_time_string()}] {format % args}")


if __name__ == "__main__":
    import os
    port = int(os.environ.get("PORT", 8000))  # منصات الاستضافة تحقن PORT تلقائيًا
    server = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    print(f"عقل منصة سهل يعمل على المنفذ {port}")
    server.serve_forever()
