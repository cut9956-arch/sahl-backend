import sqlite3
import os

# يقرأ من متغير بيئة DB_PATH إن وُجد (مفيد لتوجيه القاعدة إلى مجلد
# تخزين دائم/Volume على منصات الاستضافة)، وإلا يستخدم مسارًا محليًا.
DB_PATH = os.environ.get("DB_PATH", os.path.join(os.path.dirname(__file__), "sahl.db"))


def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    conn = get_connection()
    schema_path = os.path.join(os.path.dirname(__file__), "schema.sql")
    with open(schema_path, "r", encoding="utf-8") as f:
        conn.executescript(f.read())
    conn.commit()
    conn.close()
