"""
خوارزمية التقييم التكيّفي — نموذج Elo
مطابقة تمامًا للمعادلات في وثيقة تصميم عقل منصة سهل.
"""

K = 40  # معامل سرعة التغيير


def expected_score(ability: float, difficulty: float) -> float:
    """الاحتمال المتوقع لنجاح الطالب في سؤال بصعوبة معينة."""
    return 1 / (1 + 10 ** ((difficulty - ability) / 400))


def update_ability(ability: float, difficulty: float, correct: bool) -> float:
    """تحديث قدرة الطالب بعد إجابة سؤال."""
    p = expected_score(ability, difficulty)
    actual = 1 if correct else 0
    return round(ability + K * (actual - p), 2)


def map_ability_to_level(ability: float) -> str:
    """تحويل القدرة الرقمية إلى مستوى عملي مفهوم."""
    if ability < 450:
        return "يحتاج تأسيس"
    elif ability < 650:
        return "متوسط"
    else:
        return "جاهز تقريبًا"


K_Q = 20  # معامل تحديث صعوبة السؤال نفسه (أبطأ من تحديث الطالب)


def recalibrate_difficulty(old_difficulty: float, expected_success_rate: float,
                            actual_success_rate: float) -> float:
    """
    إعادة معايرة صعوبة السؤال بناءً على أداء الطلاب الفعلي التراكمي.
    تُستخدم في batch job دوري (انظر recalibrate_job.py).
    """
    adjustment = K_Q * (expected_success_rate - actual_success_rate)
    return round(old_difficulty + adjustment, 2)
