import os
import sys
from db import init_db, DB_PATH
from seed_data import seed

if __name__ == "__main__":
    # --reset يمسح القاعدة القديمة بالكامل (للتطوير المحلي فقط).
    # بدون هذا العلم، التشغيل آمن ولا يمسح بيانات طلاب حقيقيين على الاستضافة
    # (schema.sql يستخدم IF NOT EXISTS، وseed يستخدم INSERT OR IGNORE).
    if "--reset" in sys.argv and os.path.exists(DB_PATH):
        os.remove(DB_PATH)
    init_db()
    seed()
    print(f"قاعدة البيانات جاهزة في: {DB_PATH}")
