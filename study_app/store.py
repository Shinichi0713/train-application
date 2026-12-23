"""学習記録・アカウント・ポイントのローカル保存（SQLite）。

外部への送信は行わない。PIN は salt 付き PBKDF2 でハッシュ保存する。
"""
from __future__ import annotations

import hashlib
import hmac
import json
import random
import secrets
import sqlite3
import threading
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from . import farm as farm_catalog


def _hash_pin(pin: str):
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", pin.encode("utf-8"), bytes.fromhex(salt), 100_000).hex()
    return salt, digest


def _pin_matches(pin: str, salt: Optional[str], digest: Optional[str]) -> bool:
    if not salt or not digest:
        return False
    candidate = hashlib.pbkdf2_hmac("sha256", pin.encode("utf-8"), bytes.fromhex(salt), 100_000).hex()
    return hmac.compare_digest(candidate, digest)


def level_title(level: int) -> str:
    if level < 3:
        return "ひよこ"
    if level < 6:
        return "うさぎ"
    if level < 11:
        return "きつね"
    return "ライオン"


class ProgressStore:
    def __init__(self, path):
        self.path = str(path)
        self.lock = threading.Lock()
        with self._connect() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS answers (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL DEFAULT (datetime('now','localtime')),
                    subject TEXT NOT NULL,
                    grade INTEGER NOT NULL,
                    topic TEXT NOT NULL,
                    prompt TEXT NOT NULL,
                    correct INTEGER NOT NULL,
                    given_answer TEXT NOT NULL,
                    correct_answer TEXT NOT NULL
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS accounts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    nickname TEXT NOT NULL UNIQUE,
                    pin_salt TEXT,
                    pin_hash TEXT,
                    total_points INTEGER NOT NULL DEFAULT 0,
                    streak INTEGER NOT NULL DEFAULT 0,
                    best_streak INTEGER NOT NULL DEFAULT 0,
                    age INTEGER,
                    last_login TEXT,
                    created_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS point_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    account_id INTEGER NOT NULL,
                    created_at TEXT NOT NULL DEFAULT (datetime('now','localtime')),
                    reason TEXT NOT NULL,
                    amount INTEGER NOT NULL
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS farm_state (
                    account_id INTEGER PRIMARY KEY,
                    exp INTEGER NOT NULL DEFAULT 0,
                    unlocked_plots INTEGER NOT NULL DEFAULT 9,
                    hunger INTEGER NOT NULL DEFAULT 0,
                    hunger_updated_at TEXT,
                    visitor_checked_on TEXT,
                    created_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS farm_plots (
                    account_id INTEGER NOT NULL,
                    plot_index INTEGER NOT NULL,
                    crop TEXT,
                    planted_at TEXT,
                    PRIMARY KEY (account_id, plot_index)
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS farm_animals (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    account_id INTEGER NOT NULL,
                    animal TEXT NOT NULL,
                    ready_at TEXT NOT NULL,
                    nickname TEXT,
                    personality TEXT,
                    bond INTEGER NOT NULL DEFAULT 0,
                    last_event TEXT,
                    fullness INTEGER NOT NULL DEFAULT 0
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS farm_buildings (
                    account_id INTEGER NOT NULL,
                    building TEXT NOT NULL,
                    count INTEGER NOT NULL DEFAULT 1,
                    PRIMARY KEY (account_id, building)
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS farm_city_areas (
                    account_id INTEGER NOT NULL,
                    area_key TEXT NOT NULL,
                    unlocked INTEGER NOT NULL DEFAULT 0,
                    unlocked_at TEXT,
                    PRIMARY KEY (account_id, area_key)
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS farm_parcel_buildings (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    account_id INTEGER NOT NULL,
                    parcel_id TEXT NOT NULL,
                    building_key TEXT NOT NULL,
                    built_at TEXT NOT NULL,
                    condition_pct INTEGER NOT NULL DEFAULT 100,
                    active INTEGER NOT NULL DEFAULT 1,
                    UNIQUE(account_id, parcel_id)
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS farm_city_residents (
                    account_id INTEGER NOT NULL,
                    parcel_id TEXT NOT NULL,
                    occupation TEXT NOT NULL,
                    name TEXT NOT NULL,
                    arrived_at TEXT NOT NULL,
                    last_collected_at TEXT,
                    PRIMARY KEY (account_id, parcel_id)
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS farm_inventory (
                    account_id INTEGER NOT NULL,
                    resource TEXT NOT NULL,
                    amount INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (account_id, resource)
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS farm_gathers (
                    account_id INTEGER NOT NULL,
                    spot TEXT NOT NULL,
                    ready_at TEXT NOT NULL,
                    PRIMARY KEY (account_id, spot)
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS farm_fishing (
                    account_id INTEGER NOT NULL,
                    spot TEXT NOT NULL,
                    ready_at TEXT NOT NULL,
                    PRIMARY KEY (account_id, spot)
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS mission_claims (
                    account_id INTEGER NOT NULL,
                    mission_date TEXT NOT NULL,
                    mission_key TEXT NOT NULL,
                    claimed_at TEXT NOT NULL DEFAULT (datetime('now','localtime')),
                    PRIMARY KEY (account_id, mission_date, mission_key)
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS farm_workers (
                    account_id INTEGER NOT NULL,
                    worker_key TEXT NOT NULL,
                    hired INTEGER NOT NULL DEFAULT 0,
                    met_at TEXT NOT NULL DEFAULT (datetime('now','localtime')),
                    hired_at TEXT,
                    ready_at TEXT,
                    bond INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (account_id, worker_key)
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS farm_tools (
                    account_id INTEGER NOT NULL,
                    tool_key TEXT NOT NULL,
                    acquired_at TEXT NOT NULL DEFAULT (datetime('now','localtime')),
                    PRIMARY KEY (account_id, tool_key)
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS farm_skills (
                    account_id INTEGER NOT NULL,
                    subject TEXT NOT NULL,
                    xp INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL DEFAULT (datetime('now','localtime')),
                    PRIMARY KEY (account_id, subject)
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS farm_visitors (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    account_id INTEGER NOT NULL,
                    animal TEXT NOT NULL,
                    nickname TEXT NOT NULL,
                    personality TEXT NOT NULL,
                    favorite TEXT,
                    greeting TEXT,
                    bond INTEGER NOT NULL DEFAULT 0,
                    appeared_on TEXT NOT NULL,
                    last_gift_at TEXT
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS test_results (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    account_id INTEGER NOT NULL,
                    test_date TEXT NOT NULL,
                    grade INTEGER NOT NULL,
                    subject TEXT NOT NULL,
                    score INTEGER NOT NULL,
                    total INTEGER NOT NULL,
                    elapsed_seconds INTEGER NOT NULL DEFAULT 0,
                    rank INTEGER NOT NULL,
                    leaderboard TEXT NOT NULL DEFAULT '[]',
                    reward_points INTEGER NOT NULL DEFAULT 0,
                    reward_resources TEXT NOT NULL DEFAULT '{}',
                    claimed INTEGER NOT NULL DEFAULT 0,
                    claimed_at TEXT,
                    created_at TEXT NOT NULL DEFAULT (datetime('now','localtime')),
                    UNIQUE(account_id, test_date)
                )
            """)

            # 既存DBからの移行
            columns = [row[1] for row in conn.execute("PRAGMA table_info(answers)")]
            if "account_id" not in columns:
                conn.execute("ALTER TABLE answers ADD COLUMN account_id INTEGER")
            account_columns = [row[1] for row in conn.execute("PRAGMA table_info(accounts)")]
            if "wallet" not in account_columns:
                conn.execute("ALTER TABLE accounts ADD COLUMN wallet INTEGER NOT NULL DEFAULT 0")
                conn.execute("UPDATE accounts SET wallet = total_points")
            if "age" not in account_columns:
                conn.execute("ALTER TABLE accounts ADD COLUMN age INTEGER")

            animal_columns = [row[1] for row in conn.execute("PRAGMA table_info(farm_animals)")]
            if "nickname" not in animal_columns:
                conn.execute("ALTER TABLE farm_animals ADD COLUMN nickname TEXT")
                conn.execute("ALTER TABLE farm_animals ADD COLUMN personality TEXT")
                conn.execute("ALTER TABLE farm_animals ADD COLUMN bond INTEGER NOT NULL DEFAULT 0")
                conn.execute("ALTER TABLE farm_animals ADD COLUMN last_event TEXT")
            if "fullness" not in animal_columns:
                conn.execute("ALTER TABLE farm_animals ADD COLUMN fullness INTEGER NOT NULL DEFAULT 0")
            animal_columns = [row[1] for row in conn.execute("PRAGMA table_info(farm_animals)")]
            if "bond_gift_date" not in animal_columns:
                conn.execute("ALTER TABLE farm_animals ADD COLUMN bond_gift_date TEXT")
            if "bond_gift_gain" not in animal_columns:
                conn.execute("ALTER TABLE farm_animals ADD COLUMN bond_gift_gain INTEGER NOT NULL DEFAULT 0")

            visitor_columns = [row[1] for row in conn.execute("PRAGMA table_info(farm_visitors)")]
            if "bond_gift_date" not in visitor_columns:
                conn.execute("ALTER TABLE farm_visitors ADD COLUMN bond_gift_date TEXT")
            if "bond_gift_gain" not in visitor_columns:
                conn.execute("ALTER TABLE farm_visitors ADD COLUMN bond_gift_gain INTEGER NOT NULL DEFAULT 0")

            worker_columns = [row[1] for row in conn.execute("PRAGMA table_info(farm_workers)")]
            if "bond" not in worker_columns:
                conn.execute("ALTER TABLE farm_workers ADD COLUMN bond INTEGER NOT NULL DEFAULT 0")

            farm_state_columns = [row[1] for row in conn.execute("PRAGMA table_info(farm_state)")]
            if "hunger" not in farm_state_columns:
                conn.execute("ALTER TABLE farm_state ADD COLUMN hunger INTEGER NOT NULL DEFAULT 0")
                conn.execute("ALTER TABLE farm_state ADD COLUMN hunger_updated_at TEXT")
            if "visitor_checked_on" not in farm_state_columns:
                conn.execute("ALTER TABLE farm_state ADD COLUMN visitor_checked_on TEXT")
            if "weather_key" not in farm_state_columns:
                conn.execute("ALTER TABLE farm_state ADD COLUMN weather_key TEXT")
            if "weather_date" not in farm_state_columns:
                conn.execute("ALTER TABLE farm_state ADD COLUMN weather_date TEXT")

            # 旧食料(food)を野菜(vegetable)へ移行
            conn.execute(
                "INSERT INTO farm_inventory (account_id, resource, amount) "
                "SELECT account_id, 'vegetable', amount FROM farm_inventory WHERE resource = 'food' "
                "ON CONFLICT(account_id, resource) DO UPDATE SET amount = amount + excluded.amount"
            )
            conn.execute("DELETE FROM farm_inventory WHERE resource = 'food'")

            count = conn.execute("SELECT COUNT(*) FROM accounts").fetchone()[0]
            if count == 0:
                cursor = conn.execute(
                    "INSERT INTO accounts (nickname, pin_salt, pin_hash, wallet) VALUES (?, NULL, NULL, 0)", ("ゲスト",)
                )
                guest_id = cursor.lastrowid
                conn.execute("UPDATE answers SET account_id = ? WHERE account_id IS NULL", (guest_id,))

            # 既存DBの回答履歴からスキル XP を復元（新規レコードは上書きしない）
            conn.execute(
                "INSERT OR IGNORE INTO farm_skills (account_id, subject, xp) "
                "SELECT account_id, "
                "CASE WHEN subject IN ('math', '算数') THEN 'math' "
                "WHEN subject IN ('japanese', '国語') THEN 'japanese' ELSE subject END, "
                "SUM(CASE WHEN correct = 1 THEN ? ELSE ? END) "
                "FROM answers WHERE account_id IS NOT NULL "
                "GROUP BY account_id, "
                "CASE WHEN subject IN ('math', '算数') THEN 'math' "
                "WHEN subject IN ('japanese', '国語') THEN 'japanese' ELSE subject END",
                (farm_catalog.SKILL_XP_PER_CORRECT, farm_catalog.SKILL_XP_PER_WRONG),
            )

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path, check_same_thread=False)

    # ---------------- アカウント ----------------
    def _account_dict(self, row) -> Dict[str, Any]:
        points = row["total_points"]
        level = points // 100 + 1
        return {
            "id": row["id"],
            "nickname": row["nickname"],
            "total_points": points,
            "wallet": row["wallet"] if "wallet" in row.keys() else points,
            "level": level,
            "level_progress": points % 100,
            "level_title": level_title(level),
            "age": row["age"] if "age" in row.keys() else None,
            "streak": row["streak"],
            "best_streak": row["best_streak"],
            "has_pin": bool(row["pin_hash"]),
            "created_at": row["created_at"],
        }

    def list_accounts(self) -> List[Dict[str, Any]]:
        with self.lock, self._connect() as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute("SELECT * FROM accounts ORDER BY id").fetchall()
        return [self._account_dict(row) for row in rows]

    def get_account(self, account_id: int) -> Optional[Dict[str, Any]]:
        with self.lock, self._connect() as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute("SELECT * FROM accounts WHERE id = ?", (account_id,)).fetchone()
        return self._account_dict(row) if row else None

    def create_account(self, nickname: str, pin: Optional[str] = None,
                       age: Optional[int] = None) -> Dict[str, Any]:
        if pin:
            salt, digest = _hash_pin(pin)
        else:
            salt, digest = None, None
        with self.lock, self._connect() as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.execute(
                "INSERT INTO accounts (nickname, pin_salt, pin_hash, wallet, age) VALUES (?, ?, ?, 0, ?)",
                (nickname, salt, digest, age),
            )
            account_id = cursor.lastrowid
            row = conn.execute("SELECT * FROM accounts WHERE id = ?", (account_id,)).fetchone()
        return self._account_dict(row)

    def set_account_age(self, account_id: int, age: Optional[int]) -> Dict[str, Any]:
        with self.lock, self._connect() as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute("SELECT * FROM accounts WHERE id = ?", (account_id,)).fetchone()
            if not row:
                raise LookupError("アカウントが見つかりません")
            conn.execute("UPDATE accounts SET age = ? WHERE id = ?", (age, account_id))
            row = conn.execute("SELECT * FROM accounts WHERE id = ?", (account_id,)).fetchone()
        return self._account_dict(row)

    def set_pin(self, account_id: int, pin: str) -> None:
        salt, digest = _hash_pin(pin)
        with self.lock, self._connect() as conn:
            conn.execute("UPDATE accounts SET pin_salt = ?, pin_hash = ? WHERE id = ?", (salt, digest, account_id))

    def login(self, account_id: int, pin: Optional[str] = None, trusted: bool = False) -> Dict[str, Any]:
        """PIN を確認し、1日1回のログインボーナスを与える。"""
        with self.lock, self._connect() as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute("SELECT * FROM accounts WHERE id = ?", (account_id,)).fetchone()
            if not row:
                raise LookupError("アカウントが見つかりません")
            if row["pin_hash"] and not trusted:
                if pin is None or not _pin_matches(pin, row["pin_salt"], row["pin_hash"]):
                    raise PermissionError("PIN がちがいます")
            today = datetime.now().strftime("%Y-%m-%d")
            if (row["last_login"] or "")[:10] != today:
                conn.execute("UPDATE accounts SET last_login = ? WHERE id = ?", (today, account_id))
                conn.execute(
                    "INSERT INTO point_events (account_id, reason, amount) VALUES (?, 'デイリーボーナス', 5)",
                    (account_id,),
                )
                conn.execute(
                    "UPDATE accounts SET total_points = total_points + 5, wallet = wallet + 5 WHERE id = ?",
                    (account_id,),
                )
            row = conn.execute("SELECT * FROM accounts WHERE id = ?", (account_id,)).fetchone()
        return self._account_dict(row)

    def delete_account(self, account_id: int, pin: Optional[str] = None, trusted: bool = False) -> None:
        with self.lock, self._connect() as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute("SELECT * FROM accounts WHERE id = ?", (account_id,)).fetchone()
            if not row:
                raise LookupError("アカウントが見つかりません")
            if conn.execute("SELECT COUNT(*) FROM accounts").fetchone()[0] <= 1:
                raise ValueError("最後のアカウントは消せません")
            if row["pin_hash"] and not trusted:
                if pin is None or not _pin_matches(pin, row["pin_salt"], row["pin_hash"]):
                    raise PermissionError("PIN がちがいます")
            conn.execute("DELETE FROM answers WHERE account_id = ?", (account_id,))
            conn.execute("DELETE FROM point_events WHERE account_id = ?", (account_id,))
            conn.execute("DELETE FROM farm_plots WHERE account_id = ?", (account_id,))
            conn.execute("DELETE FROM farm_animals WHERE account_id = ?", (account_id,))
            conn.execute("DELETE FROM farm_visitors WHERE account_id = ?", (account_id,))
            conn.execute("DELETE FROM farm_buildings WHERE account_id = ?", (account_id,))
            conn.execute("DELETE FROM farm_inventory WHERE account_id = ?", (account_id,))
            conn.execute("DELETE FROM farm_gathers WHERE account_id = ?", (account_id,))
            conn.execute("DELETE FROM farm_fishing WHERE account_id = ?", (account_id,))
            conn.execute("DELETE FROM mission_claims WHERE account_id = ?", (account_id,))
            conn.execute("DELETE FROM farm_workers WHERE account_id = ?", (account_id,))
            conn.execute("DELETE FROM farm_tools WHERE account_id = ?", (account_id,))
            conn.execute("DELETE FROM farm_skills WHERE account_id = ?", (account_id,))
            conn.execute("DELETE FROM farm_state WHERE account_id = ?", (account_id,))
            conn.execute("DELETE FROM test_results WHERE account_id = ?", (account_id,))
            conn.execute("DELETE FROM accounts WHERE id = ?", (account_id,))

    # ---------------- 記録・ポイント ----------------
    def record(self, subject: str, grade: int, topic: str, prompt: str,
               correct: bool, given: str, correct_answer: str, account_id: int) -> None:
        with self.lock, self._connect() as conn:
            conn.execute(
                "INSERT INTO answers (account_id, subject, grade, topic, prompt, correct, given_answer, correct_answer) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (account_id, subject, grade, topic, prompt, int(correct), str(given), str(correct_answer)),
            )

    def add_points(self, account_id: int, reason: str, amount: int) -> None:
        with self.lock, self._connect() as conn:
            conn.execute(
                "INSERT INTO point_events (account_id, reason, amount) VALUES (?, ?, ?)",
                (account_id, reason, amount),
            )
            conn.execute(
                "UPDATE accounts SET total_points = total_points + ?, wallet = wallet + ? WHERE id = ?",
                (amount, amount, account_id),
            )

    def set_streak(self, account_id: int, streak: int) -> None:
        with self.lock, self._connect() as conn:
            conn.execute(
                "UPDATE accounts SET streak = ?, best_streak = MAX(best_streak, ?) WHERE id = ?",
                (streak, streak, account_id),
            )

    # ---------------- デイリーテスト ----------------
    def _test_result_dict(self, row) -> Dict[str, Any]:
        try:
            leaderboard = json.loads(row["leaderboard"] or "[]")
        except (ValueError, TypeError):
            leaderboard = []
        try:
            resources = json.loads(row["reward_resources"] or "{}")
        except (ValueError, TypeError):
            resources = {}
        return {
            "id": row["id"],
            "account_id": row["account_id"],
            "test_date": row["test_date"],
            "grade": row["grade"],
            "subject": row["subject"],
            "score": row["score"],
            "total": row["total"],
            "elapsed_seconds": row["elapsed_seconds"],
            "rank": row["rank"],
            "leaderboard": leaderboard,
            "reward_points": row["reward_points"],
            "reward_resources": resources,
            "claimed": bool(row["claimed"]),
            "claimed_at": row["claimed_at"],
            "created_at": row["created_at"],
        }

    def get_test_result(self, account_id: int, test_date: str) -> Optional[Dict[str, Any]]:
        with self.lock, self._connect() as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute(
                "SELECT * FROM test_results WHERE account_id = ? AND test_date = ?",
                (account_id, test_date),
            ).fetchone()
        return self._test_result_dict(row) if row else None

    def save_test_result(self, account_id: int, test_date: str, grade: int, subject: str,
                         score: int, total: int, elapsed_seconds: int, rank: int,
                         leaderboard: List[dict], reward_points: int,
                         reward_resources: Dict[str, int]) -> Dict[str, Any]:
        with self.lock, self._connect() as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.execute(
                "INSERT INTO test_results (account_id, test_date, grade, subject, score, total, "
                "elapsed_seconds, rank, leaderboard, reward_points, reward_resources) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    account_id, test_date, grade, subject, score, total, elapsed_seconds, rank,
                    json.dumps(leaderboard, ensure_ascii=False), reward_points,
                    json.dumps(reward_resources, ensure_ascii=False),
                ),
            )
            row = conn.execute("SELECT * FROM test_results WHERE id = ?", (cursor.lastrowid,)).fetchone()
        return self._test_result_dict(row)

    def test_context(self, account_id: int, today: str) -> Dict[str, Any]:
        with self.lock, self._connect() as conn:
            conn.row_factory = sqlite3.Row
            today_row = conn.execute(
                "SELECT * FROM test_results WHERE account_id = ? AND test_date = ?",
                (account_id, today),
            ).fetchone()
            pending_rows = conn.execute(
                "SELECT * FROM test_results WHERE account_id = ? AND test_date < ? AND claimed = 0 "
                "ORDER BY test_date DESC",
                (account_id, today),
            ).fetchall()
            history_rows = conn.execute(
                "SELECT * FROM test_results WHERE account_id = ? AND test_date < ? AND claimed = 1 "
                "ORDER BY test_date DESC LIMIT 10",
                (account_id, today),
            ).fetchall()
        return {
            "today": self._test_result_dict(today_row) if today_row else None,
            "pending": [self._test_result_dict(row) for row in pending_rows],
            "history": [self._test_result_dict(row) for row in history_rows],
        }

    def claim_test_reward(self, account_id: int, result_id: int, today: str) -> Dict[str, Any]:
        with self.lock, self._connect() as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute(
                "SELECT * FROM test_results WHERE id = ? AND account_id = ?",
                (result_id, account_id),
            ).fetchone()
            if not row:
                raise LookupError("テスト結果が見つかりません")
            if (row["test_date"] or "") >= today:
                raise ValueError("テストの報酬は 翌日から 受け取れます")
            if row["claimed"]:
                raise ValueError("このテスト報酬は もう受け取りました")
            points = int(row["reward_points"] or 0)
            try:
                resources = json.loads(row["reward_resources"] or "{}")
            except (ValueError, TypeError):
                resources = {}
            if points:
                conn.execute(
                    "INSERT INTO point_events (account_id, reason, amount) VALUES (?, 'デイリーテスト報酬', ?)",
                    (account_id, points),
                )
                conn.execute(
                    "UPDATE accounts SET total_points = total_points + ?, wallet = wallet + ? WHERE id = ?",
                    (points, points, account_id),
                )
            for resource, amount in resources.items():
                amount = int(amount or 0)
                if amount:
                    self._add_resource(conn, account_id, resource, amount)
            conn.execute(
                "UPDATE test_results SET claimed = 1, claimed_at = ? WHERE id = ?",
                (datetime.now().isoformat(timespec="seconds"), result_id),
            )
            account_row = conn.execute("SELECT * FROM accounts WHERE id = ?", (account_id,)).fetchone()
            inventory = self._inventory(conn, account_id)
            row = conn.execute("SELECT * FROM test_results WHERE id = ?", (result_id,)).fetchone()
        return {
            "account": self._account_dict(account_row),
            "inventory": inventory,
            "result": self._test_result_dict(row),
            "reward": {"points": points, "resources": resources},
        }

    def summary(self, account_id: Optional[int] = None, limit: int = 8) -> Dict[str, Any]:
        where = " WHERE account_id = ?" if account_id is not None else ""
        params = (account_id,) if account_id is not None else ()
        with self.lock, self._connect() as conn:
            total, ok = conn.execute(
                f"SELECT COUNT(*), COALESCE(SUM(correct), 0) FROM answers{where}", params
            ).fetchone()
            by_subject = [
                {"subject": row[0], "total": row[1], "correct": row[2]}
                for row in conn.execute(
                    f"SELECT subject, COUNT(*), SUM(correct) FROM answers{where} GROUP BY subject ORDER BY subject",
                    params,
                )
            ]
            weak = [
                {"topic": row[0], "total": row[1], "correct": row[2]}
                for row in conn.execute(
                    f"SELECT topic, COUNT(*), SUM(correct) FROM answers{where} GROUP BY topic "
                    "ORDER BY (1.0 * SUM(correct) / COUNT(*)) ASC, COUNT(*) DESC LIMIT 5",
                    params,
                )
            ]
            conditions = ["correct = 0"]
            wrong_params: List[Any] = []
            if account_id is not None:
                conditions.insert(0, "account_id = ?")
                wrong_params.append(account_id)
            wrong_params.append(limit)
            recent_wrong = [
                {"subject": row[0], "prompt": row[1], "given": row[2], "correct_answer": row[3],
                 "created_at": row[4]}
                for row in conn.execute(
                    "SELECT subject, prompt, given_answer, correct_answer, created_at FROM answers "
                    f"WHERE {' AND '.join(conditions)} ORDER BY id DESC LIMIT ?",
                    wrong_params,
                )
            ]
        return {
            "total": total,
            "correct": ok,
            "accuracy": round(ok / total * 100, 1) if total else 0.0,
            "by_subject": by_subject,
            "weak_topics": weak,
            "recent_wrong": recent_wrong,
        }

    def account_progress(self, account_id: int) -> Dict[str, Any]:
        account = self.get_account(account_id)
        if not account:
            raise LookupError("アカウントが見つかりません")
        with self.lock, self._connect() as conn:
            breakdown = [
                {"reason": row[0], "amount": row[1]}
                for row in conn.execute(
                    "SELECT reason, SUM(amount) FROM point_events WHERE account_id = ? GROUP BY reason ORDER BY SUM(amount) DESC",
                    (account_id,),
                )
            ]
            events = [
                {"reason": row[0], "amount": row[1], "created_at": row[2]}
                for row in conn.execute(
                    "SELECT reason, amount, created_at FROM point_events WHERE account_id = ? ORDER BY id DESC LIMIT 8",
                    (account_id,),
                )
            ]
        return {
            "account": account,
            "summary": self.summary(account_id),
            "point_breakdown": breakdown,
            "recent_events": events,
        }

    # ---------------- 分析・ミッション ----------------
    def weak_topics(self, account_id: int, subject: Optional[str] = None, grade: Optional[int] = None, limit: int = 5) -> List[Dict[str, Any]]:
        conditions = ["account_id = ?"]
        params: List[Any] = [account_id]
        if subject:
            conditions.append("subject = ?")
            params.append(subject)
        if grade is not None:
            conditions.append("grade = ?")
            params.append(grade)
        params.append(limit)
        with self.lock, self._connect() as conn:
            rows = conn.execute(
                f"SELECT topic, subject, grade, COUNT(*) AS total, SUM(correct) AS correct "
                f"FROM answers WHERE {' AND '.join(conditions)} "
                "GROUP BY topic, subject, grade "
                "HAVING COUNT(*) >= 1 "
                "ORDER BY (1.0 * SUM(correct) / COUNT(*)) ASC, COUNT(*) DESC LIMIT ?",
                params,
            ).fetchall()
        items = []
        for topic, subj, grd, total, correct in rows:
            accuracy = round(correct / total * 100, 1) if total else 0.0
            items.append({
                "topic": topic, "subject": subj, "grade": grd,
                "total": total, "correct": correct, "accuracy": accuracy,
            })
        return items

    def learning_stage(self, account_id: int, subject: str, grade: int) -> Dict[str, Any]:
        """同じ学年・教科の中で、成績に合わせた学習段階を返す。"""
        with self.lock, self._connect() as conn:
            total, correct = conn.execute(
                "SELECT COUNT(*), COALESCE(SUM(correct), 0) FROM answers "
                "WHERE account_id = ? AND subject = ? AND grade = ?",
                (account_id, subject, grade),
            ).fetchone()
        total = int(total or 0)
        correct = int(correct or 0)
        accuracy = round(correct / total * 100, 1) if total else 0.0

        # 成績で自動ステージアップ（同じ学年の中で易しい→むずかしい）
        if total < 10 or accuracy < 60:
            stage = 1
            label = "はじめコース"
            difficulty = "easy"
            next_label = "れんしゅうコース"
            next_need = "10問うけて、せいかい 60% 以上" if total < 10 else "せいかい 60% 以上"
        elif total < 30 or accuracy < 80:
            stage = 2
            label = "れんしゅうコース"
            difficulty = "normal"
            next_label = "チャレンジコース"
            next_need = "30問うけて、せいかい 80% 以上" if total < 30 else "せいかい 80% 以上"
        else:
            stage = 3
            label = "チャレンジコース"
            difficulty = "hard"
            next_label = None
            next_need = None

        return {
            "stage": stage,
            "label": label,
            "difficulty": difficulty,
            "subject": subject,
            "grade": grade,
            "total": total,
            "correct": correct,
            "accuracy": accuracy,
            "next_label": next_label,
            "next_need": next_need,
        }

    def analysis(self, account_id: int) -> Dict[str, Any]:
        account = self.get_account(account_id)
        if not account:
            raise LookupError("アカウントが見つかりません")
        summary = self.summary(account_id)
        weak = self.weak_topics(account_id, limit=5)
        today = datetime.now().strftime("%Y-%m-%d")
        with self.lock, self._connect() as conn:
            today_total, today_correct = conn.execute(
                "SELECT COUNT(*), COALESCE(SUM(correct),0) FROM answers WHERE account_id = ? AND date(created_at)=date(?)",
                (account_id, today),
            ).fetchone()
            by_topic = [
                {"topic": row[0], "subject": row[1], "total": row[2], "correct": row[3],
                 "accuracy": round(row[3] / row[2] * 100, 1) if row[2] else 0.0}
                for row in conn.execute(
                    "SELECT topic, subject, COUNT(*), SUM(correct) FROM answers WHERE account_id = ? "
                    "GROUP BY topic, subject ORDER BY (1.0*SUM(correct)/COUNT(*)) ASC, COUNT(*) DESC LIMIT 8",
                    (account_id,),
                ).fetchall()
            ]
        missions = self._missions_status(account_id, today, today_total, today_correct)
        return {
            "account": account,
            "summary": summary,
            "weak_topics": weak,
            "topic_accuracy": by_topic,
            "today": {"answered": today_total, "correct": today_correct},
            "missions": missions,
            "recommended_mode": "adaptive" if weak else "normal",
        }

    def _mission_templates(self) -> List[Dict[str, Any]]:
        return [
            {"key": "daily_answer_5", "title": "5問チャレンジ", "description": "きょう 5問 とこう",
             "type": "answered", "goal": 5, "reward_points": 20, "reward_resources": {"vegetable": 3}},
            {"key": "daily_correct_3", "title": "3問せいかい", "description": "きょう 3問 せいかいしよう",
             "type": "correct", "goal": 3, "reward_points": 15, "reward_resources": {"wood": 2}},
            {"key": "daily_answer_10", "title": "10問マスター", "description": "きょう 10問 といて 牧場を応援",
             "type": "answered", "goal": 10, "reward_points": 30, "reward_resources": {"stone": 2, "fruit": 2}},
        ]

    def _missions_status(self, account_id: int, today: str, today_total: int, today_correct: int) -> List[Dict[str, Any]]:
        with self.lock, self._connect() as conn:
            claimed = {
                row[0]
                for row in conn.execute(
                    "SELECT mission_key FROM mission_claims WHERE account_id = ? AND mission_date = ?",
                    (account_id, today),
                ).fetchall()
            }
        missions = []
        for tpl in self._mission_templates():
            progress = today_correct if tpl["type"] == "correct" else today_total
            done = progress >= tpl["goal"]
            missions.append({
                **tpl,
                "progress": min(progress, tpl["goal"]),
                "done": done,
                "claimed": tpl["key"] in claimed,
            })
        return missions

    def claim_mission(self, account_id: int, mission_key: str) -> Dict[str, Any]:
        account = self.get_account(account_id)
        if not account:
            raise LookupError("アカウントが見つかりません")
        today = datetime.now().strftime("%Y-%m-%d")
        with self.lock, self._connect() as conn:
            today_total, today_correct = conn.execute(
                "SELECT COUNT(*), COALESCE(SUM(correct),0) FROM answers WHERE account_id = ? AND date(created_at)=date(?)",
                (account_id, today),
            ).fetchone()
        missions = self._missions_status(account_id, today, today_total, today_correct)
        mission = next((m for m in missions if m["key"] == mission_key), None)
        if not mission:
            raise ValueError("ミッションが見つかりません")
        if not mission["done"]:
            raise ValueError("まだ ミッション達成していません")
        if mission["claimed"]:
            raise ValueError("このミッションは もう受け取りました")

        with self.lock, self._connect() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO mission_claims (account_id, mission_date, mission_key) VALUES (?, ?, ?)",
                (account_id, today, mission_key),
            )
            inserted = conn.execute(
                "SELECT changes()"
            ).fetchone()[0]
            for resource, amount in mission.get("reward_resources", {}).items():
                self._add_resource(conn, account_id, resource, amount)
        if not inserted:
            # already claimed in race; treat as already claimed
            raise ValueError("このミッションは もう受け取りました")
        self.add_points(account_id, f"ミッション:{mission['title']}", mission["reward_points"])
        return self.analysis(account_id)

    def check_worker_encounters(self, account_id: int, correct: bool, streak: int) -> List[Dict[str, Any]]:
        with self.lock, self._connect() as conn:
            met_keys = {
                row[0] for row in conn.execute(
                    "SELECT worker_key FROM farm_workers WHERE account_id = ?", (account_id,)
                ).fetchall()
            }
            total_answered, total_correct = conn.execute(
                "SELECT COUNT(*), COALESCE(SUM(correct),0) FROM answers WHERE account_id = ?",
                (account_id,),
            ).fetchone()

        newly_met = []
        rng = random.Random()
        for key, worker in farm_catalog.WORKER_CANDIDATES.items():
            if key in met_keys:
                continue
            encounter = worker.get("encounter", {})
            etype = encounter.get("type")
            matched = False
            if etype == "correct_streak" and correct and streak >= encounter.get("value", 999):
                matched = True
            elif etype == "total_correct" and total_correct >= encounter.get("value", 999999):
                matched = True
            elif etype == "total_answered" and total_answered >= encounter.get("value", 999999):
                matched = True
            elif etype == "random_correct" and correct and rng.random() < encounter.get("chance", 0):
                matched = True
            if not matched:
                continue
            with self.lock, self._connect() as conn:
                conn.execute(
                    "INSERT OR IGNORE INTO farm_workers (account_id, worker_key, hired, met_at) VALUES (?, ?, 0, datetime('now','localtime'))",
                    (account_id, key),
                )
                inserted = conn.execute("SELECT changes()").fetchone()[0]
            if inserted:
                newly_met.append({
                    "worker_key": key,
                    "name": worker["name"],
                    "emoji": worker["emoji"],
                    "role": worker["role"],
                    "description": worker["description"],
                    "message": encounter.get("text", f"{worker['name']} と出会った！"),
                })
        return newly_met

    # ---------------- 農場ゲーム ----------------
    def _ensure_farm_state(self, conn, account_id: int) -> None:
        conn.execute("INSERT OR IGNORE INTO farm_state (account_id) VALUES (?)", (account_id,))

    def _spend(self, conn, account_id: int, cost: int) -> None:
        row = conn.execute("SELECT wallet FROM accounts WHERE id = ?", (account_id,)).fetchone()
        if not row:
            raise LookupError("アカウントが見つかりません")
        if row["wallet"] < cost:
            raise ValueError(f"ポイントが 足りません（必要: {cost} pt）")
        conn.execute("UPDATE accounts SET wallet = wallet - ? WHERE id = ?", (cost, account_id))

    def _spend_cost(self, conn, account_id: int, cost: Any) -> None:
        """ポイント+資材の複合コスト、または従来のポイントコストを支払う。"""
        if isinstance(cost, dict):
            points = int(cost.get("points", 0))
            resources = {k: int(v) for k, v in cost.items() if k != "points" and int(v) > 0}
            if points:
                self._spend(conn, account_id, points)
            if resources:
                inv = self._inventory(conn, account_id)
                for resource, amount in resources.items():
                    if inv.get(resource, 0) < amount:
                        name = farm_catalog.RESOURCE_META.get(resource, {}).get("name", resource)
                        raise ValueError(f"{name} が 足りません（必要: {amount}）")
                for resource, amount in resources.items():
                    self._add_resource(conn, account_id, resource, -amount)
            return
        self._spend(conn, account_id, int(cost))

    def _add_resource(self, conn, account_id: int, resource: str, amount: int) -> None:
        conn.execute(
            "INSERT INTO farm_inventory (account_id, resource, amount) VALUES (?, ?, ?) "
            "ON CONFLICT(account_id, resource) DO UPDATE SET amount = amount + excluded.amount",
            (account_id, resource, amount),
        )

    def _inventory(self, conn, account_id: int) -> Dict[str, int]:
        rows = conn.execute(
            "SELECT resource, amount FROM farm_inventory WHERE account_id = ?", (account_id,)
        ).fetchall()
        inv = {key: 0 for key in farm_catalog.RESOURCE_META}
        for row in rows:
            inv[row["resource"]] = row["amount"]
        return inv

    def _skill_xp(self, conn, account_id: int) -> Dict[str, int]:
        """スキル行を確保して、教科ごとの XP を返す（ロック取得済みのconn用）。"""
        for subject in farm_catalog.SKILLS:
            conn.execute(
                "INSERT OR IGNORE INTO farm_skills (account_id, subject, xp) VALUES (?, ?, 0)",
                (account_id, subject),
            )
        rows = conn.execute(
            "SELECT subject, xp FROM farm_skills WHERE account_id = ?", (account_id,)
        ).fetchall()
        return {row[0]: int(row[1] or 0) for row in rows}

    def _skill_info(self, conn, account_id: int) -> Dict[str, Any]:
        xps = self._skill_xp(conn, account_id)
        skills: Dict[str, Any] = {}
        for key, meta in farm_catalog.SKILLS.items():
            xp = xps.get(key, 0)
            level = farm_catalog.skill_level(xp)
            maxed = level >= farm_catalog.MAX_SKILL_LEVEL
            skills[key] = {
                "key": key, "name": meta["name"], "emoji": meta["emoji"],
                "description": meta["description"],
                "xp": xp, "level": level, "title": farm_catalog.skill_title(key, level),
                "level_progress": xp % farm_catalog.SKILL_XP_PER_LEVEL,
                "xp_per_level": farm_catalog.SKILL_XP_PER_LEVEL,
                "xp_to_next": 0 if maxed else farm_catalog.SKILL_XP_PER_LEVEL - xp % farm_catalog.SKILL_XP_PER_LEVEL,
                "next_level": None if maxed else level + 1,
                "max_level": farm_catalog.MAX_SKILL_LEVEL,
            }
        return skills

    def _grant_skill_xp(self, conn, account_id: int, skill_key: str, amount: int) -> Optional[Dict[str, Any]]:
        """ロック取得済みの conn にスキル XP を加算する（料理の効果用）。"""
        if skill_key not in farm_catalog.SKILLS or amount <= 0:
            return None
        xps = self._skill_xp(conn, account_id)
        before_xp = xps.get(skill_key, 0)
        before_level = farm_catalog.skill_level(before_xp)
        after_xp = before_xp + amount
        conn.execute(
            "UPDATE farm_skills SET xp = ?, updated_at = datetime('now','localtime') "
            "WHERE account_id = ? AND subject = ?",
            (after_xp, account_id, skill_key),
        )
        after_level = farm_catalog.skill_level(after_xp)
        meta = farm_catalog.SKILLS[skill_key]
        return {
            "subject": skill_key, "name": meta["name"], "emoji": meta["emoji"],
            "gained": amount, "before_level": before_level, "after_level": after_level,
            "leveled_up": after_level > before_level,
            "title": farm_catalog.skill_title(skill_key, after_level),
        }

    def get_skills(self, account_id: int) -> Dict[str, Any]:
        with self.lock, self._connect() as conn:
            return self._skill_info(conn, account_id)

    def add_skill_xp(self, account_id: int, subject: str, correct: bool = True) -> Optional[Dict[str, Any]]:
        """回答結果に応じてスキル XP を加算し、レベルアップ情報も返す。"""
        skill_key = farm_catalog.skill_key_for_subject(subject)
        if not skill_key:
            return None
        amount = (farm_catalog.SKILL_XP_PER_CORRECT if correct
                  else farm_catalog.SKILL_XP_PER_WRONG)
        with self.lock, self._connect() as conn:
            xps = self._skill_xp(conn, account_id)
            before_xp = xps.get(skill_key, 0)
            before_level = farm_catalog.skill_level(before_xp)
            after_xp = before_xp + amount
            conn.execute(
                "UPDATE farm_skills SET xp = ?, updated_at = datetime('now','localtime') "
                "WHERE account_id = ? AND subject = ?",
                (after_xp, account_id, skill_key),
            )
        after_level = farm_catalog.skill_level(after_xp)
        meta = farm_catalog.SKILLS[skill_key]
        return {
            "subject": skill_key, "name": meta["name"], "emoji": meta["emoji"],
            "gained": amount, "before_xp": before_xp, "after_xp": after_xp,
            "before_level": before_level, "after_level": after_level,
            "leveled_up": after_level > before_level,
            "title": farm_catalog.skill_title(skill_key, after_level),
        }

    def _weather(self, account_id: int, conn=None) -> Dict[str, Any]:
        """その日の天気を返す。日付が変わったときにランダムで選び直し、その日は保存する。"""
        today = farm_catalog.today_str()
        if conn is None:
            with self._connect() as own:
                own.row_factory = sqlite3.Row
                return self._weather(account_id, own)
        self._ensure_farm_state(conn, account_id)
        row = conn.execute(
            "SELECT weather_key, weather_date FROM farm_state WHERE account_id = ?", (account_id,)
        ).fetchone()
        key = row["weather_key"] if row and row["weather_key"] in farm_catalog.WEATHERS else None
        if not key or (row["weather_date"] or "") != today:
            key = farm_catalog.roll_weather()
            conn.execute(
                "UPDATE farm_state SET weather_key = ?, weather_date = ? WHERE account_id = ?",
                (key, today, account_id),
            )
        info = dict(farm_catalog.WEATHERS[key])
        info["date"] = today
        return info

    def _grow_seconds(self, crop: Dict[str, Any], weather: Dict[str, Any]) -> int:
        """天候を反映した作物の育成時間（雨は早く、雪はゆっくり）。"""
        factor = float(weather.get("grow_factor", 1) or 1)
        return max(1, round(int(crop.get("grow", 1)) * factor))

    def _ensure_visitor(self, conn, account_id: int, weather: Dict[str, Any]) -> None:
        """牧場には 同時に 1頭だけ ひょう客が いる。招待されるまで 帰らない。"""
        today = weather["date"]
        exists = conn.execute(
            "SELECT id FROM farm_visitors WHERE account_id = ? ORDER BY id DESC LIMIT 1", (account_id,)
        ).fetchone()
        if exists:
            conn.execute(
                "UPDATE farm_state SET visitor_checked_on = ? WHERE account_id = ?", (today, account_id)
            )
            return
        state = conn.execute(
            "SELECT visitor_checked_on FROM farm_state WHERE account_id = ?", (account_id,)
        ).fetchone()
        if state and (state["visitor_checked_on"] or "") == today:
            return
        rows = conn.execute(
            "SELECT nickname FROM farm_animals WHERE account_id = ? AND nickname IS NOT NULL "
            "UNION SELECT nickname FROM farm_visitors WHERE account_id = ? AND nickname IS NOT NULL",
            (account_id, account_id),
        ).fetchall()
        existing = {row["nickname"] for row in rows}
        visitor = farm_catalog.roll_visitor(account_id, weather["key"], existing, today)
        conn.execute(
            "INSERT INTO farm_visitors "
            "(account_id, animal, nickname, personality, favorite, greeting, bond, appeared_on, last_gift_at) "
            "VALUES (?, ?, ?, ?, ?, ?, 0, ?, NULL)",
            (account_id, visitor["animal"], visitor["nickname"], visitor["personality"],
             visitor["favorite"], visitor["greeting"], today),
        )
        conn.execute(
            "UPDATE farm_state SET visitor_checked_on = ? WHERE account_id = ?", (today, account_id)
        )

    def _visitor_dict(self, row) -> Dict[str, Any]:
        animal = farm_catalog.ALL_ANIMALS.get(row["animal"], {})
        bond = int(row["bond"] or 0)
        relation = farm_catalog.relationship_info(bond)
        favorite = row["favorite"] if "favorite" in row.keys() and row["favorite"] else animal.get("favorite_gift")
        return {
            "id": row["id"], "key": row["animal"], "is_visitor": True,
            "name": animal.get("name", "どうぶつ"), "emoji": animal.get("emoji", "🐾"),
            "nickname": row["nickname"], "personality": row["personality"],
            "personality_name": farm_catalog.ANIMAL_PERSONALITIES.get(
                row["personality"], farm_catalog.ANIMAL_PERSONALITIES["genki"]
            )["name"],
            "personality_emoji": farm_catalog.ANIMAL_PERSONALITIES.get(
                row["personality"], farm_catalog.ANIMAL_PERSONALITIES["genki"]
            )["emoji"],
            "product": animal.get("product", "たべもの"),
            "product_emoji": animal.get("product_emoji", "✨"),
            "favorite_gift": favorite,
            "greeting": row["greeting"] if "greeting" in row.keys() else "",
            "bond": bond, "bond_max": farm_catalog.BOND_MAX,
            "friendship_title": relation["name"], "relationship_name": relation["name"],
            "friendship_next": 3 if bond < 3 else 6 if bond < 6 else 10 if bond < 10 else None,
            "follow_bond": farm_catalog.FOLLOW_BOND,
            "can_follow": bond >= farm_catalog.FOLLOW_BOND,
            "gift_bond_left": self._bond_gift_left(row),
            "can_invite": bond >= farm_catalog.BOND_MAX,
            "appeared_on": row["appeared_on"], "last_gift_at": row["last_gift_at"],
        }

    def _ensure_city_areas(self, conn, account_id: int) -> None:
        for key, area in farm_catalog.MAP_AREAS.items():
            unlocked = 1 if area.get("unlocked_default") else 0
            conn.execute(
                "INSERT OR IGNORE INTO farm_city_areas (account_id, area_key, unlocked, unlocked_at) VALUES (?, ?, ?, ?)",
                (account_id, key, unlocked, farm_catalog.now_iso() if unlocked else None),
            )

    def _resident_name(self, occupation_key: str, parcel_id: str) -> str:
        occ = farm_catalog.OCCUPATIONS.get(occupation_key, {})
        base = occ.get("name", "??")
        # deterministic-ish flavor name
        names = {
            "farmer": ["???", "??", "??", "??"],
            "woodcutter": ["???", "??", "??", "??"],
            "miner": ["???", "????", "???", "??"],
            "artisan": ["???", "??", "??", "???"],
            "engineer": ["???", "??", "??", "????"],
            "merchant": ["???", "??", "??", "???"],
            "ranger": ["???", "??", "???", "???"],
            "scholar": ["???", "??", "???", "??"],
        }
        pool = names.get(occupation_key, [base])
        idx = sum(ord(c) for c in (parcel_id + occupation_key)) % len(pool)
        return pool[idx]

    def _sync_city_residents(self, conn, account_id: int, placed: List[Dict[str, Any]], metrics: Dict[str, Any]) -> List[Dict[str, Any]]:
        """??????????/???????????????"""
        now = datetime.now()
        rows = conn.execute(
            "SELECT parcel_id, occupation, name, arrived_at, last_collected_at FROM farm_city_residents WHERE account_id = ?",
            (account_id,),
        ).fetchall()
        residents_by_parcel = {row["parcel_id"]: dict(row) for row in rows}
        placed_by_parcel = {p["parcel_id"]: p for p in placed}

        # remove residents whose building is gone
        for pid in list(residents_by_parcel.keys()):
            if pid not in placed_by_parcel:
                conn.execute("DELETE FROM farm_city_residents WHERE account_id = ? AND parcel_id = ?", (account_id, pid))
                del residents_by_parcel[pid]

        existing_occ = [r["occupation"] for r in residents_by_parcel.values()]

        # assign / maybe replace
        for item in placed:
            pid = item["parcel_id"]
            bkey = item["building_key"]
            current = residents_by_parcel.get(pid)
            desired = farm_catalog.choose_resident_for_building(bkey, metrics, [o for o in existing_occ if not (current and o == current["occupation"])])
            if current:
                # if current occupation no longer fits or became unsuitable, move out
                cur_score = farm_catalog.resident_suitability(current["occupation"], metrics)
                fits = bkey in farm_catalog.OCCUPATIONS.get(current["occupation"], {}).get("fits", [])
                pollution = int(metrics.get("pollution", 0))
                food_stock = int(metrics.get("food_stock", 0))
                # ????????????????????????????
                # ?????????????
                force_leave = (not fits) or cur_score < 30 or (pollution <= -6 and cur_score < 45) or (food_stock <= 0 and cur_score < 45)
                if force_leave and (desired != current["occupation"] or cur_score < 30 or not fits):
                    conn.execute("DELETE FROM farm_city_residents WHERE account_id = ? AND parcel_id = ?", (account_id, pid))
                    if current["occupation"] in existing_occ:
                        existing_occ.remove(current["occupation"])
                    del residents_by_parcel[pid]
                    current = None
                else:
                    # keep current
                    continue
            if not current and desired:
                name = self._resident_name(desired, pid)
                now_iso = farm_catalog.now_iso()
                conn.execute(
                    """INSERT OR REPLACE INTO farm_city_residents
                       (account_id, parcel_id, occupation, name, arrived_at, last_collected_at)
                       VALUES (?, ?, ?, ?, ?, ?)""",
                    (account_id, pid, desired, name, now_iso, now_iso),
                )
                residents_by_parcel[pid] = {
                    "parcel_id": pid, "occupation": desired, "name": name,
                    "arrived_at": now_iso, "last_collected_at": now_iso,
                }
                existing_occ.append(desired)

        # production (autonomous collection)
        for pid, res in residents_by_parcel.items():
            occ = farm_catalog.OCCUPATIONS.get(res["occupation"], {})
            produces = occ.get("produces") or {}
            interval = int(occ.get("produce_interval_sec") or 0)
            if not produces or interval <= 0:
                continue
            last_raw = res.get("last_collected_at") or res.get("arrived_at")
            try:
                last = datetime.fromisoformat(str(last_raw))
            except Exception:
                last = now
            elapsed = max(0, (now - last).total_seconds())
            ticks = int(elapsed // interval)
            if ticks <= 0:
                continue
            ticks = min(ticks, 12)  # cap
            for resource, amount in produces.items():
                gain = int(amount) * ticks
                if gain <= 0:
                    continue
                conn.execute(
                    """INSERT INTO farm_inventory (account_id, resource, amount) VALUES (?, ?, ?)
                       ON CONFLICT(account_id, resource) DO UPDATE SET amount = amount + excluded.amount""",
                    (account_id, resource, gain),
                )
            new_last = last + __import__('datetime').timedelta(seconds=ticks * interval)
            conn.execute(
                "UPDATE farm_city_residents SET last_collected_at = ? WHERE account_id = ? AND parcel_id = ?",
                (new_last.isoformat(sep=" ", timespec="seconds"), account_id, pid),
            )
            res["last_collected_at"] = new_last.isoformat(sep=" ", timespec="seconds")

        # return list
        out = []
        for pid, res in residents_by_parcel.items():
            occ = farm_catalog.OCCUPATIONS.get(res["occupation"], {})
            out.append({
                "parcel_id": pid,
                "occupation": res["occupation"],
                "occupation_name": occ.get("name", res["occupation"]),
                "emoji": occ.get("emoji", "??"),
                "name": res.get("name", "??"),
                "arrived_at": res.get("arrived_at"),
                "last_collected_at": res.get("last_collected_at"),
                "desc": occ.get("desc", ""),
                "produces": occ.get("produces") or {},
            })
        conn.commit()
        return out

    def _get_city_state(self, conn, account_id: int) -> Dict[str, Any]:
        self._ensure_city_areas(conn, account_id)
        area_rows = conn.execute(
            "SELECT area_key, unlocked, unlocked_at FROM farm_city_areas WHERE account_id = ?",
            (account_id,),
        ).fetchall()
        area_states = {row["area_key"]: bool(row["unlocked"]) for row in area_rows}
        for key, area in farm_catalog.MAP_AREAS.items():
            if key not in area_states:
                area_states[key] = bool(area.get("unlocked_default"))

        placed_rows = conn.execute(
            "SELECT id, parcel_id, building_key, built_at, condition_pct, active FROM farm_parcel_buildings WHERE account_id = ?",
            (account_id,),
        ).fetchall()
        placed = [dict(row) for row in placed_rows]
        placed_by_parcel = {row["parcel_id"]: row for row in placed}

        farm_state = conn.execute("SELECT * FROM farm_state WHERE account_id = ?", (account_id,)).fetchone()
        inv_rows = conn.execute("SELECT resource, amount FROM farm_inventory WHERE account_id = ?", (account_id,)).fetchall()
        inventory = {row["resource"]: row["amount"] for row in inv_rows}
        base_metrics = farm_catalog.compute_city_metrics(area_states, placed, dict(farm_state) if farm_state else {}, inventory)

        # sync residents based on base metrics, then apply resident effects
        residents = self._sync_city_residents(conn, account_id, placed, base_metrics)
        residents_by_parcel = {r["parcel_id"]: r for r in residents}

        # refresh inventory after resident production
        inv_rows = conn.execute("SELECT resource, amount FROM farm_inventory WHERE account_id = ?", (account_id,)).fetchall()
        inventory = {row["resource"]: row["amount"] for row in inv_rows}
        # recompute metrics with resident effects
        metrics = farm_catalog.compute_city_metrics(area_states, placed, dict(farm_state) if farm_state else {}, inventory)
        # resident contributions
        for r in residents:
            occ = farm_catalog.OCCUPATIONS.get(r["occupation"], {})
            eff = occ.get("effect") or {}
            metrics["food_production"] = metrics.get("food_production", 0) + int(eff.get("food_production", 0))
            metrics["happiness"] = min(100, metrics.get("happiness", 0) + int(eff.get("happiness", 0)) * 2)
            metrics["stability"] = min(100, metrics.get("stability", 0) + int(eff.get("stability", 0)))
            metrics["jobs"] = metrics.get("jobs", 0) + int(eff.get("jobs", 0))
            metrics["clean_score"] = min(100, metrics.get("clean_score", 0) + int(eff.get("clean_score", 0)))
        # recompute derived after resident effects
        food_consumption = max(1, metrics.get("food_consumption", 1))
        metrics["food_self_sufficiency"] = min(100, int(metrics.get("food_production", 0) / food_consumption * 100)) if food_consumption else 100
        metrics["autonomy"] = int((metrics.get("food_self_sufficiency", 0) + metrics.get("happiness", 0) + metrics.get("clean_score", 0) + metrics.get("stability", 0)) / 4)
        autonomy = metrics["autonomy"]
        if autonomy >= 80:
            metrics["village_rank"] = 5
        elif autonomy >= 65:
            metrics["village_rank"] = 4
        elif autonomy >= 50:
            metrics["village_rank"] = 3
        elif autonomy >= 35:
            metrics["village_rank"] = 2
        else:
            metrics["village_rank"] = 1
        metrics["population"] = len(residents)

        parcels = []
        for pid, pdef in farm_catalog.PARCELS.items():
            area_key = pdef["area"]
            unlocked = bool(area_states.get(area_key))
            building = placed_by_parcel.get(pid)
            bdef = farm_catalog.PLACEABLE_BUILDINGS.get(building["building_key"]) if building else None
            prosperity = farm_catalog.parcel_prosperity(pdef, building, metrics["power_ok"], unlocked)
            resident = residents_by_parcel.get(pid)
            parcels.append({
                "id": pid,
                **pdef,
                "unlocked": unlocked,
                "building": ({
                    **building,
                    "name": bdef["name"],
                    "emoji": bdef["emoji"],
                    "category": bdef["category"],
                    "power": bdef.get("power", 0),
                    "pollution": bdef.get("pollution", 0),
                    "happiness": bdef.get("happiness", 0),
                    "description": bdef.get("description", ""),
                } if building and bdef else None),
                "resident": resident,
                "prosperity": prosperity,
            })

        areas = []
        for key, adef in farm_catalog.MAP_AREAS.items():
            area_parcels = [p for p in parcels if p["area"] == key]
            flourishing = sum(1 for p in area_parcels if p["prosperity"]["state"] == "prosperous")
            declining = sum(1 for p in area_parcels if p["prosperity"]["state"] in ("declining", "abandoned"))
            areas.append({
                "key": key,
                **adef,
                "unlocked": bool(area_states.get(key)),
                "parcel_count": len(area_parcels),
                "flourishing_count": flourishing,
                "declining_count": declining,
            })

        buildable = []
        for key, bdef in farm_catalog.PLACEABLE_BUILDINGS.items():
            buildable.append({"key": key, **bdef})

        occupations = []
        for key, occ in farm_catalog.OCCUPATIONS.items():
            occupations.append({
                "key": key,
                "name": occ["name"],
                "emoji": occ["emoji"],
                "desc": occ.get("desc", ""),
                "produces": occ.get("produces") or {},
                "suitability": farm_catalog.resident_suitability(key, metrics),
            })

        return {
            "areas": areas,
            "parcels": parcels,
            "buildable": buildable,
            "metrics": metrics,
            "residents": residents,
            "occupations": occupations,
        }

    def unlock_city_area(self, account_id: int, area_key: str) -> Dict[str, Any]:
        with self.lock, self._connect() as conn:
            conn.row_factory = sqlite3.Row
            self._ensure_city_areas(conn, account_id)
            adef = farm_catalog.MAP_AREAS.get(area_key)
            if not adef:
                raise ValueError("???????????")
            row = conn.execute(
                "SELECT unlocked FROM farm_city_areas WHERE account_id = ? AND area_key = ?",
                (account_id, area_key),
            ).fetchone()
            if row and row["unlocked"]:
                raise ValueError("????????????????")
            # requirements
            req = adef.get("requires") or {}
            if req.get("village_rank"):
                city = self._get_city_state(conn, account_id)
                need = int(req["village_rank"])
                if city["metrics"]["village_rank"] < need:
                    raise ValueError(f"????{need}????????: {city['metrics']['village_rank']}?")
            cost = int(adef.get("unlock_cost", 0))
            if cost > 0:
                self._spend(conn, account_id, cost)
            conn.execute(
                "UPDATE farm_city_areas SET unlocked = 1, unlocked_at = ? WHERE account_id = ? AND area_key = ?",
                (farm_catalog.now_iso(), account_id, area_key),
            )
        data = self.get_farm(account_id)
        data["event"] = {"message": f"{adef['name']} ???????????????????", "kind": "area_unlock"}
        return data

    def build_parcel_building(self, account_id: int, parcel_id: str, building_key: str) -> Dict[str, Any]:
        with self.lock, self._connect() as conn:
            conn.row_factory = sqlite3.Row
            self._ensure_city_areas(conn, account_id)
            parcel = farm_catalog.PARCELS.get(parcel_id)
            if not parcel:
                raise ValueError("??????????")
            bdef = farm_catalog.PLACEABLE_BUILDINGS.get(building_key)
            if not bdef:
                raise ValueError("??????????")
            area_row = conn.execute(
                "SELECT unlocked FROM farm_city_areas WHERE account_id = ? AND area_key = ?",
                (account_id, parcel["area"]),
            ).fetchone()
            if not area_row or not area_row["unlocked"]:
                raise ValueError("????????????????")
            existing = conn.execute(
                "SELECT 1 FROM farm_parcel_buildings WHERE account_id = ? AND parcel_id = ?",
                (account_id, parcel_id),
            ).fetchone()
            if existing:
                raise ValueError("?????????????????????????")
            # terrain requirement
            req_terrain = bdef.get("requires_terrain")
            if req_terrain and parcel.get("terrain") != req_terrain:
                raise ValueError(f"?????{req_terrain}?????????????")
            # tool requirement
            tool = bdef.get("tool")
            if tool:
                has_tool = conn.execute(
                    "SELECT 1 FROM farm_tools WHERE account_id = ? AND tool_key = ?",
                    (account_id, tool),
                ).fetchone()
                if not has_tool:
                    tool_name = farm_catalog.TOOLS.get(tool, {}).get("name", tool)
                    raise ValueError(f"???? {tool_name} ?????????????")
            # cost
            self._spend(conn, account_id, int(bdef.get("cost_points", 0)))
            for res, amount in (bdef.get("cost_resources") or {}).items():
                have = conn.execute(
                    "SELECT amount FROM farm_inventory WHERE account_id = ? AND resource = ?",
                    (account_id, res),
                ).fetchone()
                have_amt = have["amount"] if have else 0
                if have_amt < amount:
                    name = farm_catalog.RESOURCE_META.get(res, {}).get("name", res)
                    raise ValueError(f"{name}???????{amount - have_amt}????")
            for res, amount in (bdef.get("cost_resources") or {}).items():
                conn.execute(
                    "UPDATE farm_inventory SET amount = amount - ? WHERE account_id = ? AND resource = ?",
                    (amount, account_id, res),
                )
            conn.execute(
                "INSERT INTO farm_parcel_buildings (account_id, parcel_id, building_key, built_at) VALUES (?, ?, ?, ?)",
                (account_id, parcel_id, building_key, farm_catalog.now_iso()),
            )
            conn.execute("UPDATE farm_state SET exp = exp + ? WHERE account_id = ?", (25, account_id))
        data = self.get_farm(account_id)
        data["event"] = {"message": f"{parcel['name']} ? {bdef['name']} ?????", "kind": "build"}
        return data

    def demolish_parcel_building(self, account_id: int, parcel_id: str) -> Dict[str, Any]:
        with self.lock, self._connect() as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute(
                "SELECT building_key FROM farm_parcel_buildings WHERE account_id = ? AND parcel_id = ?",
                (account_id, parcel_id),
            ).fetchone()
            if not row:
                raise ValueError("?????????????")
            bdef = farm_catalog.PLACEABLE_BUILDINGS.get(row["building_key"], {})
            conn.execute(
                "DELETE FROM farm_parcel_buildings WHERE account_id = ? AND parcel_id = ?",
                (account_id, parcel_id),
            )
        data = self.get_farm(account_id)
        data["event"] = {"message": f"{farm_catalog.PARCELS.get(parcel_id, {}).get('name', '??')} ? {bdef.get('name','??')} ???????", "kind": "demolish"}
        return data

    def get_farm(self, account_id: int) -> Dict[str, Any]:
        with self.lock, self._connect() as conn:
            conn.row_factory = sqlite3.Row
            self._ensure_farm_state(conn, account_id)
            weather = self._weather(account_id, conn)
            self._ensure_visitor(conn, account_id, weather)
            state = conn.execute("SELECT * FROM farm_state WHERE account_id = ?", (account_id,)).fetchone()
            # 主人公の空腹度を時間経過で更新（さぼると赤字）
            hunger = int(state["hunger"] or 0) if "hunger" in state.keys() else 0
            hunger_updated_at = state["hunger_updated_at"] if "hunger_updated_at" in state.keys() else None
            now_dt = datetime.now()
            if hunger_updated_at:
                try:
                    last_dt = datetime.fromisoformat(hunger_updated_at)
                    elapsed = max(0, int((now_dt - last_dt).total_seconds()))
                except Exception:
                    elapsed = 0
            else:
                elapsed = 0
            ticks = elapsed // farm_catalog.HUNGER_INTERVAL_SECONDS if farm_catalog.HUNGER_INTERVAL_SECONDS else 0
            if ticks > 0:
                old_hunger = hunger
                hunger = min(farm_catalog.HUNGER_MAX, hunger + ticks)
                # 空腹限界を超えて放置した分はポイント減少（赤字要素）
                if old_hunger >= farm_catalog.HUNGER_MAX and hunger >= farm_catalog.HUNGER_MAX:
                    penalty = ticks * farm_catalog.HUNGER_PENALTY_POINTS_PER_TICK
                    conn.execute("UPDATE accounts SET wallet = MAX(0, wallet - ?) WHERE id = ?", (penalty, account_id))
                elif hunger >= farm_catalog.HUNGER_MAX and old_hunger < farm_catalog.HUNGER_MAX:
                    over_ticks = hunger - farm_catalog.HUNGER_MAX + max(0, ticks - (farm_catalog.HUNGER_MAX - old_hunger))
                    # 簡易: 上限到達後の余剰tick分を軽く減点
                    penalty = max(0, over_ticks) * farm_catalog.HUNGER_PENALTY_POINTS_PER_TICK
                    if penalty:
                        conn.execute("UPDATE accounts SET wallet = MAX(0, wallet - ?) WHERE id = ?", (penalty, account_id))
                new_updated_at = (last_dt + timedelta(seconds=ticks * farm_catalog.HUNGER_INTERVAL_SECONDS)).isoformat(timespec="seconds") if hunger_updated_at else now_dt.isoformat(timespec="seconds")
                conn.execute(
                    "UPDATE farm_state SET hunger = ?, hunger_updated_at = ? WHERE account_id = ?",
                    (hunger, new_updated_at, account_id),
                )
                state = conn.execute("SELECT * FROM farm_state WHERE account_id = ?", (account_id,)).fetchone()
            elif not hunger_updated_at:
                conn.execute(
                    "UPDATE farm_state SET hunger_updated_at = ? WHERE account_id = ?",
                    (now_dt.isoformat(timespec="seconds"), account_id),
                )
                state = conn.execute("SELECT * FROM farm_state WHERE account_id = ?", (account_id,)).fetchone()

            plot_rows = {
                row["plot_index"]: row
                for row in conn.execute("SELECT * FROM farm_plots WHERE account_id = ?", (account_id,))
            }
            animal_rows = conn.execute(
                "SELECT * FROM farm_animals WHERE account_id = ? ORDER BY id", (account_id,)
            ).fetchall()
            visitor_rows = conn.execute(
                "SELECT * FROM farm_visitors WHERE account_id = ? AND appeared_on = ? ORDER BY id",
                (account_id, weather["date"]),
            ).fetchall()
            building_rows = conn.execute(
                "SELECT * FROM farm_buildings WHERE account_id = ? ORDER BY building", (account_id,)
            ).fetchall()
            tool_rows = {
                row["tool_key"]: row
                for row in conn.execute("SELECT * FROM farm_tools WHERE account_id = ?", (account_id,))
            }
            gather_rows = {
                row["spot"]: row
                for row in conn.execute("SELECT * FROM farm_gathers WHERE account_id = ?", (account_id,))
            }
            fishing_rows = {
                row["spot"]: row
                for row in conn.execute("SELECT * FROM farm_fishing WHERE account_id = ?", (account_id,))
            }
            worker_rows = {
                row["worker_key"]: row
                for row in conn.execute("SELECT * FROM farm_workers WHERE account_id = ?", (account_id,))
            }
            inventory = self._inventory(conn, account_id)

        unlocked = state["unlocked_plots"]
        plots = []
        for index in range(farm_catalog.MAX_PLOTS):
            if index >= unlocked:
                plots.append({"index": index, "unlocked": False})
                continue
            row = plot_rows.get(index)
            crop_key = row["crop"] if row else None
            if crop_key in farm_catalog.CROPS:
                crop = farm_catalog.CROPS[crop_key]
                info = farm_catalog.growth_info(row["planted_at"], self._grow_seconds(crop, weather))
                plots.append({
                    "index": index, "unlocked": True, "crop": crop_key,
                    "name": crop["name"], "emoji": crop["emoji"],
                    "yield": crop["yield"], "resource": crop["resource"], **info,
                })
            else:
                plots.append({"index": index, "unlocked": True, "crop": None})

        animals = []
        for row in animal_rows:
            animal = farm_catalog.ALL_ANIMALS.get(row["animal"])
            if not animal:
                continue
            personality_key = row["personality"] if "personality" in row.keys() and row["personality"] else "genki"
            personality = farm_catalog.ANIMAL_PERSONALITIES.get(personality_key, farm_catalog.ANIMAL_PERSONALITIES["genki"])
            nickname = row["nickname"] if "nickname" in row.keys() and row["nickname"] else animal["name"]
            bond = row["bond"] if "bond" in row.keys() and row["bond"] is not None else 0
            last_event = row["last_event"] if "last_event" in row.keys() else None
            fullness = self._animal_fullness(row)
            need = int(animal.get("fullness_need", farm_catalog.ANIMAL_PRODUCE_THRESHOLD))
            animals.append({
                "id": row["id"], "key": row["animal"], "name": animal["name"], "emoji": animal["emoji"],
                "product": animal["product"], "product_emoji": animal["product_emoji"],
                "yield": animal["yield"], "resource": animal["resource"],
                "ready": fullness >= need, "remaining": 0,
                "fullness": fullness, "fullness_need": need,
                "nickname": nickname, "personality": personality_key,
                "personality_name": personality["name"], "personality_emoji": personality["emoji"],
                "personality_description": personality["description"],
                "bond": bond, "bond_max": farm_catalog.BOND_MAX,
                "friendship_title": farm_catalog.relationship_title(bond),
                "follow_bond": farm_catalog.FOLLOW_BOND,
                "can_follow": bond >= farm_catalog.FOLLOW_BOND,
                "gift_bond_left": self._bond_gift_left(row),
                "last_event": last_event,
            })

        buildings = []
        for row in building_rows:
            building = farm_catalog.BUILDINGS.get(row["building"])
            if not building:
                continue
            buildings.append({
                "key": row["building"], "name": building["name"], "emoji": building["emoji"],
                "count": row["count"], "description": building["description"],
            })

        tools = []
        for key, tool in farm_catalog.TOOLS.items():
            owned = key in tool_rows
            prereq = tool.get("prereq")
            prereq_met = prereq is None or prereq in tool_rows
            tools.append({
                "key": key, "name": tool["name"], "emoji": tool["emoji"],
                "grade": tool["grade"], "prereq": prereq,
                "prereq_name": farm_catalog.TOOLS.get(prereq, {}).get("name") if prereq else None,
                "cost": tool["cost"], "description": tool["description"],
                "unlocks": tool.get("unlocks", []),
                "unlock_label": tool.get("unlock_label", ""),
                "owned": owned,
                "acquired_at": tool_rows[key]["acquired_at"] if owned else None,
                "prereq_met": prereq_met,
            })

        skills = self._skill_info(conn, account_id)
        fishing_profile = farm_catalog.fishing_profile(
            skills["math"]["level"], skills["japanese"]["level"]
        )
        fishing = []
        for key, spot in farm_catalog.FISHING_SPOTS.items():
            row = fishing_rows.get(key)
            remaining = farm_catalog.remaining_seconds(row["ready_at"]) if row else 0
            fishing.append({
                "key": key, "name": spot["name"], "emoji": spot["emoji"],
                "description": spot["description"], "resource": spot["resource"],
                "base_yield": spot["base_yield"], "interval": spot["interval"],
                "ready": remaining == 0, "remaining": remaining,
            })
        blueprints = []
        for key, blueprint in farm_catalog.TOOL_BLUEPRINTS.items():
            owned = key in tool_rows
            prereq = blueprint.get("prereq")
            prereq_met = prereq is None or prereq in tool_rows
            requirement = blueprint.get("skill_requirement")
            skill_key = requirement["subject"] if requirement else None
            required_level = int(requirement["level"]) if requirement else 0
            skill_met = not requirement or skills[skill_key]["level"] >= required_level
            blueprints.append({
                "key": key, "name": blueprint["name"], "emoji": blueprint["emoji"],
                "grade": blueprint["grade"], "prereq": prereq,
                "prereq_name": farm_catalog.TOOLS.get(prereq, {}).get("name", ""),
                "cost": blueprint["cost"], "description": blueprint["description"],
                "unlocks": blueprint.get("unlocks", []),
                "unlock_label": blueprint.get("unlock_label", ""),
                "owned": owned, "prereq_met": prereq_met,
                "required_skill": skill_key,
                "required_skill_name": skills[skill_key]["name"] if skill_key else None,
                "required_skill_level": required_level,
                "required_skill_title": farm_catalog.skill_title(skill_key, required_level) if skill_key else None,
                "skill_met": skill_met,
            })

        gathers = []
        for key, spot in farm_catalog.GATHER_SPOTS.items():
            row = gather_rows.get(key)
            ready_at = row["ready_at"] if row else farm_catalog.now_iso()
            remaining = farm_catalog.remaining_seconds(ready_at)
            required_tool = spot.get("required_tool")
            tool_owned = required_tool is None or required_tool in tool_rows
            gathers.append({
                "key": key, "name": spot["name"], "emoji": spot["emoji"],
                "resource": spot["resource"], "resource_name": spot["resource_name"],
                "yield": spot["yield"], "interval": spot["interval"],
                "description": spot["description"],
                "ready": remaining == 0 and tool_owned, "remaining": remaining,
                "required_tool": required_tool,
                "required_tool_name": farm_catalog.TOOLS.get(required_tool, {}).get("name") if required_tool else None,
                "locked": not tool_owned,
            })

        workers = []
        for key, worker in farm_catalog.WORKER_CANDIDATES.items():
            row = worker_rows.get(key)
            if not row:
                continue
            hired = bool(row["hired"])
            ready_at = row["ready_at"] if "ready_at" in row.keys() else None
            remaining = farm_catalog.remaining_seconds(ready_at) if hired and ready_at else 0
            bond = int(row["bond"] or 0) if "bond" in row.keys() else 0
            relation = farm_catalog.relationship_info(bond)
            workers.append({
                "key": key,
                "name": worker["name"],
                "emoji": worker["emoji"],
                "role": worker["role"],
                "description": worker["description"],
                "hire_cost": worker["hire_cost"],
                "work_interval": worker["work_interval"],
                "yield": worker["yield"],
                "favorite_foods": worker.get("favorite_foods", []),
                "bond": bond,
                "relationship": relation,
                "relationship_name": relation["name"],
                "yield_bonus": relation["yield_bonus"],
                "interval_cut": relation["interval_cut"],
                "hired": hired,
                "met_at": row["met_at"],
                "hired_at": row["hired_at"] if "hired_at" in row.keys() else None,
                "ready": hired and remaining == 0,
                "remaining": remaining if hired else 0,
            })

        level = farm_catalog.farm_level(state["exp"])
        expansion_cost = (
            farm_catalog.PLOT_EXPANSION_COST * ((unlocked - 9) // 3 + 1)
            if unlocked < farm_catalog.MAX_PLOTS else None
        )
        account = self.get_account(account_id)
        city = self._get_city_state(conn, account_id)
        inventory = self._inventory(conn, account_id)
        return {
            "account": account,
            "farm": {
                "level": level,
                "exp": state["exp"],
                "exp_to_next": 100 - state["exp"] % 100,
                "unlocked_plots": unlocked,
                "max_plots": farm_catalog.MAX_PLOTS,
                "hunger": int(state["hunger"] or 0) if "hunger" in state.keys() else 0,
                "hunger_max": farm_catalog.HUNGER_MAX,
            },
            "inventory": inventory,
            "weather": weather,
            "plots": plots,
            "animals": animals,
            "visitors": [self._visitor_dict(row) for row in visitor_rows],
            "buildings": buildings,
            "tools": tools,
            "blueprints": blueprints,
            "skills": skills,
            "workshop_built": any(row["building"] == "workshop" for row in building_rows),
            "gathers": gathers,
            "fishing": fishing,
            "fishing_profile": fishing_profile,
            "workers": workers,
            "catalog": farm_catalog.catalog(),
            "expansion_cost": expansion_cost,
            "city": city,
        }

    def plant(self, account_id: int, plot: int, crop_key: str) -> Dict[str, Any]:
        with self.lock, self._connect() as conn:
            conn.row_factory = sqlite3.Row
            self._ensure_farm_state(conn, account_id)
            crop = farm_catalog.CROPS.get(crop_key)
            if not crop:
                raise ValueError("そのたねは ありません")
            state = conn.execute("SELECT unlocked_plots FROM farm_state WHERE account_id = ?", (account_id,)).fetchone()
            if plot < 0 or plot >= state["unlocked_plots"]:
                raise ValueError("この畑は まだ ひらいていません")
            current = conn.execute(
                "SELECT crop FROM farm_plots WHERE account_id = ? AND plot_index = ?", (account_id, plot)
            ).fetchone()
            if current and current["crop"]:
                raise ValueError("この畑には もう 植えてあります")
            self._spend(conn, account_id, crop["cost"])
            conn.execute(
                "INSERT OR REPLACE INTO farm_plots (account_id, plot_index, crop, planted_at) VALUES (?, ?, ?, ?)",
                (account_id, plot, crop_key, farm_catalog.now_iso()),
            )
        return self.get_farm(account_id)

    def harvest(self, account_id: int, plot: int) -> Dict[str, Any]:
        with self.lock, self._connect() as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute(
                "SELECT crop, planted_at FROM farm_plots WHERE account_id = ? AND plot_index = ?",
                (account_id, plot),
            ).fetchone()
            if not row or row["crop"] not in farm_catalog.CROPS:
                raise ValueError("この畑には 何も 植えていません")
            crop = farm_catalog.CROPS[row["crop"]]
            info = farm_catalog.growth_info(row["planted_at"], self._grow_seconds(crop, self._weather(account_id, conn)))
            if not info["ready"]:
                raise ValueError(f"まだ 育っていません（あと {info['remaining']} 秒）")
            self._add_resource(conn, account_id, crop["resource"], crop["yield"])
            conn.execute("UPDATE farm_state SET exp = exp + 5 WHERE account_id = ?", (account_id,))
            conn.execute(
                "DELETE FROM farm_plots WHERE account_id = ? AND plot_index = ?", (account_id, plot)
            )
        return self.get_farm(account_id)

    def _animal_fullness(self, row) -> int:
        """満腹度を取得（放置による減衰を反映）。ready_atを最終更新時刻として使う。"""
        base = row["fullness"] if "fullness" in row.keys() and row["fullness"] is not None else 0
        updated_at = row["ready_at"] if "ready_at" in row.keys() else None
        if updated_at:
            try:
                updated = datetime.fromisoformat(updated_at)
                hours = max(0.0, (datetime.now() - updated).total_seconds() / 3600)
                decay = int(hours * farm_catalog.ANIMAL_FULLNESS_DECAY_PER_HOUR)
                base = base - decay
            except Exception:
                pass
        return max(0, min(farm_catalog.ANIMAL_FULLNESS_MAX, int(base)))

    def _bond_gift_left(self, row) -> int:
        """その日に まだ あげられる なかよし度の 残り。"""
        if "bond_gift_date" not in row.keys() or row["bond_gift_date"] != farm_catalog.today_str():
            return farm_catalog.GIFT_BOND_DAILY_CAP
        gained = int(row["bond_gift_gain"] or 0) if "bond_gift_gain" in row.keys() else 0
        return max(0, farm_catalog.GIFT_BOND_DAILY_CAP - gained)

    def buy_animal(self, account_id: int, animal_key: str) -> Dict[str, Any]:
        with self.lock, self._connect() as conn:
            conn.row_factory = sqlite3.Row
            animal = farm_catalog.ANIMALS.get(animal_key)
            if not animal:
                raise ValueError("そのどうぶつは いません")
            if animal.get("encounter_only"):
                raise ValueError("このどうぶつは お店では 買えません。牧場で 出会って 仲良くなろう！")
            self._spend(conn, account_id, animal["cost"])
            now = farm_catalog.now_iso()
            rng = random.Random()
            existing = {
                row["nickname"]
                for row in conn.execute(
                    "SELECT nickname FROM farm_animals WHERE account_id = ? AND nickname IS NOT NULL",
                    (account_id,),
                ).fetchall()
            }
            nickname = farm_catalog.pick_nickname(rng, existing)
            personality = farm_catalog.pick_personality(rng)
            conn.execute(
                "INSERT INTO farm_animals (account_id, animal, ready_at, nickname, personality, bond, last_event, fullness) "
                "VALUES (?, ?, ?, ?, ?, 0, NULL, 0)",
                (account_id, animal_key, now, nickname, personality),
            )
            conn.execute("UPDATE farm_state SET exp = exp + 10 WHERE account_id = ?", (account_id,))
        return self.get_farm(account_id)

    def feed_animal(self, account_id: int, animal_id: int, resource: str, amount: int = 1) -> Dict[str, Any]:
        if amount < 1:
            raise ValueError("あげる数は1以上にしてください")
        meta = farm_catalog.RESOURCE_META.get(resource)
        if not meta or meta.get("category") != "food" or int(meta.get("feed_value", 0)) <= 0:
            raise ValueError("その食べ物は どうぶつに あげられません")
        # 畑の収穫物・釣ったさかな・飼料を許可
        if resource not in {"vegetable", "fruit", "carrot", "feed", "fish", "big_fish"}:
            raise ValueError("畑の収穫物、釣ったさかな、飼料を あげてください")
        with self.lock, self._connect() as conn:
            conn.row_factory = sqlite3.Row
            self._ensure_farm_state(conn, account_id)
            row = conn.execute(
                "SELECT * FROM farm_animals WHERE id = ? AND account_id = ?",
                (animal_id, account_id),
            ).fetchone()
            if not row or row["animal"] not in farm_catalog.ALL_ANIMALS:
                raise ValueError("どうぶつが 見つかりません")
            inv = self._inventory(conn, account_id)
            if inv.get(resource, 0) < amount:
                raise ValueError(f"{meta['name']} が 足りません")
            self._add_resource(conn, account_id, resource, -amount)

            animal_def = farm_catalog.ALL_ANIMALS[row["animal"]]
            fullness = self._animal_fullness(row)
            gain_per = int(meta.get("feed_value", 1)) * 12
            # 好物ボーナス
            if resource in animal_def.get("favorite_food", []):
                gain_per += 6
            fullness = min(farm_catalog.ANIMAL_FULLNESS_MAX, fullness + gain_per * amount)
            old_bond = int(row["bond"] or 0) if "bond" in row.keys() else 0
            today = farm_catalog.today_str()
            bond_gain = min(max(1, amount // 2), self._bond_gift_left(row), farm_catalog.BOND_MAX - old_bond)
            bond = old_bond + bond_gain
            gift_gain = int(row["bond_gift_gain"] or 0) if (
                "bond_gift_date" in row.keys() and row["bond_gift_date"] == today
            ) else 0
            nickname = row["nickname"] if "nickname" in row.keys() and row["nickname"] else animal_def["name"]
            msg = f"{nickname} に {meta['name']} を あげた！ 満腹度 {fullness}%"
            if bond_gain:
                msg += f"（なかよし度 +{bond_gain}）"
            conn.execute(
                "UPDATE farm_animals SET fullness = ?, bond = ?, last_event = ?, ready_at = ?, "
                "bond_gift_date = ?, bond_gift_gain = ? WHERE id = ?",
                (fullness, bond, msg, farm_catalog.now_iso(), today, gift_gain + bond_gain, animal_id),
            )
            conn.execute("UPDATE farm_state SET exp = exp + ? WHERE account_id = ?", (amount, account_id))
        data = self.get_farm(account_id)
        data["event"] = {
            "message": msg, "bond_gain": bond_gain,
            "can_follow": bond >= farm_catalog.FOLLOW_BOND,
            "gift_bond_left": max(0, farm_catalog.GIFT_BOND_DAILY_CAP - gift_gain - bond_gain),
        }
        return data

    def _gift_creature(self, account_id: int, creature_id: int, resource: str, amount: int,
                       visitor: bool) -> Dict[str, Any]:
        """どうぶつ／ひょう客に 食材や料理を あげて、なかよし度を 少しずつ 上げる。"""
        if amount < 1:
            raise ValueError("あげる数は1以上にしてください")
        meta = farm_catalog.RESOURCE_META.get(resource)
        if not meta or meta.get("category") not in {"food", "dish"} or int(meta.get("gift_value", 0)) <= 0:
            raise ValueError("食材か料理を あげてください")
        table = "farm_visitors" if visitor else "farm_animals"
        label = "ひょう客" if visitor else "どうぶつ"
        with self.lock, self._connect() as conn:
            conn.row_factory = sqlite3.Row
            self._ensure_farm_state(conn, account_id)
            weather = self._weather(account_id, conn)
            row = conn.execute(
                f"SELECT * FROM {table} WHERE id = ? AND account_id = ?", (creature_id, account_id)
            ).fetchone()
            if not row:
                raise ValueError(f"{label}が 見つかりません")
            old_bond = int(row["bond"] or 0)
            if old_bond >= farm_catalog.BOND_MAX:
                raise ValueError("もう いっぱい 仲良く なってるよ")
            left = self._bond_gift_left(row)
            if left <= 0:
                raise ValueError("きょうは もう なかよし度が あがらないよ。また 明日 あげてね")

            animal_def = farm_catalog.ALL_ANIMALS.get(row["animal"], {})
            favorite_keys = list(animal_def.get("favorite_food", []))
            if animal_def.get("favorite_gift"):
                favorite_keys.append(animal_def["favorite_gift"])
            if visitor and row["favorite"] and "favorite" in row.keys():
                favorite_keys.append(row["favorite"])
            favorite = resource in favorite_keys
            # 一度に たくさん あげても なかよし度は 1回1ポイント。好物・天気も 1日の上限まで。
            raw_gain = farm_catalog.GIFT_BOND_GAIN + (1 if favorite else 0)
            weather_bonus = bool(visitor and weather.get("friendship_bonus"))
            if weather_bonus:
                raw_gain += 1
            gain = max(0, min(raw_gain, left, farm_catalog.BOND_MAX - old_bond))
            inv = self._inventory(conn, account_id)
            if inv.get(resource, 0) < amount:
                raise ValueError(f"{meta['name']} が 足りません")
            self._add_resource(conn, account_id, resource, -amount)

            new_bond = old_bond + gain
            today = farm_catalog.today_str()
            gift_gain = int(row["bond_gift_gain"] or 0) if (
                "bond_gift_date" in row.keys() and row["bond_gift_date"] == today
            ) else 0
            nickname = row["nickname"] if "nickname" in row.keys() and row["nickname"] else animal_def.get("name", label)
            if visitor:
                conn.execute(
                    "UPDATE farm_visitors SET bond = ?, last_gift_at = ?, bond_gift_date = ?, bond_gift_gain = ? "
                    "WHERE id = ?",
                    (new_bond, farm_catalog.now_iso(), today, gift_gain + gain, creature_id),
                )
            else:
                conn.execute(
                    "UPDATE farm_animals SET bond = ?, last_event = ?, ready_at = ?, "
                    "bond_gift_date = ?, bond_gift_gain = ? WHERE id = ?",
                    (new_bond, f"{nickname} に {meta['name']} を あげた（なかよし度 +{gain}）",
                     farm_catalog.now_iso(), today, gift_gain + gain, creature_id),
                )
            conn.execute("UPDATE farm_state SET exp = exp + ? WHERE account_id = ?", (amount * 2, account_id))
        title = farm_catalog.relationship_title(new_bond)
        message = (
            f"💛 {nickname} に {meta['name']} を あげた！ なかよし度 +{gain}（{title}）"
            + ("　たいせつな ともになったよ！" if new_bond >= farm_catalog.BOND_MAX else "")
            + ("　きょうは これまで！" if left - gain <= 0 else "")
        )
        event = {
            "message": message, "favorite": favorite, "bond_gain": gain,
            "bond": new_bond, "friendship_title": title,
            "can_invite": visitor and new_bond >= farm_catalog.BOND_MAX,
            "can_follow": new_bond >= farm_catalog.FOLLOW_BOND,
            "weather_bonus": weather_bonus, "gift_bond_left": left - gain,
        }
        data = self.get_farm(account_id)
        data["event"] = event
        return data

    def gift_animal(self, account_id: int, animal_id: int, resource: str, amount: int = 1) -> Dict[str, Any]:
        return self._gift_creature(account_id, animal_id, resource, amount, visitor=False)

    def gift_visitor(self, account_id: int, visitor_id: int, resource: str, amount: int = 1) -> Dict[str, Any]:
        return self._gift_creature(account_id, visitor_id, resource, amount, visitor=True)

    def invite_visitor(self, account_id: int, visitor_id: int) -> Dict[str, Any]:
        """なかよし度 10 になった ひょう客を 牧場の 仲間にする。"""
        with self.lock, self._connect() as conn:
            conn.row_factory = sqlite3.Row
            self._ensure_farm_state(conn, account_id)
            row = conn.execute(
                "SELECT * FROM farm_visitors WHERE id = ? AND account_id = ?", (visitor_id, account_id)
            ).fetchone()
            if not row:
                raise ValueError("ひょう客が 見つかりません")
            bond = int(row["bond"] or 0)
            if bond < farm_catalog.BOND_MAX:
                raise ValueError(
                    f"まだ 仲良く なっていません（なかよし度 {bond} / {farm_catalog.BOND_MAX}）"
                )
            if row["animal"] not in farm_catalog.ALL_ANIMALS:
                raise ValueError("その どうぶつは いません")
            now = farm_catalog.now_iso()
            conn.execute(
                "INSERT INTO farm_animals (account_id, animal, ready_at, nickname, personality, bond, last_event, fullness) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, 0)",
                (account_id, row["animal"], now, row["nickname"], row["personality"], bond,
                 f"{row['nickname']} が 牧場の 仲間になりました！"),
            )
            conn.execute("DELETE FROM farm_visitors WHERE id = ?", (visitor_id,))
            # 招待した分の ひょう客は もう いない。次の get_farm で 新しい子が 広場に 来る。
            conn.execute(
                "UPDATE farm_state SET exp = exp + 20, visitor_checked_on = NULL WHERE account_id = ?",
                (account_id,),
            )
        data = self.get_farm(account_id)
        data["event"] = {"message": f"🎉 {row['nickname']} が 牧場の 仲間になりました！"}
        return data

    def collect_animal(self, account_id: int, animal_id: int) -> Dict[str, Any]:
        with self.lock, self._connect() as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute(
                "SELECT * FROM farm_animals WHERE id = ? AND account_id = ?",
                (animal_id, account_id),
            ).fetchone()
            if not row or row["animal"] not in farm_catalog.ALL_ANIMALS:
                raise ValueError("どうぶつが 見つかりません")
            animal_def = farm_catalog.ALL_ANIMALS[row["animal"]]
            fullness = self._animal_fullness(row)
            need = int(animal_def.get("fullness_need", farm_catalog.ANIMAL_PRODUCE_THRESHOLD))
            if fullness < need:
                raise ValueError(f"満腹度が足りません（{fullness}% / 必要 {need}%）。畑の収穫物をあげてください。")
            personality_key = row["personality"] if "personality" in row.keys() and row["personality"] else "genki"
            nickname = row["nickname"] if "nickname" in row.keys() and row["nickname"] else animal_def["name"]
            bond = row["bond"] if "bond" in row.keys() and row["bond"] is not None else 0
            rng = random.Random()
            event = farm_catalog.roll_animal_event(
                {**animal_def, "nickname": nickname}, personality_key, bond, rng
            )
            total_yield = animal_def["yield"] + event["bonus_yield"]
            new_bond = bond + event["bond_gain"]
            self._add_resource(conn, account_id, animal_def["resource"], total_yield)
            conn.execute("UPDATE farm_state SET exp = exp + 8 WHERE account_id = ?", (account_id,))
            new_fullness = max(0, fullness - need)
            conn.execute(
                "UPDATE farm_animals SET fullness = ?, bond = ?, last_event = ?, ready_at = ? WHERE id = ?",
                (new_fullness, new_bond, event["message"], farm_catalog.now_iso(), animal_id),
            )
        data = self.get_farm(account_id)
        data["event"] = event
        return data

    def gather(self, account_id: int, spot_key: str) -> Dict[str, Any]:
        with self.lock, self._connect() as conn:
            conn.row_factory = sqlite3.Row
            self._ensure_farm_state(conn, account_id)
            spot = farm_catalog.GATHER_SPOTS.get(spot_key)
            if not spot:
                raise ValueError("その場所では 集められません")
            required_tool = spot.get("required_tool")
            if required_tool:
                has = conn.execute(
                    "SELECT 1 FROM farm_tools WHERE account_id = ? AND tool_key = ?",
                    (account_id, required_tool),
                ).fetchone()
                if not has:
                    tool_name = farm_catalog.TOOLS.get(required_tool, {}).get("name", required_tool)
                    raise ValueError(f"{tool_name} が必要です")
            row = conn.execute(
                "SELECT ready_at FROM farm_gathers WHERE account_id = ? AND spot = ?",
                (account_id, spot_key),
            ).fetchone()
            ready_at = row["ready_at"] if row else farm_catalog.now_iso()
            if farm_catalog.remaining_seconds(ready_at) > 0:
                remaining = farm_catalog.remaining_seconds(ready_at)
                raise ValueError(f"まだ 集められません（あと {remaining} 秒）")
            self._add_resource(conn, account_id, spot["resource"], spot["yield"])
            next_at = (datetime.now() + timedelta(seconds=spot["interval"])).isoformat(timespec="seconds")
            conn.execute(
                "INSERT INTO farm_gathers (account_id, spot, ready_at) VALUES (?, ?, ?) "
                "ON CONFLICT(account_id, spot) DO UPDATE SET ready_at = excluded.ready_at",
                (account_id, spot_key, next_at),
            )
            conn.execute("UPDATE farm_state SET exp = exp + 5 WHERE account_id = ?", (account_id,))
        return self.get_farm(account_id)

    def fishing(self, account_id: int, spot_key: str, on_boat: bool = False,
                rng: random.Random | None = None) -> Dict[str, Any]:
        """川／湖で釣りをする。腕前は算数＋国語スキルのレベルで決まる。"""
        spot = farm_catalog.FISHING_SPOTS.get(spot_key)
        if not spot:
            raise ValueError("その場所では 釣れません")
        with self.lock, self._connect() as conn:
            conn.row_factory = sqlite3.Row
            self._ensure_farm_state(conn, account_id)
            if on_boat:
                has_boat = conn.execute(
                    "SELECT 1 FROM farm_tools WHERE account_id = ? AND tool_key = 'boat'",
                    (account_id,),
                ).fetchone()
                if not has_boat:
                    raise ValueError("ボートが ありません。工房で 作ってください")
            row = conn.execute(
                "SELECT ready_at FROM farm_fishing WHERE account_id = ? AND spot = ?",
                (account_id, spot_key),
            ).fetchone()
            remaining = farm_catalog.remaining_seconds(row["ready_at"]) if row else 0
            if remaining > 0:
                raise ValueError(f"まだ 釣れません（あと {remaining} 秒）")

            xps = self._skill_xp(conn, account_id)
            profile = farm_catalog.fishing_profile(
                farm_catalog.skill_level(xps.get("math", 0)),
                farm_catalog.skill_level(xps.get("japanese", 0)),
            )
            result = farm_catalog.roll_fishing(profile, spot, on_boat, rng)

            next_at = (datetime.now() + timedelta(seconds=spot["interval"])).isoformat(timespec="seconds")
            conn.execute(
                "INSERT INTO farm_fishing (account_id, spot, ready_at) VALUES (?, ?, ?) "
                "ON CONFLICT(account_id, spot) DO UPDATE SET ready_at = excluded.ready_at",
                (account_id, spot_key, next_at),
            )
            if result["success"]:
                if result["fish"]:
                    self._add_resource(conn, account_id, "fish", result["fish"])
                if result["big_fish"]:
                    self._add_resource(conn, account_id, "big_fish", result["big_fish"])
                conn.execute("UPDATE farm_state SET exp = exp + 5 WHERE account_id = ?", (account_id,))
            else:
                conn.execute("UPDATE farm_state SET exp = exp + 1 WHERE account_id = ?", (account_id,))

        caught = []
        if result["fish"]:
            caught.append(f"🐟 さかな+{result['fish']}")
        if result["big_fish"]:
            caught.append(f"🐠 おおさかな+{result['big_fish']}")
        message = (
            f"🎣 {spot['name']}で 大漁！ {' / '.join(caught)}（{result['rank_name']}）"
            if result["success"] else
            f"🎣 {spot['name']}で 釣りを したけど 逃げちゃった… スキルを 上げると 上手に なります"
        )
        result["message"] = message
        data = self.get_farm(account_id)
        data["event"] = {"message": message}
        data["fishing_result"] = result
        return data

    def buy_building(self, account_id: int, building_key: str) -> Dict[str, Any]:
        with self.lock, self._connect() as conn:
            conn.row_factory = sqlite3.Row
            building = farm_catalog.BUILDINGS.get(building_key)
            if not building:
                raise ValueError("そのたてものは ありません")
            self._spend_cost(conn, account_id, building["cost"])
            conn.execute(
                "INSERT INTO farm_buildings (account_id, building, count) VALUES (?, ?, 1) "
                "ON CONFLICT(account_id, building) DO UPDATE SET count = count + 1",
                (account_id, building_key),
            )
            conn.execute("UPDATE farm_state SET exp = exp + 20 WHERE account_id = ?", (account_id,))
        return self.get_farm(account_id)

    def buy_shop_resource(self, account_id: int, resource: str, amount: int = 1) -> Dict[str, Any]:
        """たろうさんの いえで 石炭・鉄を ポイントだけで 買う。"""
        if amount < 1:
            raise ValueError("買う数は 1以上に してください")
        offer = farm_catalog.SHOP_OFFERS.get(resource)
        if not offer:
            raise ValueError("その おかいものは ありません")
        points = int(offer["cost"]["points"]) * amount
        gained = int(offer["amount"]) * amount
        with self.lock, self._connect() as conn:
            conn.row_factory = sqlite3.Row
            self._ensure_farm_state(conn, account_id)
            self._spend(conn, account_id, points)
            self._add_resource(conn, account_id, offer["resource"], gained)
            conn.execute("UPDATE farm_state SET exp = exp + ? WHERE account_id = ?", (amount * 2, account_id))
        data = self.get_farm(account_id)
        data["event"] = {
            "message": f"{offer['emoji']} {offer['name']} を {gained}こ 買った！（{points}pt つかった）"
        }
        return data

    def buy_tool(self, account_id: int, tool_key: str) -> Dict[str, Any]:
        with self.lock, self._connect() as conn:
            conn.row_factory = sqlite3.Row
            self._ensure_farm_state(conn, account_id)
            tool = farm_catalog.TOOLS.get(tool_key)
            if not tool:
                raise ValueError("その道具は ありません")
            owned = conn.execute(
                "SELECT 1 FROM farm_tools WHERE account_id = ? AND tool_key = ?",
                (account_id, tool_key),
            ).fetchone()
            if owned:
                raise ValueError("この道具は もう持っています")
            prereq = tool.get("prereq")
            if prereq:
                has_prereq = conn.execute(
                    "SELECT 1 FROM farm_tools WHERE account_id = ? AND tool_key = ?",
                    (account_id, prereq),
                ).fetchone()
                if not has_prereq:
                    prereq_name = farm_catalog.TOOLS.get(prereq, {}).get("name", prereq)
                    raise ValueError(f"先に {prereq_name} が必要です")
            self._spend_cost(conn, account_id, tool["cost"])
            conn.execute(
                "INSERT INTO farm_tools (account_id, tool_key, acquired_at) VALUES (?, ?, ?)",
                (account_id, tool_key, farm_catalog.now_iso()),
            )
            conn.execute("UPDATE farm_state SET exp = exp + 15 WHERE account_id = ?", (account_id,))
        data = self.get_farm(account_id)
        data["event"] = {"message": f"{tool['emoji']} {tool['name']} を 手に入れた！ {tool.get('unlock_label','')}"}
        return data

    def develop_tool(self, account_id: int, tool_key: str) -> Dict[str, Any]:
        """道具工房で設計図の道具を開発する。"""
        with self.lock, self._connect() as conn:
            conn.row_factory = sqlite3.Row
            self._ensure_farm_state(conn, account_id)
            blueprint = farm_catalog.TOOL_BLUEPRINTS.get(tool_key)
            if not blueprint:
                raise ValueError("その設計図は ありません")
            has_workshop = conn.execute(
                "SELECT 1 FROM farm_buildings WHERE account_id = ? AND building = 'workshop'",
                (account_id,),
            ).fetchone()
            if not has_workshop:
                raise ValueError("道具工房を 建ててから 開発してください")
            owned = conn.execute(
                "SELECT 1 FROM farm_tools WHERE account_id = ? AND tool_key = ?",
                (account_id, tool_key),
            ).fetchone()
            if owned:
                raise ValueError("この道具は もう持っています")
            prereq = blueprint.get("prereq")
            if prereq:
                has_prereq = conn.execute(
                    "SELECT 1 FROM farm_tools WHERE account_id = ? AND tool_key = ?",
                    (account_id, prereq),
                ).fetchone()
                if not has_prereq:
                    prereq_name = farm_catalog.TOOLS.get(prereq, {}).get("name", prereq)
                    raise ValueError(f"先に {prereq_name} が必要です")
            requirement = blueprint.get("skill_requirement")
            if requirement:
                skill_key = requirement["subject"]
                required_level = int(requirement["level"])
                current_level = farm_catalog.skill_level(
                    self._skill_xp(conn, account_id).get(skill_key, 0)
                )
                if current_level < required_level:
                    skill_name = farm_catalog.SKILLS[skill_key]["name"]
                    raise ValueError(
                        f"{skill_name} Lv.{required_level} が必要です（今は Lv.{current_level}）"
                    )
            self._spend_cost(conn, account_id, blueprint["cost"])
            conn.execute(
                "INSERT INTO farm_tools (account_id, tool_key, acquired_at) VALUES (?, ?, ?)",
                (account_id, tool_key, farm_catalog.now_iso()),
            )
            conn.execute("UPDATE farm_state SET exp = exp + 30 WHERE account_id = ?", (account_id,))
        data = self.get_farm(account_id)
        data["event"] = {
            "message": f"🔧 {blueprint['name']} を 工房で 開発した！ {blueprint.get('unlock_label', '')}"
        }
        return data

    def use_tool_action(self, account_id: int, action: str, plot: Optional[int] = None) -> Dict[str, Any]:
        with self.lock, self._connect() as conn:
            conn.row_factory = sqlite3.Row
            self._ensure_farm_state(conn, account_id)
            # action -> required tool（工房で開発した道具も含める）
            required = None
            tool_name = ""
            for key, tool in list(farm_catalog.TOOLS.items()) + list(farm_catalog.TOOL_BLUEPRINTS.items()):
                if action in tool.get("unlocks", []):
                    required = key
                    tool_name = tool["name"]
                    break
            if not required:
                raise ValueError("その動作は できません")
            has = conn.execute(
                "SELECT 1 FROM farm_tools WHERE account_id = ? AND tool_key = ?",
                (account_id, required),
            ).fetchone()
            if not has:
                raise ValueError(f"{tool_name} が必要です")

            message = ""
            if action == "water_crop":
                if plot is None:
                    raise ValueError("水をやる畑を選んでください")
                state = conn.execute("SELECT unlocked_plots FROM farm_state WHERE account_id = ?", (account_id,)).fetchone()
                if plot < 0 or plot >= state["unlocked_plots"]:
                    raise ValueError("この畑は まだ ひらいていません")
                row = conn.execute(
                    "SELECT crop, planted_at FROM farm_plots WHERE account_id = ? AND plot_index = ?",
                    (account_id, plot),
                ).fetchone()
                if not row or row["crop"] not in farm_catalog.CROPS:
                    raise ValueError("この畑には 作物がありません")
                crop = farm_catalog.CROPS[row["crop"]]
                info = farm_catalog.growth_info(row["planted_at"], crop["grow"])
                if info["ready"]:
                    raise ValueError("この作物は もう収穫できます")
                # 成長を30秒早める（planted_atを過去にずらす）
                try:
                    planted = datetime.fromisoformat(row["planted_at"])
                except Exception:
                    planted = datetime.now()
                new_planted = planted - timedelta(seconds=30)
                conn.execute(
                    "UPDATE farm_plots SET planted_at = ? WHERE account_id = ? AND plot_index = ?",
                    (new_planted.isoformat(timespec="seconds"), account_id, plot),
                )
                conn.execute("UPDATE farm_state SET exp = exp + 2 WHERE account_id = ?", (account_id,))
                message = f"{crop['emoji']} {crop['name']} に水をやった！成長が少し早まりました。"
            elif action == "chop_bonus":
                self._add_resource(conn, account_id, "wood", 4)
                conn.execute("UPDATE farm_state SET exp = exp + 3 WHERE account_id = ?", (account_id,))
                message = "オノで木を切って、木材+4 を手に入れた！"
            elif action == "craft_bundle":
                inv = self._inventory(conn, account_id)
                if inv.get("wood", 0) < 3 or inv.get("stone", 0) < 2:
                    raise ValueError("資材加工には 木材3 と 石2 が必要です")
                self._add_resource(conn, account_id, "wood", -3)
                self._add_resource(conn, account_id, "stone", -2)
                self._add_resource(conn, account_id, "iron", 1)
                conn.execute("UPDATE farm_state SET exp = exp + 5 WHERE account_id = ?", (account_id,))
                message = "資材を加工して 鉄+1 を作った！（木材-3, 石-2）"
            elif action == "chop_many":
                self._add_resource(conn, account_id, "wood", 12)
                conn.execute("UPDATE farm_state SET exp = exp + 8 WHERE account_id = ?", (account_id,))
                message = "パワーオノで 木を どっさり！ 木材+12 を 手に入れた！"
            elif action == "water_all":
                state = conn.execute(
                    "SELECT unlocked_plots FROM farm_state WHERE account_id = ?", (account_id,)
                ).fetchone()
                rows = conn.execute(
                    "SELECT plot_index, crop, planted_at FROM farm_plots WHERE account_id = ?",
                    (account_id,),
                ).fetchall()
                watered = 0
                for row in rows:
                    crop_key = row["crop"]
                    if row["plot_index"] >= state["unlocked_plots"] or crop_key not in farm_catalog.CROPS:
                        continue
                    crop = farm_catalog.CROPS[crop_key]
                    if farm_catalog.growth_info(row["planted_at"], crop["grow"])["ready"]:
                        continue
                    try:
                        planted = datetime.fromisoformat(row["planted_at"])
                    except (TypeError, ValueError):
                        planted = datetime.now()
                    planted -= timedelta(seconds=40)
                    conn.execute(
                        "UPDATE farm_plots SET planted_at = ? WHERE account_id = ? AND plot_index = ?",
                        (planted.isoformat(timespec="seconds"), account_id, row["plot_index"]),
                    )
                    watered += 1
                if watered == 0:
                    raise ValueError("水をやれる 育ち中の畑が ありません")
                conn.execute(
                    "UPDATE farm_state SET exp = exp + ? WHERE account_id = ?", (watered * 2, account_id)
                )
                message = f"スプリンクラーで {watered} こ の畑に 水をやった！ 成長が はやまった。"
            elif action == "mine_deep":
                self._add_resource(conn, account_id, "iron", 6)
                self._add_resource(conn, account_id, "coal", 4)
                conn.execute("UPDATE farm_state SET exp = exp + 10 WHERE account_id = ?", (account_id,))
                message = "深掘りドリルで 鉄+6 と 石炭+4 を 掘り出した！"
            elif action == "field_survey":
                state = conn.execute(
                    "SELECT unlocked_plots FROM farm_state WHERE account_id = ?", (account_id,)
                ).fetchone()
                rows = conn.execute(
                    "SELECT plot_index, crop, planted_at FROM farm_plots WHERE account_id = ?",
                    (account_id,),
                ).fetchall()
                surveyed = 0
                for row in rows:
                    crop_key = row["crop"]
                    if row["plot_index"] >= state["unlocked_plots"] or crop_key not in farm_catalog.CROPS:
                        continue
                    crop = farm_catalog.CROPS[crop_key]
                    if farm_catalog.growth_info(row["planted_at"], crop["grow"])["ready"]:
                        continue
                    try:
                        planted = datetime.fromisoformat(row["planted_at"])
                    except (TypeError, ValueError):
                        planted = datetime.now()
                    planted -= timedelta(seconds=10)
                    conn.execute(
                        "UPDATE farm_plots SET planted_at = ? WHERE account_id = ? AND plot_index = ?",
                        (planted.isoformat(timespec="seconds"), account_id, row["plot_index"]),
                    )
                    surveyed += 1
                if surveyed == 0:
                    raise ValueError("調べられる 育ち中の畑が ありません")
                conn.execute(
                    "UPDATE farm_state SET exp = exp + ? WHERE account_id = ?", (surveyed * 2, account_id)
                )
                message = f"算数コンパスで {surveyed} こ の畑を 調べた！ 成長が 10秒 はやまった。"
            elif action == "story_time":
                count = conn.execute(
                    "SELECT COUNT(*) FROM farm_animals WHERE account_id = ?", (account_id,)
                ).fetchone()[0]
                if count == 0:
                    raise ValueError("おはなしを 聞く どうぶつが いません")
                conn.execute(
                    "UPDATE farm_animals SET bond = COALESCE(bond, 0) + 2 WHERE account_id = ?",
                    (account_id,),
                )
                conn.execute("UPDATE farm_state SET exp = exp + 6 WHERE account_id = ?", (account_id,))
                message = f"ことばの絵本を 読んだ！ {count} こ のどうぶつの なかよし度+2。"
            else:
                raise ValueError("その動作は まだ使えません")
        data = self.get_farm(account_id)
        data["event"] = {"message": message}
        return data

    def expand_farm(self, account_id: int) -> Dict[str, Any]:
        with self.lock, self._connect() as conn:
            conn.row_factory = sqlite3.Row
            self._ensure_farm_state(conn, account_id)
            state = conn.execute("SELECT unlocked_plots FROM farm_state WHERE account_id = ?", (account_id,)).fetchone()
            unlocked = state["unlocked_plots"]
            if unlocked >= farm_catalog.MAX_PLOTS:
                raise ValueError("これ以上 ひろげられません")
            cost = farm_catalog.PLOT_EXPANSION_COST * ((unlocked - 9) // 3 + 1)
            self._spend(conn, account_id, cost)
            conn.execute(
                "UPDATE farm_state SET unlocked_plots = unlocked_plots + 3 WHERE account_id = ?", (account_id,)
            )
            conn.execute("UPDATE farm_state SET exp = exp + 15 WHERE account_id = ?", (account_id,))
        return self.get_farm(account_id)

    def hire_worker(self, account_id: int, worker_key: str) -> Dict[str, Any]:
        with self.lock, self._connect() as conn:
            conn.row_factory = sqlite3.Row
            self._ensure_farm_state(conn, account_id)
            worker = farm_catalog.WORKER_CANDIDATES.get(worker_key)
            if not worker:
                raise ValueError("その働き手は いません")
            row = conn.execute(
                "SELECT * FROM farm_workers WHERE account_id = ? AND worker_key = ?",
                (account_id, worker_key),
            ).fetchone()
            if not row:
                raise ValueError("まだ この人には 出会っていません")
            if row["hired"]:
                raise ValueError("この人は もう 雇っています")

            hire_cost = worker.get("hire_cost", {})
            points_cost = int(hire_cost.get("points", 0))
            resource_costs = {k: int(v) for k, v in hire_cost.items() if k != "points" and int(v) > 0}

            if points_cost:
                self._spend(conn, account_id, points_cost)
            if resource_costs:
                inventory = self._inventory(conn, account_id)
                for resource, amount in resource_costs.items():
                    if inventory.get(resource, 0) < amount:
                        name = farm_catalog.RESOURCE_META.get(resource, {}).get("name", resource)
                        raise ValueError(f"{name} が 足りません（必要: {amount}）")
                for resource, amount in resource_costs.items():
                    self._add_resource(conn, account_id, resource, -amount)

            bond = int(row["bond"] or 0) if "bond" in row.keys() else 0
            relation = farm_catalog.relationship_info(bond)
            interval = max(30, int(worker["work_interval"]) - relation["interval_cut"])
            now = datetime.now()
            ready_at = (now + timedelta(seconds=interval)).isoformat(timespec="seconds")
            conn.execute(
                "UPDATE farm_workers SET hired = 1, hired_at = ?, ready_at = ? WHERE account_id = ? AND worker_key = ?",
                (now.isoformat(timespec="seconds"), ready_at, account_id, worker_key),
            )
            conn.execute("UPDATE farm_state SET exp = exp + 15 WHERE account_id = ?", (account_id,))
        data = self.get_farm(account_id)
        data["event"] = {"message": f"{worker['name']} を雇いました！牧場を手伝ってくれます。"}
        return data

    def collect_worker(self, account_id: int, worker_key: str) -> Dict[str, Any]:
        with self.lock, self._connect() as conn:
            conn.row_factory = sqlite3.Row
            self._ensure_farm_state(conn, account_id)
            worker = farm_catalog.WORKER_CANDIDATES.get(worker_key)
            if not worker:
                raise ValueError("その働き手は いません")
            row = conn.execute(
                "SELECT * FROM farm_workers WHERE account_id = ? AND worker_key = ?",
                (account_id, worker_key),
            ).fetchone()
            if not row or not row["hired"]:
                raise ValueError("この人は まだ 雇っていません")
            if farm_catalog.remaining_seconds(row["ready_at"]) > 0:
                remaining = farm_catalog.remaining_seconds(row["ready_at"])
                raise ValueError(f"まだ はたらき中です（あと {remaining} 秒）")
            bond = int(row["bond"] or 0) if "bond" in row.keys() else 0
            relation = farm_catalog.relationship_info(bond)
            multiplier = (100 + relation["yield_bonus"]) / 100
            results = []
            for resource, base_amount in worker.get("yield", {}).items():
                amount = max(1, round(int(base_amount) * multiplier)) if multiplier > 1 else int(base_amount)
                self._add_resource(conn, account_id, resource, amount)
                results.append((resource, amount))
            interval = max(30, int(worker["work_interval"]) - relation["interval_cut"])
            next_at = (datetime.now() + timedelta(seconds=interval)).isoformat(timespec="seconds")
            conn.execute(
                "UPDATE farm_workers SET ready_at = ? WHERE account_id = ? AND worker_key = ?",
                (next_at, account_id, worker_key),
            )
            conn.execute("UPDATE farm_state SET exp = exp + 5 WHERE account_id = ?", (account_id,))
        data = self.get_farm(account_id)
        gained = " / ".join(
            f"{farm_catalog.RESOURCE_META.get(r, {}).get('name', r)}+{a}" for r, a in results
        )
        bonus_text = f"（{relation['name']}ボーナス +{relation['yield_bonus']}%）" if relation["yield_bonus"] else ""
        data["event"] = {"message": f"{worker['name']} が仕事を終えました！ {gained}{bonus_text}"}
        return data

    def cook(self, account_id: int, dish_key: str, amount: int = 1) -> Dict[str, Any]:
        if amount < 1:
            raise ValueError("つくる数は1以上にしてください")
        dish = farm_catalog.DISHES.get(dish_key)
        if not dish:
            raise ValueError("その料理は 知りません")
        costs = {key: int(value) for key, value in dish.get("ingredients", {}).items() if int(value) > 0}
        with self.lock, self._connect() as conn:
            conn.row_factory = sqlite3.Row
            self._ensure_farm_state(conn, account_id)
            inventory = self._inventory(conn, account_id)
            lack = [
                f"{farm_catalog.RESOURCE_META.get(key, {}).get('name', key)} "
                f"{inventory.get(key, 0)}/{need * amount}"
                for key, need in costs.items() if inventory.get(key, 0) < need * amount
            ]
            if lack:
                raise ValueError(f"材料が 足りません（{' / '.join(lack)}）")
            for key, need in costs.items():
                self._add_resource(conn, account_id, key, -need * amount)
            self._add_resource(conn, account_id, dish_key, amount)
            cook_exp = int(dish.get("cook_exp", 0)) * amount
            if cook_exp:
                conn.execute(
                    "UPDATE farm_state SET exp = exp + ? WHERE account_id = ?", (cook_exp, account_id)
                )
        data = self.get_farm(account_id)
        used = " / ".join(
            f"{farm_catalog.RESOURCE_META.get(key, {}).get('name', key)}{need * amount}こ"
            for key, need in costs.items()
        )
        data["event"] = {
            "message": f"{dish['emoji']} {dish['name']} を {amount}こ 作った！（{used}）",
            "dish": dish_key, "amount": amount, "exp": cook_exp,
        }
        return data

    def gift_worker(self, account_id: int, worker_key: str, resource: str, amount: int = 1) -> Dict[str, Any]:
        if amount < 1:
            raise ValueError("おくる数は1以上にしてください")
        meta = farm_catalog.RESOURCE_META.get(resource)
        gift_value = int(meta.get("gift_value", 0)) if meta else 0
        if not meta or meta.get("category") not in ("food", "dish") or gift_value <= 0:
            raise ValueError("この おくりものは 受け取ってもらえません")
        with self.lock, self._connect() as conn:
            conn.row_factory = sqlite3.Row
            self._ensure_farm_state(conn, account_id)
            worker = farm_catalog.WORKER_CANDIDATES.get(worker_key)
            if not worker:
                raise ValueError("その働き手は いません")
            row = conn.execute(
                "SELECT * FROM farm_workers WHERE account_id = ? AND worker_key = ?",
                (account_id, worker_key),
            ).fetchone()
            if not row:
                raise ValueError("まだ この人には 出会っていません")
            inventory = self._inventory(conn, account_id)
            if inventory.get(resource, 0) < amount:
                raise ValueError(f"{meta['name']} が 足りません")
            favorite = resource in worker.get("favorite_foods", [])
            offered_gain = gift_value * amount + (2 * amount if favorite else 0)
            bond_before = int(row["bond"] or 0) if "bond" in row.keys() else 0
            max_bond = int(farm_catalog.RELATIONSHIP_LEVELS[-1]["bond"])
            bond_after = min(max_bond, bond_before + offered_gain)
            self._add_resource(conn, account_id, resource, -amount)
            conn.execute(
                "UPDATE farm_workers SET bond = ? WHERE account_id = ? AND worker_key = ?",
                (bond_after, account_id, worker_key),
            )
            conn.execute("UPDATE farm_state SET exp = exp + ? WHERE account_id = ?", (amount, account_id))
        before = farm_catalog.relationship_title(bond_before)
        after = farm_catalog.relationship_title(bond_after)
        gained = bond_after - bond_before
        favorite_text = " 好物だったので きずなが さらに ふかまった！" if favorite else ""
        capped_text = " もう これ以上 なかよしには なれません。" if offered_gain > gained else ""
        data = self.get_farm(account_id)
        data["event"] = {
            "message": (
                f"{worker['emoji']} {worker['name']} に {meta['emoji']} {meta['name']} を {amount}こ あげた！"
                f" きずな +{gained}（{before} → {after}）{favorite_text}{capped_text}"
            ),
            "worker_key": worker_key, "bond_before": bond_before, "bond_after": bond_after,
            "bond_gain": gained, "favorite": favorite, "relationship": after,
        }
        return data

    def convert_to_feed(self, account_id: int, resource: str, amount: int = 1) -> Dict[str, Any]:
        if amount < 1:
            raise ValueError("変換する数は1以上にしてください")
        meta = farm_catalog.RESOURCE_META.get(resource)
        if not meta or meta.get("category") != "food" or resource == "feed":
            raise ValueError("その食材は飼料にできません")
        feed_value = int(meta.get("feed_value", 0))
        if feed_value <= 0:
            raise ValueError("その食材は飼料にできません")
        with self.lock, self._connect() as conn:
            conn.row_factory = sqlite3.Row
            self._ensure_farm_state(conn, account_id)
            inventory = self._inventory(conn, account_id)
            if inventory.get(resource, 0) < amount:
                raise ValueError(f"{meta['name']} が足りません")
            self._add_resource(conn, account_id, resource, -amount)
            self._add_resource(conn, account_id, "feed", feed_value * amount)
            conn.execute("UPDATE farm_state SET exp = exp + ? WHERE account_id = ?", (amount, account_id))
        data = self.get_farm(account_id)
        data["event"] = {"message": f"{meta['name']} {amount}個を 飼料 {feed_value * amount}個に変えました！"}
        return data

    def eat(self, account_id: int, resource: str, amount: int = 1) -> Dict[str, Any]:
        if amount < 1:
            raise ValueError("食べる数は1以上にしてください")
        meta = farm_catalog.RESOURCE_META.get(resource)
        eat_value = int(meta.get("eat_value", 0)) if meta else 0
        if not meta or meta.get("category") not in ("food", "dish") or eat_value <= 0:
            raise ValueError("その食べ物は 食べられません")
        dish = farm_catalog.DISHES.get(resource)
        effects = dish.get("effects", {}) if dish else {}
        with self.lock, self._connect() as conn:
            conn.row_factory = sqlite3.Row
            self._ensure_farm_state(conn, account_id)
            inventory = self._inventory(conn, account_id)
            if inventory.get(resource, 0) < amount:
                raise ValueError(f"{meta['name']} が足りません")
            state = conn.execute("SELECT hunger FROM farm_state WHERE account_id = ?", (account_id,)).fetchone()
            hunger = int(state["hunger"] or 0) if state and "hunger" in state.keys() else 0
            self._add_resource(conn, account_id, resource, -amount)
            new_hunger = max(0, hunger - eat_value * amount)
            conn.execute(
                "UPDATE farm_state SET hunger = ?, hunger_updated_at = ? WHERE account_id = ?",
                (new_hunger, farm_catalog.now_iso(), account_id),
            )

            exp_gain = int(effects.get("exp", 0)) * amount
            if exp_gain:
                conn.execute("UPDATE farm_state SET exp = exp + ? WHERE account_id = ?", (exp_gain, account_id))
            skill_changes = []
            for skill_key, xp_value in (effects.get("skill_xp") or {}).items():
                change = self._grant_skill_xp(conn, account_id, skill_key, int(xp_value) * amount)
                if change:
                    skill_changes.append(change)

            bond_changes = []
            bond_gain = int(effects.get("resident_bond", 0)) * amount
            if bond_gain:
                max_bond = int(farm_catalog.RELATIONSHIP_LEVELS[-1]["bond"])
                rows = conn.execute(
                    "SELECT worker_key, bond FROM farm_workers WHERE account_id = ?", (account_id,)
                ).fetchall()
                for row in rows:
                    before = int(row["bond"] or 0)
                    after = min(max_bond, before + bond_gain)
                    if after == before:
                        continue
                    conn.execute(
                        "UPDATE farm_workers SET bond = ? WHERE account_id = ? AND worker_key = ?",
                        (after, account_id, row["worker_key"]),
                    )
                    worker = farm_catalog.WORKER_CANDIDATES.get(row["worker_key"], {})
                    bond_changes.append({
                        "worker_key": row["worker_key"],
                        "name": worker.get("name", row["worker_key"]),
                        "before": before, "after": after,
                        "before_title": farm_catalog.relationship_title(before),
                        "after_title": farm_catalog.relationship_title(after),
                    })
        details = [f"空腹度が {new_hunger}% になりました"]
        if exp_gain:
            details.append(f"牧場EXP+{exp_gain}")
        for change in skill_changes:
            if change["leveled_up"]:
                details.append(f"{change['emoji']} {change['name']} Lv.{change['after_level']} に レベルアップ！")
            else:
                details.append(f"{change['emoji']} {change['name']}XP+{change['gained']}")
        if bond_changes:
            names = " / ".join(change["name"] for change in bond_changes)
            details.append(f"{names} と の きずな +{bond_gain}")
        data = self.get_farm(account_id)
        data["event"] = {
            "message": f"{meta['emoji']} {meta['name']}を食べて、{' / '.join(details)}！",
            "effects": {"hunger": new_hunger, "exp": exp_gain, "skill_xp": skill_changes, "resident_bond": bond_changes},
        }
        return data

    def clear(self, account_id: Optional[int] = None) -> None:
        with self.lock, self._connect() as conn:
            if account_id is None:
                conn.execute("DELETE FROM answers")
                conn.execute("DELETE FROM point_events")
                conn.execute("DELETE FROM mission_claims")
                conn.execute("DELETE FROM farm_workers")
                conn.execute("DELETE FROM farm_tools")
                conn.execute("DELETE FROM farm_plots")
                conn.execute("DELETE FROM farm_animals")
                conn.execute("DELETE FROM farm_buildings")
                conn.execute("DELETE FROM farm_inventory")
                conn.execute("DELETE FROM farm_gathers")
                conn.execute("DELETE FROM farm_fishing")
                conn.execute("DELETE FROM farm_state")
            else:
                conn.execute("DELETE FROM answers WHERE account_id = ?", (account_id,))
                conn.execute("DELETE FROM point_events WHERE account_id = ?", (account_id,))
                conn.execute("DELETE FROM mission_claims WHERE account_id = ?", (account_id,))
                conn.execute("DELETE FROM farm_workers WHERE account_id = ?", (account_id,))
                conn.execute("DELETE FROM farm_tools WHERE account_id = ?", (account_id,))
                conn.execute("DELETE FROM farm_plots WHERE account_id = ?", (account_id,))
                conn.execute("DELETE FROM farm_animals WHERE account_id = ?", (account_id,))
                conn.execute("DELETE FROM farm_buildings WHERE account_id = ?", (account_id,))
                conn.execute("DELETE FROM farm_inventory WHERE account_id = ?", (account_id,))
                conn.execute("DELETE FROM farm_gathers WHERE account_id = ?", (account_id,))
                conn.execute("DELETE FROM farm_fishing WHERE account_id = ?", (account_id,))
                conn.execute("DELETE FROM farm_state WHERE account_id = ?", (account_id,))
                conn.execute(
                    "UPDATE accounts SET total_points = 0, wallet = 0, streak = 0, best_streak = 0 WHERE id = ?",
                    (account_id,),
                )
