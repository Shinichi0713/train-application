"""学習支援アプリの FastAPI エントリポイント。

起動方法（いずれも可）:
    python run_study.py
    python -m study_app.main
    python study_app/main.py
"""
from __future__ import annotations

# `python study_app/main.py` のように直接実行された場合でも相対 import を効かせる
if __package__ in (None, ""):
    import sys
    from pathlib import Path as _Path
    sys.path.insert(0, str(_Path(__file__).resolve().parent.parent))
    __package__ = "study_app"

import hashlib
import random
import threading
import uuid
from collections import OrderedDict
from datetime import datetime, timedelta
from typing import Dict, List, Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import farm as farm_catalog
from .config import DB_PATH, STATIC_DIR
from .generator.base import answers_match
from .generator.registry import config, generate_quiz, _difficulty_plan
from .models import (
    AccountAgeRequest, AccountCreate, AnswerRequest, DailyTestAnswerRequest,
    DailyTestClaimRequest, DailyTestStartRequest, DeleteAccountRequest, FarmAccountRequest, FarmAnimalBuyRequest,
    FarmBuildingRequest, FarmBuyToolRequest, FarmCollectRequest, FarmCollectWorkerRequest, FarmConvertFeedRequest,
    FarmCookRequest, FarmEatRequest, FarmFeedAnimalRequest, FarmFishRequest, FarmGatherRequest,
    FarmGiftAnimalRequest, FarmGiftRequest, FarmGiftVisitorRequest, FarmHarvestRequest,
    FarmHireWorkerRequest, FarmInviteVisitorRequest, FarmPlantRequest, FarmShopBuyRequest,
    FarmToolActionRequest, CityUnlockAreaRequest, CityBuildRequest, CityDemolishRequest, LoginRequest, MissionClaimRequest, QuizRequest,
)
from .store import ProgressStore

app = FastAPI(title="まなびサポート", description="小学生向け 算数・国語 学習支援アプリ")
store = ProgressStore(DB_PATH)


@app.middleware("http")
async def _no_cache_for_assets(request, call_next):
    """画面・静的ファイルの古いキャッシュが残らないようにする。"""
    response = await call_next(request)
    if request.url.path == "/" or request.url.path.startswith("/static/"):
        response.headers["Cache-Control"] = "no-cache"
    return response

_quizzes: "OrderedDict[str, dict]" = OrderedDict()
_quiz_lock = threading.Lock()
_MAX_QUIZZES = 100

_daily_tests: "OrderedDict[str, dict]" = OrderedDict()
_MAX_DAILY_TESTS = 100


def _save_daily_test(payload: dict) -> str:
    test_id = uuid.uuid4().hex
    with _quiz_lock:
        _daily_tests[test_id] = payload
        while len(_daily_tests) > _MAX_DAILY_TESTS:
            _daily_tests.popitem(last=False)
    return test_id


def _get_daily_test(test_id: str) -> dict:
    with _quiz_lock:
        test = _daily_tests.get(test_id)
        if not test:
            raise HTTPException(status_code=404, detail="テストが見つかりません。もう一度 はじめから やり直してください。")
        _daily_tests.move_to_end(test_id)
        return test


def _save_quiz(payload: dict) -> str:
    quiz_id = uuid.uuid4().hex
    with _quiz_lock:
        _quizzes[quiz_id] = payload
        while len(_quizzes) > _MAX_QUIZZES:
            _quizzes.popitem(last=False)
    return quiz_id


def _get_quiz(quiz_id: str) -> dict:
    with _quiz_lock:
        quiz = _quizzes.get(quiz_id)
        if not quiz:
            raise HTTPException(status_code=404, detail="クイズが見つかりません。もう一度問題を出してください。")
        _quizzes.move_to_end(quiz_id)
        return quiz


def _account_or_404(account_id: int) -> dict:
    account = store.get_account(account_id)
    if not account:
        raise HTTPException(status_code=404, detail="アカウントが見つかりません")
    return account


def _farm_action(action, *args):
    try:
        return action(*args)
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error))
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


