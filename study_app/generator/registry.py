"""学年・教科・ジャンルから問題セットを組み立てる。"""
from __future__ import annotations

import random
import time
from typing import Any, Dict, List, Optional

from . import japanese, math
from .base import Question

SUBJECTS: Dict[str, Dict[str, Any]] = {
    "math": {"label": "算数", "topics": math.MATH_TOPICS, "generators": math.GENERATORS},
    "japanese": {"label": "国語", "topics": japanese.JAPANESE_TOPICS, "generators": japanese.GENERATORS},
}
DIFFICULTIES = [
    ("auto", "おまかせ（成績で自動）"),
    ("easy", "やさしい"),
    ("normal", "ふつう"),
    ("hard", "むずかしい"),
]


def topics_for(subject: str, grade: int) -> List[Dict[str, str]]:
    entry = SUBJECTS.get(subject)
    if not entry or grade not in entry["topics"]:
        return []
    return [{"key": key, "label": label} for key, label in entry["topics"][grade]]


def config() -> Dict[str, Any]:
    return {
        "grades": [{"value": grade, "label": f"小学{grade}年生"} for grade in range(1, 7)],
        "subjects": [{"key": key, "label": value["label"]} for key, value in SUBJECTS.items()],
        "difficulties": [{"key": key, "label": label} for key, label in DIFFICULTIES],
        "topics": {
            subject: {str(grade): topics_for(subject, grade) for grade in range(1, 7)}
            for subject in SUBJECTS
        },
    }


def _difficulty_plan(base: str, count: int) -> List[str]:
    """自動モード用: 1回の出題内でやさしい→むずかしい順に並べる。"""
    base = base if base in {"easy", "normal", "hard"} else "normal"
    if count <= 1:
        return [base]
    if base == "easy":
        # まずは基礎固め。後半だけ少しふつうを混ぜる
        split = max(1, int(count * 0.7))
        return ["easy"] * split + ["normal"] * (count - split)
    if base == "hard":
        split = max(1, int(count * 0.3))
        return ["normal"] * split + ["hard"] * (count - split)
    # normal: 前半やさしい・中盤ふつう・後半少しむずかしい
    first = max(1, int(count * 0.3))
    last = max(1, int(count * 0.2))
    middle = count - first - last
    return ["easy"] * first + ["normal"] * middle + ["hard"] * last


def generate_quiz(subject: str, grade: int, topics: Optional[List[str]] = None,
                  count: int = 10, difficulty: str = "normal", seed: Optional[int] = None,
                  difficulty_sequence: Optional[List[str]] = None) -> List[Question]:
    entry = SUBJECTS.get(subject)
    if not entry:
        raise ValueError(f"unknown subject: {subject}")
    if grade not in entry["topics"]:
        raise ValueError(f"grade must be 1-6, got: {grade}")
    if difficulty not in dict(DIFFICULTIES):
        raise ValueError(f"unknown difficulty: {difficulty}")

    available = [key for key, _ in entry["topics"][grade]]
    selected = [key for key in (topics or []) if key in available] or available
    rng = random.Random(seed if seed is not None else int(time.time_ns()))

    # 難易度は問題ごとに決められる（自動履修: 易しい→むずかしい）
    if difficulty_sequence:
        plan = [d if d in {"easy", "normal", "hard"} else "normal" for d in difficulty_sequence]
    elif difficulty == "auto":
        plan = _difficulty_plan("normal", max(1, min(count, 50)))
    else:
        plan = [difficulty] * max(1, min(count, 50))

    questions: List[Question] = []
    seen: Dict[str, int] = {}
    attempts = 0
    target = max(1, min(count, 50))
    # 文章問題など選択肢の母数が少ないジャンルは、同じ問題を何度か出してもよい
    max_repeat = 8
    while len(questions) < target and attempts < 2000:
        # カリキュラム順（selectedはやさしい基礎→応用の順）に沿って出す
        topic = selected[len(questions) % len(selected)]
        generator = entry["generators"].get(topic)
        if not generator:
            attempts += 1
            continue
        q_difficulty = plan[len(questions)] if len(questions) < len(plan) else plan[-1]
        question = generator(rng, grade, q_difficulty, f"{subject}-{grade}-{len(questions) + 1}")
        if seen.get(question.prompt, 0) >= max_repeat:
            attempts += 1
            continue
        seen[question.prompt] = seen.get(question.prompt, 0) + 1
        questions.append(question)
        attempts += 1
    return questions
