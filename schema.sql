-- ============================================================
-- قاعدة بيانات عقل منصة سهل — تحضير اختبار القدرات العامة
-- مطابقة لنموذج البيانات في وثيقة التصميم
-- ============================================================

CREATE TABLE IF NOT EXISTS students (
    id                      TEXT PRIMARY KEY,
    goal                    TEXT NOT NULL,
    weekly_time_available   INTEGER NOT NULL,
    created_at              TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS skills (
    id                      TEXT PRIMARY KEY,
    name                    TEXT NOT NULL,
    section                 TEXT NOT NULL,          -- 'لفظي' أو 'كمي'
    unit_title              TEXT NOT NULL,
    prerequisite_skill_ids  TEXT DEFAULT '[]'        -- JSON array
);

CREATE TABLE IF NOT EXISTS questions (
    id                      TEXT PRIMARY KEY,
    skill_id                TEXT NOT NULL REFERENCES skills(id),
    difficulty_rating       REAL NOT NULL,
    text                    TEXT NOT NULL,
    options                 TEXT NOT NULL,           -- JSON array
    correct_index           INTEGER NOT NULL,
    type                    TEXT NOT NULL DEFAULT 'mcq'
);

-- قلب الذاكرة الديناميكية: قدرة الطالب في كل مهارة، تتحدّث باستمرار
CREATE TABLE IF NOT EXISTS student_abilities (
    student_id              TEXT NOT NULL REFERENCES students(id),
    skill_id                TEXT NOT NULL REFERENCES skills(id),
    ability_score           REAL NOT NULL DEFAULT 500,
    confidence_level        REAL NOT NULL DEFAULT 0,
    last_updated            TEXT NOT NULL,
    PRIMARY KEY (student_id, skill_id)
);

CREATE TABLE IF NOT EXISTS response_log (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id              TEXT NOT NULL REFERENCES students(id),
    question_id             TEXT NOT NULL REFERENCES questions(id),
    is_correct               INTEGER NOT NULL,
    response_time_ms        INTEGER,
    ability_before           REAL NOT NULL,
    ability_after            REAL NOT NULL,
    created_at               TEXT NOT NULL
);

-- تتبع جلسة التقييم التشخيصي (لأن HTTP عديم الحالة)
CREATE TABLE IF NOT EXISTS assessments (
    id                      TEXT PRIMARY KEY,
    student_id              TEXT NOT NULL REFERENCES students(id),
    status                  TEXT NOT NULL DEFAULT 'in_progress', -- in_progress | completed
    asked_question_ids      TEXT NOT NULL DEFAULT '[]',           -- JSON array
    max_questions            INTEGER NOT NULL DEFAULT 8,
    created_at               TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS lesson_completions (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id              TEXT NOT NULL REFERENCES students(id),
    skill_id                TEXT NOT NULL REFERENCES skills(id),
    performance              TEXT NOT NULL,           -- 'strong' | 'shaky'
    ability_before            REAL NOT NULL,
    ability_after             REAL NOT NULL,
    path_reordered            INTEGER NOT NULL DEFAULT 0,
    created_at                TEXT NOT NULL
);

-- ============================================================
-- نظام الهوية: مستخدمون (طلاب أو مشرفون) + جلسات الدخول
-- ============================================================

CREATE TABLE IF NOT EXISTS users (
    id                      TEXT PRIMARY KEY,
    username                TEXT NOT NULL UNIQUE,
    password_hash           TEXT NOT NULL,          -- salt:hash (PBKDF2)
    role                    TEXT NOT NULL DEFAULT 'student',  -- 'student' | 'admin'
    created_at              TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (
    token                   TEXT PRIMARY KEY,
    user_id                 TEXT NOT NULL REFERENCES users(id),
    created_at              TEXT NOT NULL,
    expires_at              TEXT NOT NULL
);

-- ============================================================
-- إدارة المحتوى: فيديوهات الدروس التي يرفعها المشرف
-- ============================================================

CREATE TABLE IF NOT EXISTS lesson_videos (
    id                      TEXT PRIMARY KEY,
    skill_id                TEXT NOT NULL REFERENCES skills(id),
    title                   TEXT NOT NULL,
    video_url               TEXT NOT NULL,
    description             TEXT DEFAULT '',
    uploaded_by             TEXT REFERENCES users(id),
    created_at              TEXT NOT NULL
);