def _handle_account_error(error: Exception) -> None:
    if isinstance(error, LookupError):
        raise HTTPException(status_code=404, detail=str(error))
    if isinstance(error, (PermissionError, ValueError)):
        raise HTTPException(status_code=400, detail=str(error))
    raise error


# ---------------- チャレンジ（学年と年齢の差でポイント増減） ----------------
def _expected_grade(age: int) -> int:
    """年齢から想定される学年（6さい入学 → 7さい小1 ... 12さい小6）。"""
    return max(1, min(6, int(age) - 6))


def _challenge_for(account: Optional[dict], grade: int) -> dict:
    """選択した学年と年齢から想定される学年を比べて、ポイント倍率を返す。"""
    age = account.get("age") if account else None
    if not age:
        return {
            "active": False,
            "age": None,
            "expected_grade": None,
            "selected_grade": grade,
            "difference": 0,
            "multiplier": 1.0,
            "percent": 0,
            "label": "ふつう",
        }
    expected = _expected_grade(age)
    difference = grade - expected
    if difference >= 2:
        multiplier, label = 1.5, "すごいチャレンジ"
    elif difference == 1:
        multiplier, label = 1.3, "チャレンジ"
    elif difference == 0:
        multiplier, label = 1.0, "ふつう"
    elif difference == -1:
        multiplier, label = 0.8, "やさしめ"
    else:
        multiplier, label = 0.6, "ゆっくり"
    return {
        "active": True,
        "age": age,
        "expected_grade": expected,
        "selected_grade": grade,
        "difference": difference,
        "multiplier": multiplier,
        "percent": int(round((multiplier - 1) * 100)),
        "label": label,
    }


# ---------------- デイリーテスト（AIライバルとの順位戦） ----------------
TEST_QUESTION_COUNT = 10

# 名前・得意科目・実力を持つ AI ライバル。日付と条件が同じならスコアは毎回同じ。
AI_RIVALS = [
    {"key": "haruto", "name": "はると", "emoji": "🦊", "base": 0.84,
     "affinity": {"math": 0.06, "japanese": -0.02}, "note": "計算が とくい"},
    {"key": "yui", "name": "ゆい", "emoji": "🐰", "base": 0.79,
     "affinity": {"math": -0.03, "japanese": 0.08}, "note": "読解が とくい"},
    {"key": "sota", "name": "そうた", "emoji": "🐻", "base": 0.72,
     "affinity": {"math": 0.03, "japanese": 0.01}, "note": "コツコツ型"},
    {"key": "mei", "name": "めい", "emoji": "🐱", "base": 0.65,
     "affinity": {"math": 0.00, "japanese": 0.05}, "note": "ことばが すき"},
    {"key": "riku", "name": "りく", "emoji": "🐧", "base": 0.57,
     "affinity": {"math": 0.05, "japanese": -0.02}, "note": "これから のびる"},
]

# 順位に応じた報酬（ユーザー＋ライバル5人 = 6人）
TEST_REWARDS = [
    {"rank": 1, "label": "ゆうしょう！", "points": 150, "resources": {"iron": 2, "milk": 3}},
    {"rank": 2, "label": "準ゆうしょう", "points": 100, "resources": {"coal": 3, "egg": 3}},
    {"rank": 3, "label": "3位", "points": 70, "resources": {"wood": 5, "vegetable": 5}},
    {"rank": 4, "label": "4位", "points": 40, "resources": {"vegetable": 3}},
    {"rank": 5, "label": "5位", "points": 25, "resources": {}},
    {"rank": 6, "label": "参加賞", "points": 15, "resources": {}},
]

SUBJECT_LABELS = {"math": "算数", "japanese": "国語"}


