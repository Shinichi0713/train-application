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

import threading
import uuid
from collections import OrderedDict
from typing import Dict, Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .config import DB_PATH, STATIC_DIR
from .generator.base import answers_match
from .generator.registry import config, generate_quiz
from .models import (
    AccountAgeRequest, AccountCreate, AnswerRequest, DeleteAccountRequest, FarmAccountRequest, FarmAnimalBuyRequest,
    FarmBuildingRequest, FarmBuyToolRequest, FarmCollectRequest, FarmCollectWorkerRequest, FarmConvertFeedRequest,
    FarmCookRequest, FarmEatRequest, FarmFeedAnimalRequest, FarmFishRequest, FarmGatherRequest,
    FarmGiftAnimalRequest, FarmGiftRequest, FarmGiftVisitorRequest, FarmHarvestRequest,
    FarmHireWorkerRequest, FarmInviteVisitorRequest, FarmPlantRequest, FarmShopBuyRequest,
    FarmToolActionRequest, LoginRequest, MissionClaimRequest, QuizRequest,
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
    questions = generate_quiz(
        subject=request.subject,
        grade=request.grade,
        topics=topics,
        count=request.count,
        difficulty=request.difficulty,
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
    }
    return {
        "quiz_id": _save_quiz(payload),
        "grade": request.grade,
        "subject": request.subject,
        "total": len(questions),
        "questions": [q.public() for q in questions],
        "adaptive": bool(request.adaptive),
        "challenge": _challenge_for(account, request.grade),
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