def _today_str() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def _tomorrow_str() -> str:
    return (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d")


def _reward_items(resources: Dict[str, int]) -> List[dict]:
    items = []
    for key, amount in (resources or {}).items():
        meta = farm_catalog.RESOURCE_META.get(key, {})
        items.append({
            "key": key,
            "name": meta.get("name", key),
            "emoji": meta.get("emoji", "🎁"),
            "amount": int(amount),
        })
    return items


def _reward_public(reward: dict) -> dict:
    return {
        "rank": reward["rank"],
        "label": reward["label"],
        "points": reward["points"],
        "resources": _reward_items(reward["resources"]),
    }


def _reward_for_rank(rank: int) -> dict:
    index = max(0, min(len(TEST_REWARDS) - 1, int(rank) - 1))
    return TEST_REWARDS[index]


def _present_test(result: Optional[dict], today: str) -> Optional[dict]:
    if not result:
        return None
    data = dict(result)
    data["can_claim"] = (not result["claimed"]) and result["test_date"] < today
    data["reward_items"] = _reward_items(result.get("reward_resources") or {})
    data["subject_label"] = SUBJECT_LABELS.get(result["subject"], result["subject"])
    return data


def _rival_score(rival: dict, grade: int, subject: str, date_str: str):
    """日付・学年・教科・ライバルで決まる、毎回同じスコア。"""
    seed = f"{date_str}|{grade}|{subject}|{rival['key']}"
    digest = hashlib.sha256(seed.encode("utf-8")).digest()
    rng = random.Random(int.from_bytes(digest[:8], "big"))
    grade_penalty = max(0, int(grade) - 3) * 0.03
    probability = rival["base"] + rival["affinity"].get(subject, 0.0) - grade_penalty
    probability = max(0.15, min(0.98, probability))
    score = sum(1 for _ in range(TEST_QUESTION_COUNT) if rng.random() < probability)
    elapsed = rng.randint(70, 200) + int(grade) * 4
    return score, elapsed


def _build_leaderboard(account: dict, date_str: str, grade: int, subject: str,
                       user_score: int, user_elapsed: int) -> List[dict]:
    entries = []
    for rival in AI_RIVALS:
        score, elapsed = _rival_score(rival, grade, subject, date_str)
        entries.append({
            "key": rival["key"], "name": rival["name"], "emoji": rival["emoji"],
            "note": rival["note"], "score": score, "total": TEST_QUESTION_COUNT,
            "elapsed": elapsed, "is_user": False,
        })
    entries.append({
        "key": "you", "name": account["nickname"], "emoji": "🧑‍🎓",
        "note": "あなた", "score": user_score, "total": TEST_QUESTION_COUNT,
        "elapsed": user_elapsed, "is_user": True,
    })
    entries.sort(key=lambda entry: (
        -entry["score"], entry["elapsed"], 0 if entry["is_user"] else 1, entry["key"]
    ))
    for index, entry in enumerate(entries, 1):
        entry["rank"] = index
    return entries


def _test_public_config() -> dict:
    return {
        "rivals": [
            {"key": r["key"], "name": r["name"], "emoji": r["emoji"], "note": r["note"]}
            for r in AI_RIVALS
        ],
        "rewards": [_reward_public(reward) for reward in TEST_REWARDS],
        "question_count": TEST_QUESTION_COUNT,
        "window": "00:00〜23:59",
    }


@app.get("/")
def index():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/config")
def get_config():
    return config()


# ---------------- アカウント ----------------
@app.get("/api/accounts")
def list_accounts():
    return store.list_accounts()


@app.post("/api/accounts", status_code=201)
def create_account(request: AccountCreate):
    if any(item["nickname"] == request.nickname for item in store.list_accounts()):
        raise HTTPException(status_code=400, detail="同じなまえのアカウントがあります")
    account = store.create_account(request.nickname, request.pin, request.age)
    return store.login(account["id"], request.pin, trusted=True)


@app.post("/api/accounts/{account_id}/age")
def set_account_age(account_id: int, request: AccountAgeRequest):
    try:
        return store.set_account_age(account_id, request.age)
    except LookupError as error:
        _handle_account_error(error)


@app.get("/api/accounts/{account_id}")
def get_account(account_id: int):
    return _account_or_404(account_id)


@app.post("/api/accounts/{account_id}/login")
def login(account_id: int, request: LoginRequest):
    try:
        return store.login(account_id, request.pin, request.trusted)
    except (LookupError, PermissionError, ValueError) as error:
        _handle_account_error(error)


@app.post("/api/accounts/{account_id}/delete")
def delete_account(account_id: int, request: DeleteAccountRequest):
    try:
        store.delete_account(account_id, request.pin, request.trusted)
    except (LookupError, PermissionError, ValueError) as error:
        _handle_account_error(error)
    return {"ok": True}


@app.get("/api/accounts/{account_id}/progress")
def get_account_progress(account_id: int):
    try:
        return store.account_progress(account_id)
    except LookupError as error:
        _handle_account_error(error)


@app.get("/api/accounts/{account_id}/analysis")
def get_account_analysis(account_id: int):
    try:
        return store.analysis(account_id)
    except LookupError as error:
        _handle_account_error(error)


@app.get("/api/learning-stage")
def get_learning_stage(account_id: int = Query(...), subject: str = Query("math"), grade: int = Query(1, ge=1, le=6)):
    _account_or_404(account_id)
    return store.learning_stage(account_id, subject, grade)


@app.post("/api/missions/claim")
def claim_mission(request: MissionClaimRequest):
    try:
        return store.claim_mission(request.account_id, request.mission_key)
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error))
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


# ---------------- クイズ ----------------
@app.post("/api/quiz")
def create_quiz(request: QuizRequest):
    account = _account_or_404(request.account_id)
    topics = request.topics
    if request.adaptive:
        weak = store.weak_topics(request.account_id, subject=request.subject, grade=request.grade, limit=5)
        weak_keys = [item["topic"] for item in weak]
        if weak_keys:
            topics = weak_keys

    stage = store.learning_stage(request.account_id, request.subject, request.grade)
    difficulty = request.difficulty
    difficulty_sequence = None
    if difficulty == "auto":
        difficulty = stage["difficulty"]
        difficulty_sequence = _difficulty_plan(difficulty, request.count)
        stage["auto"] = True
    else:
        # 手動むずかしさでも、1回の出題はやさしい→むずかしい順に並べる
        difficulty_sequence = _difficulty_plan(difficulty, request.count)
        stage["auto"] = False
        stage["selected_difficulty"] = request.difficulty

    questions = generate_quiz(
        subject=request.subject,
        grade=request.grade,
        topics=topics,
        count=request.count,
        difficulty=difficulty,
        difficulty_sequence=difficulty_sequence,
    )
    payload = {
        "account_id": request.account_id,
        "grade": request.grade,
        "subject": request.subject,
        "questions": {q.id: q for q in questions},
        "order": [q.id for q in questions],
        "answered": {},
        "rewarded": False,
        "adaptive": bool(request.adaptive),
        "stage": stage,
    }
    return {
        "quiz_id": _save_quiz(payload),
        "grade": request.grade,
        "subject": request.subject,
        "total": len(questions),
        "questions": [q.public() for q in questions],
        "adaptive": bool(request.adaptive),
        "challenge": _challenge_for(account, request.grade),
        "stage": stage,
    }


@app.post("/api/quiz/{quiz_id}/answer")
def answer(quiz_id: str, request: AnswerRequest):
    quiz = _get_quiz(quiz_id)
    question = quiz["questions"].get(request.question_id)
    if not question:
        raise HTTPException(status_code=400, detail="問題が見つかりません。")

    account_id = quiz["account_id"]
    account = _account_or_404(account_id)
    challenge = _challenge_for(account, quiz["grade"])
    multiplier = challenge["multiplier"]

    # 二重送信でもポイントが増えないようにする
    if question.id in quiz["answered"]:
        return {
            "correct": quiz["answered"][question.id],
            "correct_answer": question.answer,
            "explanation": question.explanation,
            "answered": len(quiz["answered"]),
            "total": len(quiz["order"]),
            "earned": 0,
            "challenge": challenge,
            "account": account,
            "encounters": [],
            "skills": store.get_skills(account_id),
            "skill_gain": None,
        }

    correct = answers_match(request.answer, question.answer)
    store.record(question.subject, question.grade, question.topic, question.prompt,
                 correct, request.answer, question.answer, account_id)
    # 学習した教科のスキルを伸ばす（正解で大きく、挑戦でも少しずつ）
    skill_gain = store.add_skill_xp(account_id, question.subject, correct)

    with _quiz_lock:
        quiz["answered"][question.id] = correct
        answered_count = len(quiz["answered"])
        completed = answered_count == len(quiz["order"]) and not quiz["rewarded"]
        if completed:
            quiz["rewarded"] = True
        correct_count = sum(1 for value in quiz["answered"].values() if value)

    # 正解10点／連続5回ごとにボーナス5点／間違えても参加点2点
    # チャレンジ倍率は獲得ポイントすべてに同じようにかける
    challenge_suffix = "" if multiplier == 1.0 else f"（{challenge['label']}）"

    def award(reason: str, amount: int) -> int:
        adjusted = max(0, int(round(amount * multiplier)))
        store.add_points(account_id, reason + challenge_suffix, adjusted)
        return adjusted

    if correct:
        streak = account["streak"] + 1
        base, reason = 10, "正解"
        bonus = 5 if streak % 5 == 0 else 0
    else:
        streak = 0
        base, reason = 2, "がんばり点数"
        bonus = 0
    store.set_streak(account_id, streak)
    earned = award(reason, base)
    if bonus:
        earned += award("連続正解ボーナス", bonus)

    if completed:
        rate = correct_count / len(quiz["order"])
        if rate == 1:
            completion = ("全問正解ボーナス", 50)
        elif rate >= 0.8:
            completion = ("よくできたボーナス", 20)
        else:
            completion = ("がんばりボーナス", 10)
        earned += award(completion[0], completion[1])

    encounters = store.check_worker_encounters(account_id, correct, streak)
    return {
        "correct": correct,
        "correct_answer": question.answer,
        "explanation": question.explanation,
        "answered": answered_count,
        "total": len(quiz["order"]),
        "earned": earned,
        "challenge": challenge,
        "account": store.get_account(account_id),
        "encounters": encounters,
        "skills": store.get_skills(account_id),
        "skill_gain": skill_gain,
    }


@app.get("/api/quiz/{quiz_id}/result")
def quiz_result(quiz_id: str):
    quiz = _get_quiz(quiz_id)
    answered = quiz["answered"]
    items = []
    for qid in quiz["order"]:
        question = quiz["questions"][qid]
        if qid not in answered:
            continue
        items.append({
            "prompt": question.prompt,
            "topic": question.topic,
            "correct": answered[qid],
            "correct_answer": question.answer,
            "explanation": question.explanation,
        })
    ok = sum(1 for item in items if item["correct"])
    account = store.get_account(quiz["account_id"])
    return {
        "answered": len(items),
        "total": len(quiz["order"]),
        "correct": ok,
        "items": items,
        "challenge": _challenge_for(account, quiz["grade"]),
    }


# ---------------- デイリーテスト ----------------
@app.get("/api/tests")
def get_daily_tests(account_id: int = Query(...)):
    _account_or_404(account_id)
    today = _today_str()
    context = store.test_context(account_id, today)
    return {
        "date": today,
        "tomorrow": _tomorrow_str(),
        "today": _present_test(context["today"], today),
        "pending": [_present_test(item, today) for item in context["pending"]],
        "history": [_present_test(item, today) for item in context["history"]],
        "can_take": context["today"] is None,
        **_test_public_config(),
    }


@app.post("/api/tests/start")
def start_daily_test(request: DailyTestStartRequest):
    account = _account_or_404(request.account_id)
    if request.subject not in SUBJECT_LABELS:
        raise HTTPException(status_code=400, detail="教科が 正しくありません")
    today = _today_str()
    if store.get_test_result(request.account_id, today):
        raise HTTPException(status_code=400, detail="きょうのテストは もう受けました。結果は あした 発表です。")
    questions = generate_quiz(
        subject=request.subject,
        grade=request.grade,
        topics=[],
        count=TEST_QUESTION_COUNT,
        difficulty="normal",
    )
    if not questions:
        raise HTTPException(status_code=400, detail="テストの問題を つくれませんでした")
    payload = {
        "account_id": request.account_id,
        "date": today,
        "grade": request.grade,
        "subject": request.subject,
        "questions": {q.id: q for q in questions},
        "order": [q.id for q in questions],
        "answered": {},
        "started_at": datetime.now().isoformat(timespec="seconds"),
        "completed": False,
    }
    test_id = _save_daily_test(payload)
    return {
        "test_id": test_id,
        "date": today,
        "grade": request.grade,
        "subject": request.subject,
        "subject_label": SUBJECT_LABELS[request.subject],
        "total": len(questions),
        "questions": [q.public() for q in questions],
        **_test_public_config(),
    }


@app.post("/api/tests/{test_id}/answer")
def answer_daily_test(test_id: str, request: DailyTestAnswerRequest):
    test = _get_daily_test(test_id)
    question = test["questions"].get(request.question_id)
    if not question:
        raise HTTPException(status_code=400, detail="問題が 見つかりません")

    if question.id in test["answered"]:
        return {
            "correct": test["answered"][question.id],
            "correct_answer": question.answer,
            "explanation": question.explanation,
            "answered": len(test["answered"]),
            "total": len(test["order"]),
            "completed": bool(test.get("completed")),
        }

    account_id = test["account_id"]
    account = _account_or_404(account_id)
    correct = answers_match(request.answer, question.answer)
    # テストの回答も学習記録として残す（ポイントはテスト報酬でのみ付与）
    store.record(question.subject, question.grade, question.topic, question.prompt,
                 correct, request.answer, question.answer, account_id)

    with _quiz_lock:
        test["answered"][question.id] = correct
        answered_count = len(test["answered"])
        completed = answered_count == len(test["order"]) and not test["completed"]
        if completed:
            test["completed"] = True
        correct_count = sum(1 for value in test["answered"].values() if value)

    response = {
        "correct": correct,
        "correct_answer": question.answer,
        "explanation": question.explanation,
        "answered": answered_count,
        "total": len(test["order"]),
        "completed": False,
    }

    if completed:
        try:
            started = datetime.fromisoformat(test["started_at"])
            elapsed = max(1, int((datetime.now() - started).total_seconds()))
        except (ValueError, TypeError):
            elapsed = 1
        leaderboard = _build_leaderboard(
            account, test["date"], test["grade"], test["subject"], correct_count, elapsed
        )
        user_entry = next(entry for entry in leaderboard if entry["is_user"])
        reward = _reward_for_rank(user_entry["rank"])
        saved = store.save_test_result(
            account_id, test["date"], test["grade"], test["subject"],
            correct_count, len(test["order"]), elapsed, user_entry["rank"],
            leaderboard, reward["points"], reward["resources"],
        )
        response.update({
            "completed": True,
            "score": correct_count,
            "rank": user_entry["rank"],
            "elapsed_seconds": elapsed,
            "leaderboard": leaderboard,
            "reward": _reward_public(reward),
            "reward_available_on": _tomorrow_str(),
            "result_id": saved["id"],
        })
    return response


@app.post("/api/tests/claim")
def claim_daily_test(request: DailyTestClaimRequest):
    try:
        data = store.claim_test_reward(request.account_id, request.result_id, _today_str())
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error))
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))
    reward = data["reward"]
    meta = farm_catalog.RESOURCE_META
    data["reward_items"] = [
        {
            "key": key, "amount": int(amount),
            "name": meta.get(key, {}).get("name", key),
            "emoji": meta.get(key, {}).get("emoji", "🎁"),
        }
        for key, amount in reward["resources"].items()
    ]
    data["result"] = _present_test(data["result"], _today_str())
    return data


# ---------------- 記録 ----------------
@app.get("/api/progress")
def get_progress(account_id: Optional[int] = Query(None)):
    if account_id is not None:
        return store.account_progress(account_id)
    return store.summary()


@app.delete("/api/progress")
def clear_progress(account_id: Optional[int] = Query(None)):
    store.clear(account_id)
    return {"ok": True}


# ---------------- 農場ゲーム ----------------
@app.get("/api/farm")
def get_farm(account_id: int):
    return _farm_action(store.get_farm, account_id)


@app.post("/api/farm/plant")
def farm_plant(request: FarmPlantRequest):
    return _farm_action(store.plant, request.account_id, request.plot, request.crop)


@app.post("/api/farm/harvest")
def farm_harvest(request: FarmHarvestRequest):
    return _farm_action(store.harvest, request.account_id, request.plot)


@app.post("/api/farm/buy-animal")
def farm_buy_animal(request: FarmAnimalBuyRequest):
    return _farm_action(store.buy_animal, request.account_id, request.animal)


@app.post("/api/farm/collect-animal")
def farm_collect_animal(request: FarmCollectRequest):
    return _farm_action(store.collect_animal, request.account_id, request.animal_id)


@app.post("/api/farm/feed-animal")
def farm_feed_animal(request: FarmFeedAnimalRequest):
    return _farm_action(store.feed_animal, request.account_id, request.animal_id, request.resource, request.amount)


@app.post("/api/farm/buy-building")
def farm_buy_building(request: FarmBuildingRequest):
    return _farm_action(store.buy_building, request.account_id, request.building)


@app.post("/api/farm/gather")
def farm_gather(request: FarmGatherRequest):
    return _farm_action(store.gather, request.account_id, request.spot)


@app.post("/api/farm/fish")
def farm_fish(request: FarmFishRequest):
    return _farm_action(store.fishing, request.account_id, request.spot, request.on_boat)


@app.post("/api/farm/expand")
def farm_expand(request: FarmAccountRequest):
    return _farm_action(store.expand_farm, request.account_id)


@app.post("/api/farm/hire-worker")
def farm_hire_worker(request: FarmHireWorkerRequest):
    return _farm_action(store.hire_worker, request.account_id, request.worker_key)


@app.post("/api/farm/collect-worker")
def farm_collect_worker(request: FarmCollectWorkerRequest):
    return _farm_action(store.collect_worker, request.account_id, request.worker_key)


@app.post("/api/farm/cook")
def farm_cook(request: FarmCookRequest):
    return _farm_action(store.cook, request.account_id, request.dish, request.amount)


@app.post("/api/farm/gift-worker")
def farm_gift_worker(request: FarmGiftRequest):
    return _farm_action(store.gift_worker, request.account_id, request.worker_key, request.resource, request.amount)


@app.post("/api/farm/gift-animal")
def farm_gift_animal(request: FarmGiftAnimalRequest):
    return _farm_action(store.gift_animal, request.account_id, request.animal_id, request.resource, request.amount)


@app.post("/api/farm/gift-visitor")
def farm_gift_visitor(request: FarmGiftVisitorRequest):
    return _farm_action(store.gift_visitor, request.account_id, request.visitor_id, request.resource, request.amount)


@app.post("/api/farm/invite-visitor")
def farm_invite_visitor(request: FarmInviteVisitorRequest):
    return _farm_action(store.invite_visitor, request.account_id, request.visitor_id)


@app.post("/api/farm/convert-feed")
def farm_convert_feed(request: FarmConvertFeedRequest):
    return _farm_action(store.convert_to_feed, request.account_id, request.resource, request.amount)


@app.post("/api/farm/eat")
def farm_eat(request: FarmEatRequest):
    return _farm_action(store.eat, request.account_id, request.resource, request.amount)


@app.post("/api/farm/shop/buy")
def farm_shop_buy(request: FarmShopBuyRequest):
    return _farm_action(store.buy_shop_resource, request.account_id, request.resource, request.amount)


@app.post("/api/farm/buy-tool")
def farm_buy_tool(request: FarmBuyToolRequest):
    return _farm_action(store.buy_tool, request.account_id, request.tool)


@app.post("/api/farm/develop-tool")
def farm_develop_tool(request: FarmBuyToolRequest):
    return _farm_action(store.develop_tool, request.account_id, request.tool)


@app.post("/api/farm/tool-action")
def farm_tool_action(request: FarmToolActionRequest):
    return _farm_action(store.use_tool_action, request.account_id, request.action, request.plot)


app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8001)

@app.post("/api/farm/city/unlock-area")
def city_unlock_area(request: CityUnlockAreaRequest):
    try:
        return store.unlock_city_area(request.account_id, request.area_key)
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error))
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@app.post("/api/farm/city/build")
def city_build(request: CityBuildRequest):
    try:
        return store.build_parcel_building(request.account_id, request.parcel_id, request.building_key)
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error))
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@app.post("/api/farm/city/demolish")
def city_demolish(request: CityDemolishRequest):
    try:
        return store.demolish_parcel_building(request.account_id, request.parcel_id)
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error))
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))
