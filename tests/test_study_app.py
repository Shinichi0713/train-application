"""問題生成・アカウント・ポイント・API の基本テスト。"""
from __future__ import annotations

import os
import random
import tempfile
import unittest
from datetime import datetime, timedelta

from study_app.config import load_kanji
from study_app.generator.base import answers_match
from study_app.generator.registry import SUBJECTS, config, generate_quiz
from study_app.store import ProgressStore


class GeneratorTests(unittest.TestCase):
    def test_kanji_dataset(self):
        items = load_kanji()
        self.assertEqual(len(items), 1026)
        self.assertTrue(all(item["readings"] for item in items))
        self.assertFalse(any("なし" in item["readings"] and item["char"] != "梨" for item in items))

    def test_config_shape(self):
        data = config()
        self.assertEqual(len(data["grades"]), 6)
        self.assertEqual([s["key"] for s in data["subjects"]], ["math", "japanese"])
        self.assertTrue(data["topics"]["math"]["1"])
        self.assertTrue(data["topics"]["japanese"]["6"])

    def test_every_topic_generates_valid_questions(self):
        for subject, entry in SUBJECTS.items():
            for grade in range(1, 7):
                for topic, _ in entry["topics"][grade]:
                    with self.subTest(subject=subject, grade=grade, topic=topic):
                        questions = generate_quiz(subject, grade, [topic], 5, seed=123)
                        self.assertEqual(len(questions), 5)
                        for question in questions:
                            self.assertEqual(question.subject, "算数" if subject == "math" else "国語")
                            self.assertEqual(question.grade, grade)
                            self.assertTrue(question.prompt)
                            self.assertTrue(question.answer)
                            self.assertTrue(question.explanation)
                            if question.choices:
                                self.assertIn(question.answer, question.choices)
                            self.assertNotIn("answer", question.public())

    def test_answer_normalization(self):
        self.assertTrue(answers_match("１２", 12))
        self.assertTrue(answers_match("25 %", "25%"))
        self.assertTrue(answers_match("3/4", "0.75"))
        self.assertFalse(answers_match("5", 6))


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = ProgressStore(os.path.join(self.tmp.name, "test.sqlite3"))

    def tearDown(self):
        self.tmp.cleanup()

    def test_guest_account_created(self):
        accounts = self.store.list_accounts()
        self.assertEqual(len(accounts), 1)
        self.assertEqual(accounts[0]["nickname"], "ゲスト")
        self.assertFalse(accounts[0]["has_pin"])

    def test_record_and_summary(self):
        account = self.store.create_account("テスト", "1234")
        self.store.record("算数", 3, "calc_add", "1 + 1", True, "2", "2", account["id"])
        self.store.record("国語", 3, "reading", "きょうは？", False, "きのう", "きょう", account["id"])
        summary = self.store.summary(account["id"])
        self.assertEqual(summary["total"], 2)
        self.assertEqual(summary["correct"], 1)
        self.assertEqual(summary["accuracy"], 50.0)
        self.assertEqual(len(summary["recent_wrong"]), 1)

    def test_pin_and_points(self):
        account = self.store.create_account("さくら", "1234")
        with self.assertRaises(PermissionError):
            self.store.login(account["id"], "0000")
        logged = self.store.login(account["id"], "1234")
        self.assertGreaterEqual(logged["total_points"], 5)  # デイリーボーナス
        self.store.add_points(account["id"], "正解", 10)
        self.store.set_streak(account["id"], 5)
        progress = self.store.account_progress(account["id"])
        self.assertEqual(progress["account"]["streak"], 5)
        self.assertEqual(progress["account"]["best_streak"], 5)
        self.assertIn("正解", [item["reason"] for item in progress["point_breakdown"]])

    def test_account_age(self):
        account = self.store.create_account("ねんれい", "1234", age=8)
        self.assertEqual(account["age"], 8)
        updated = self.store.set_account_age(account["id"], 11)
        self.assertEqual(updated["age"], 11)
        self.assertEqual(self.store.get_account(account["id"])["age"], 11)
        cleared = self.store.set_account_age(account["id"], None)
        self.assertIsNone(cleared["age"])

    def test_daily_test_result_and_claim(self):
        account = self.store.create_account("テスト記録", "1234")
        aid = account["id"]
        leaderboard = [
            {"key": "haruto", "name": "はると", "rank": 1, "score": 9, "total": 10, "elapsed": 90, "is_user": False},
            {"key": "you", "name": "テスト記録", "rank": 2, "score": 8, "total": 10, "elapsed": 120, "is_user": True},
        ]
        result = self.store.save_test_result(
            aid, "2026-12-05", 3, "math", 8, 10, 120, 2, leaderboard, 100, {"iron": 2}
        )
        self.assertEqual(result["rank"], 2)
        self.assertEqual(result["reward_resources"], {"iron": 2})
        self.assertEqual(len(result["leaderboard"]), 2)

        context = self.store.test_context(aid, "2026-12-06")
        self.assertEqual(len(context["pending"]), 1)
        self.assertEqual(context["history"], [])

        with self.assertRaises(ValueError):
            self.store.claim_test_reward(aid, result["id"], "2026-12-05")

        before = self.store.get_account(aid)["total_points"]
        claimed = self.store.claim_test_reward(aid, result["id"], "2026-12-06")
        self.assertEqual(claimed["account"]["total_points"], before + 100)
        self.assertGreaterEqual(claimed["inventory"]["iron"], 2)
        self.assertTrue(claimed["result"]["claimed"])

        with self.assertRaises(ValueError):
            self.store.claim_test_reward(aid, result["id"], "2026-12-06")
        self.assertEqual(len(self.store.test_context(aid, "2026-12-06")["history"]), 1)

    def test_migration_from_old_schema(self):
        import sqlite3
        path = os.path.join(self.tmp.name, "old.sqlite3")
        conn = sqlite3.connect(path)
        conn.execute("""
            CREATE TABLE answers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL DEFAULT (datetime('now','localtime')),
                subject TEXT NOT NULL, grade INTEGER NOT NULL, topic TEXT NOT NULL,
                prompt TEXT NOT NULL, correct INTEGER NOT NULL,
                given_answer TEXT NOT NULL, correct_answer TEXT NOT NULL
            )
        """)
        conn.execute(
            "INSERT INTO answers (subject, grade, topic, prompt, correct, given_answer, correct_answer) "
            "VALUES ('算数', 1, 'calc_add', '1 + 1', 1, '2', '2')"
        )
        conn.commit()
        conn.close()

        store = ProgressStore(path)
        accounts = store.list_accounts()
        self.assertEqual(accounts[0]["nickname"], "ゲスト")
        row = sqlite3.connect(path).execute("SELECT account_id FROM answers").fetchone()
        self.assertEqual(row[0], accounts[0]["id"])

    def test_clear_account(self):
        account = self.store.create_account("クリア", "1234")
        self.store.add_points(account["id"], "正解", 10)
        self.store.clear(account["id"])
        progress = self.store.account_progress(account["id"])
        self.assertEqual(progress["account"]["total_points"], 0)
        self.assertEqual(progress["summary"]["total"], 0)


    def test_analysis_and_mission_claim(self):
        account = self.store.create_account("分析", "1234")
        aid = account["id"]
        # 5問回答してミッション達成
        for i in range(5):
            self.store.record("算数", 3, "calc_add", f"1+{i}", i % 2 == 0, "2", "2", aid)
        analysis = self.store.analysis(aid)
        self.assertEqual(analysis["today"]["answered"], 5)
        self.assertTrue(any(m["key"] == "daily_answer_5" and m["done"] for m in analysis["missions"]))
        # 受け取り
        claimed = self.store.claim_mission(aid, "daily_answer_5")
        mission = next(m for m in claimed["missions"] if m["key"] == "daily_answer_5")
        self.assertTrue(mission["claimed"])
        self.assertGreater(claimed["account"]["total_points"], 0)
        # 二重受け取りは不可
        with self.assertRaises(ValueError):
            self.store.claim_mission(aid, "daily_answer_5")


class WorkerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = ProgressStore(os.path.join(self.tmp.name, "worker.sqlite3"))
        self.account = self.store.create_account("はたらく", "1234")
        self.store.add_points(self.account["id"], "テスト", 1000)

    def tearDown(self):
        self.tmp.cleanup()

    def _db_path(self):
        return self.store.path

    def _set_worker_ready(self, worker_key, seconds_ago=999):
        import sqlite3
        from datetime import datetime, timedelta
        moment = (datetime.now() - timedelta(seconds=seconds_ago)).isoformat(timespec="seconds")
        with sqlite3.connect(self._db_path()) as conn:
            conn.execute(
                "UPDATE farm_workers SET ready_at = ? WHERE account_id = ? AND worker_key = ?",
                (moment, self.account["id"], worker_key),
            )

    def test_encounter_hire_and_collect(self):
        aid = self.account["id"]
        # streak 5 の正解でタロウに出会う
        for i in range(5):
            self.store.record("算数", 1, "calc_add", f"1+{i}", True, "2", "2", aid)
        encounters = self.store.check_worker_encounters(aid, correct=True, streak=5)
        keys = [e["worker_key"] for e in encounters]
        self.assertIn("taro", keys)

        farm = self.store.get_farm(aid)
        taro = next(w for w in farm["workers"] if w["key"] == "taro")
        self.assertFalse(taro["hired"])

        # 雇用にはポイント+野菜が必要。野菜を足す
        import sqlite3
        with sqlite3.connect(self._db_path()) as conn:
            conn.execute(
                "INSERT INTO farm_inventory (account_id, resource, amount) VALUES (?, 'vegetable', 20) "
                "ON CONFLICT(account_id, resource) DO UPDATE SET amount = amount + 20",
                (aid,),
            )

        before_wallet = self.store.get_account(aid)["wallet"]
        farm = self.store.hire_worker(aid, "taro")
        after = self.store.get_account(aid)
        self.assertEqual(before_wallet - after["wallet"], 120)
        taro = next(w for w in farm["workers"] if w["key"] == "taro")
        self.assertTrue(taro["hired"])
        self.assertEqual(farm["inventory"]["vegetable"], 10)  # 20 - 10

        # まだ働き中は受け取れない
        with self.assertRaises(ValueError):
            self.store.collect_worker(aid, "taro")

        self._set_worker_ready("taro")
        farm = self.store.collect_worker(aid, "taro")
        self.assertEqual(farm["inventory"]["vegetable"], 22)  # 10 + 12

    def test_encounter_not_duplicated(self):
        aid = self.account["id"]
        for i in range(5):
            self.store.record("算数", 1, "calc_add", f"1+{i}", True, "2", "2", aid)
        first = self.store.check_worker_encounters(aid, correct=True, streak=5)
        second = self.store.check_worker_encounters(aid, correct=True, streak=5)
        first_keys = [e["worker_key"] for e in first]
        second_keys = [e["worker_key"] for e in second]
        self.assertIn("taro", first_keys)
        self.assertNotIn("taro", second_keys)

    def test_hire_requires_meeting(self):
        aid = self.account["id"]
        with self.assertRaises(ValueError):
            self.store.hire_worker(aid, "taro")


class FarmTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = ProgressStore(os.path.join(self.tmp.name, "farm.sqlite3"))
        self.account = self.store.create_account("のうじょう", "1234")
        self.store.add_points(self.account["id"], "テスト", 1000)

    def tearDown(self):
        self.tmp.cleanup()

    def _db_path(self):
        return self.store.path

    def _set_plot_time(self, plot, seconds_ago):
        import sqlite3
        from datetime import datetime, timedelta
        moment = (datetime.now() - timedelta(seconds=seconds_ago)).isoformat(timespec="seconds")
        with sqlite3.connect(self._db_path()) as conn:
            conn.execute(
                "UPDATE farm_plots SET planted_at = ? WHERE account_id = ? AND plot_index = ?",
                (moment, self.account["id"], plot),
            )

    def _set_animal_ready(self, seconds_ago=999):
        import sqlite3
        from datetime import datetime, timedelta
        moment = (datetime.now() - timedelta(seconds=seconds_ago)).isoformat(timespec="seconds")
        with sqlite3.connect(self._db_path()) as conn:
            conn.execute("UPDATE farm_animals SET ready_at = ? WHERE account_id = ?", (moment, self.account["id"]))

    def _set_gather_ready(self, spot, seconds_ago=999):
        import sqlite3
        from datetime import datetime, timedelta
        moment = (datetime.now() - timedelta(seconds=seconds_ago)).isoformat(timespec="seconds")
        with sqlite3.connect(self._db_path()) as conn:
            conn.execute(
                "INSERT INTO farm_gathers (account_id, spot, ready_at) VALUES (?, ?, ?) "
                "ON CONFLICT(account_id, spot) DO UPDATE SET ready_at = excluded.ready_at",
                (self.account["id"], spot, moment),
            )

    def test_plant_and_harvest_gives_food(self):
        account_id = self.account["id"]
        data = self.store.plant(account_id, 0, "cabbage")
        self.assertEqual(data["account"]["wallet"], 990)
        self.assertEqual(data["plots"][0]["crop"], "cabbage")
        self.assertFalse(data["plots"][0]["ready"])

        self._set_plot_time(0, 60)
        data = self.store.harvest(account_id, 0)
        # お金(ポイント)は勉強で貯める。収穫は野菜を増やす
        self.assertEqual(data["account"]["wallet"], 990)
        self.assertEqual(data["account"]["total_points"], 1000)
        self.assertEqual(data["inventory"]["vegetable"], 8)
        self.assertIsNone(data["plots"][0]["crop"])

    def test_animal_buy_and_collect_gives_food(self):
        account_id = self.account["id"]
        data = self.store.buy_animal(account_id, "chicken")
        self.assertEqual(data["account"]["wallet"], 920)
        self.assertEqual(len(data["animals"]), 1)
        animal = data["animals"][0]
        self.assertTrue(animal["nickname"])
        self.assertIn(animal["personality"], {"genki", "otonashii", "kuishinbo", "nonbiri", "nakayoshi"})
        self.assertEqual(animal["bond"], 0)
        self.assertEqual(animal["fullness"], 0)

        # 畑の収穫物を与えると満腹度が上がり、生産できる
        import sqlite3
        conn = sqlite3.connect(self.store.path)
        try:
            conn.execute("INSERT OR REPLACE INTO farm_inventory (account_id, resource, amount) VALUES (?, 'vegetable', 5)", (account_id,))
            conn.commit()
        finally:
            conn.close()
        animal_id = data["animals"][0]["id"]
        data = self.store.feed_animal(account_id, animal_id, "vegetable", 1)
        self.assertGreater(data["animals"][0]["fullness"], 0)
        with self.assertRaises(ValueError):
            self.store.collect_animal(account_id, animal_id)
        data = self.store.feed_animal(account_id, animal_id, "vegetable", 2)
        self.assertTrue(data["animals"][0]["ready"])
        data = self.store.collect_animal(account_id, animal_id)
        self.assertEqual(data["account"]["wallet"], 920)
        self.assertIn("event", data)
        bonus = data["event"]["bonus_yield"]
        self.assertGreaterEqual(data["inventory"]["egg"], 10)
        self.assertEqual(data["inventory"]["egg"], 10 + bonus)
        collected = data["animals"][0]
        self.assertGreaterEqual(collected["bond"], 1)
        self.assertTrue(collected["last_event"])

    def test_gather_materials(self):
        account_id = self.account["id"]
        data = self.store.gather(account_id, "forest")
        self.assertEqual(data["inventory"]["wood"], 6)
        with self.assertRaises(ValueError):
            self.store.gather(account_id, "forest")
        self._set_gather_ready("forest")
        data = self.store.gather(account_id, "forest")
        self.assertEqual(data["inventory"]["wood"], 12)

        # 上級こうみゃくは道具が必要
        with self.assertRaises(ValueError):
            self.store.gather(account_id, "coal_mine")
        import sqlite3
        conn = sqlite3.connect(self.store.path)
        try:
            conn.execute("INSERT OR REPLACE INTO farm_inventory (account_id, resource, amount) VALUES (?, 'wood', 20)", (account_id,))
            conn.execute("INSERT OR REPLACE INTO farm_inventory (account_id, resource, amount) VALUES (?, 'stone', 20)", (account_id,))
            conn.execute("INSERT OR REPLACE INTO farm_inventory (account_id, resource, amount) VALUES (?, 'iron', 20)", (account_id,))
            conn.commit()
        finally:
            conn.close()
        self.store.buy_tool(account_id, "pickaxe")
        self.store.buy_tool(account_id, "steel_pickaxe")
        self._set_gather_ready("coal_mine")
        self._set_gather_ready("iron_mine")
        data = self.store.gather(account_id, "coal_mine")
        data = self.store.gather(account_id, "iron_mine")
        self.assertEqual(data["inventory"]["coal"], 4)
        self.assertEqual(data["inventory"]["iron"], 18)  # 20 - 5(steel_pickaxe) + 3

    def test_tool_progression_and_actions(self):
        account_id = self.account["id"]
        import sqlite3
        conn = sqlite3.connect(self.store.path)
        try:
            conn.execute("INSERT OR REPLACE INTO farm_inventory (account_id, resource, amount) VALUES (?, 'wood', 30)", (account_id,))
            conn.execute("INSERT OR REPLACE INTO farm_inventory (account_id, resource, amount) VALUES (?, 'stone', 20)", (account_id,))
            conn.execute("INSERT OR REPLACE INTO farm_inventory (account_id, resource, amount) VALUES (?, 'iron', 20)", (account_id,))
            conn.commit()
        finally:
            conn.close()
        # 次グレードは前提が必要
        with self.assertRaises(ValueError):
            self.store.buy_tool(account_id, "hammer")
        # prereqなしで買える
        data = self.store.buy_tool(account_id, "axe")
        self.assertTrue(any(t["key"] == "axe" and t["owned"] for t in data["tools"]))
        data = self.store.buy_tool(account_id, "hammer")
        self.assertTrue(any(t["key"] == "hammer" and t["owned"] for t in data["tools"]))
        # 道具アクション
        before_wood = data["inventory"]["wood"]
        data = self.store.use_tool_action(account_id, "chop_bonus")
        self.assertEqual(data["inventory"]["wood"], before_wood + 4)
        before_iron = data["inventory"]["iron"]
        data = self.store.use_tool_action(account_id, "craft_bundle")
        self.assertEqual(data["inventory"]["iron"], before_iron + 1)

    def test_workshop_build_and_blueprint_development(self):
        account_id = self.account["id"]
        import sqlite3
        with sqlite3.connect(self.store.path) as conn:
            for key, amount in (("wood", 60), ("stone", 40), ("iron", 20), ("coal", 10)):
                conn.execute(
                    "INSERT OR REPLACE INTO farm_inventory (account_id, resource, amount) VALUES (?, ?, ?)",
                    (account_id, key, amount),
                )

        # 工房が無いと開発できない
        with self.assertRaises(ValueError):
            self.store.develop_tool(account_id, "power_axe")

        data = self.store.buy_building(account_id, "workshop")
        self.assertTrue(data["workshop_built"])
        self.assertTrue(any(b["key"] == "workshop" for b in data["buildings"]))
        blueprint = next(b for b in data["blueprints"] if b["key"] == "power_axe")
        self.assertFalse(blueprint["owned"])
        self.assertFalse(blueprint["prereq_met"])

        # 前提道具が無いと開発できない
        with self.assertRaises(ValueError):
            self.store.develop_tool(account_id, "power_axe")
        self.store.buy_tool(account_id, "axe")

        data = self.store.develop_tool(account_id, "power_axe")
        developed = next(b for b in data["blueprints"] if b["key"] == "power_axe")
        self.assertTrue(developed["owned"])
        self.assertIn("🔧", data["event"]["message"])

        before_wood = data["inventory"]["wood"]
        data = self.store.use_tool_action(account_id, "chop_many")
        self.assertEqual(data["inventory"]["wood"], before_wood + 12)

        with self.assertRaises(ValueError):
            self.store.develop_tool(account_id, "power_axe")

    def test_boat_and_skill_unlocked_blueprints(self):
        account_id = self.account["id"]
        import sqlite3
        with sqlite3.connect(self.store.path) as conn:
            for key, amount in (("wood", 100), ("stone", 80), ("iron", 10)):
                conn.execute(
                    "INSERT OR REPLACE INTO farm_inventory (account_id, resource, amount) VALUES (?, ?, ?)",
                    (account_id, key, amount),
                )
        self.store.buy_building(account_id, "workshop")

        # ボートは工房の設計図。作ると湖に入れるようになる。
        data = self.store.develop_tool(account_id, "boat")
        boat = next(b for b in data["blueprints"] if b["key"] == "boat")
        self.assertTrue(boat["owned"])
        self.assertIn("湖", boat["unlock_label"])

        # スキル Lv.3 で設計図がひらく。足りないうちは開発できない。
        compass = next(b for b in data["blueprints"] if b["key"] == "math_compass")
        self.assertEqual(compass["required_skill"], "math")
        self.assertEqual(compass["required_skill_level"], 3)
        self.assertFalse(compass["skill_met"])
        with self.assertRaises(ValueError):
            self.store.develop_tool(account_id, "math_compass")

        for _ in range(7):
            gain = self.store.add_skill_xp(account_id, "math", correct=True)
        self.assertEqual(gain["after_level"], 3)
        data = self.store.develop_tool(account_id, "math_compass")
        self.assertTrue(next(b for b in data["blueprints"] if b["key"] == "math_compass")["owned"])

        # 育ち中の畑をまとめて調べられる
        data = self.store.plant(account_id, 0, "strawberry")
        before_remaining = data["plots"][0]["remaining"]
        data = self.store.use_tool_action(account_id, "field_survey")
        self.assertLess(data["plots"][0]["remaining"], before_remaining)

        # 国語スキルでも別の設計図がひらく
        for _ in range(7):
            gain = self.store.add_skill_xp(account_id, "japanese", correct=True)
        self.assertEqual(gain["after_level"], 3)
        data = self.store.develop_tool(account_id, "story_book")
        self.assertTrue(next(b for b in data["blueprints"] if b["key"] == "story_book")["owned"])
        self.store.buy_animal(account_id, "chicken")
        data = self.store.use_tool_action(account_id, "story_time")
        self.assertEqual(data["animals"][0]["bond"], 2)

    def test_expand_and_insufficient_points(self):
        account_id = self.account["id"]
        data = self.store.expand_farm(account_id)
        self.assertEqual(data["farm"]["unlocked_plots"], 12)
        self.assertEqual(data["account"]["wallet"], 850)

        poor = self.store.create_account("びんぼう", "1234")
        with self.assertRaises(ValueError):
            self.store.plant(poor["id"], 0, "cabbage")


class FishingTests(unittest.TestCase):
    class FixedRng:
        """釣りの判定をテストで固定するための疑似乱数。"""

        def __init__(self, values):
            self.values = list(values)
            self.index = 0

        def random(self):
            value = self.values[min(self.index, len(self.values) - 1)]
            self.index += 1
            return value

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = ProgressStore(os.path.join(self.tmp.name, "fishing.sqlite3"))
        self.account = self.store.create_account("つりびと", "1234")
        self.aid = self.account["id"]

    def tearDown(self):
        self.tmp.cleanup()

    def _connect(self):
        import sqlite3
        conn = sqlite3.connect(self.store.path)
        conn.row_factory = sqlite3.Row
        return conn

    def _set_ready(self, spot, seconds_ago=999):
        from datetime import datetime, timedelta
        moment = (datetime.now() - timedelta(seconds=seconds_ago)).isoformat(timespec="seconds")
        conn = self._connect()
        try:
            conn.execute(
                "INSERT INTO farm_fishing (account_id, spot, ready_at) VALUES (?, ?, ?) "
                "ON CONFLICT(account_id, spot) DO UPDATE SET ready_at = excluded.ready_at",
                (self.aid, spot, moment),
            )
            conn.commit()
        finally:
            conn.close()

    def _give(self, resource, amount):
        conn = self._connect()
        try:
            conn.execute(
                "INSERT INTO farm_inventory (account_id, resource, amount) VALUES (?, ?, ?) "
                "ON CONFLICT(account_id, resource) DO UPDATE SET amount = amount + excluded.amount",
                (self.aid, resource, amount),
            )
            conn.commit()
        finally:
            conn.close()

    def test_profile_and_roll_depend_on_subject_skills(self):
        from study_app import farm as farm_catalog
        beginner = farm_catalog.fishing_profile(1, 1)
        master = farm_catalog.fishing_profile(5, 5)
        self.assertEqual(beginner["power"], 2)
        self.assertEqual(beginner["success_rate"], 0.5)
        self.assertEqual(beginner["yield_bonus"], 0)
        self.assertEqual(master["power"], 10)
        self.assertGreater(master["success_rate"], beginner["success_rate"])
        self.assertEqual(master["yield_bonus"], 4)
        self.assertGreater(master["big_fish_rate"], beginner["big_fish_rate"])

        spot = farm_catalog.FISHING_SPOTS["river"]
        low = farm_catalog.roll_fishing(beginner, spot, rng=self.FixedRng([0.1, 0.9]))
        high = farm_catalog.roll_fishing(master, spot, rng=self.FixedRng([0.1, 0.1]))
        missed = farm_catalog.roll_fishing(beginner, spot, rng=self.FixedRng([0.9, 0.1]))
        self.assertTrue(low["success"])
        self.assertEqual(low["fish"], 2)
        self.assertEqual(low["big_fish"], 0)
        self.assertEqual(high["big_fish"], 2)
        self.assertGreater(high["fish"], low["fish"])
        self.assertFalse(missed["success"])
        self.assertEqual(missed["fish"], 0)

    def test_catch_uses_skills_and_waits_before_next_cast(self):
        self._set_ready("river")
        data = self.store.fishing(self.aid, "river", rng=self.FixedRng([0.1, 0.9]))
        result = data["fishing_result"]
        self.assertTrue(result["success"])
        self.assertEqual(result["rank"], 1)
        self.assertEqual(data["inventory"].get("fish", 0), 2)
        river = next(f for f in data["fishing"] if f["key"] == "river")
        self.assertFalse(river["ready"])
        self.assertGreater(river["remaining"], 0)
        with self.assertRaises(ValueError):
            self.store.fishing(self.aid, "river")

        for _ in range(7):
            self.store.add_skill_xp(self.aid, "math", correct=True)
            self.store.add_skill_xp(self.aid, "japanese", correct=True)
        data = self.store.get_farm(self.aid)
        self.assertEqual(data["fishing_profile"]["power"], 6)
        self.assertGreater(data["fishing_profile"]["success_rate"], 0.5)

        self._set_ready("river")
        data = self.store.fishing(self.aid, "river", rng=self.FixedRng([0.1, 0.1]))
        result = data["fishing_result"]
        self.assertEqual(result["power"], 6)
        self.assertEqual(result["big_fish"], 1)
        self.assertEqual(data["inventory"]["fish"], 2 + 3)
        self.assertEqual(data["inventory"]["big_fish"], 1)

    def test_lake_needs_boat_only_when_fishing_from_it(self):
        with self.assertRaises(ValueError):
            self.store.fishing(self.aid, "lake", on_boat=True)

        # ボートなしでも湖の岸からは釣れる
        self._set_ready("lake")
        data = self.store.fishing(self.aid, "lake", rng=self.FixedRng([0.1, 0.9]))
        self.assertFalse(data["fishing_result"]["on_boat"])
        self.assertEqual(data["inventory"].get("fish", 0), 3)

        conn = self._connect()
        try:
            conn.execute(
                "INSERT INTO farm_tools (account_id, tool_key, acquired_at) "
                "VALUES (?, 'boat', datetime('now','localtime'))",
                (self.aid,),
            )
            conn.commit()
        finally:
            conn.close()
        self._set_ready("lake")
        data = self.store.fishing(self.aid, "lake", on_boat=True, rng=self.FixedRng([0.1, 0.9]))
        self.assertTrue(data["fishing_result"]["on_boat"])
        self.assertEqual(data["inventory"].get("fish", 0), 7)  # 3 + (3 + ボート1)

    def test_fish_is_food_feed_material_and_animal_feed(self):
        from datetime import datetime
        self.store.get_farm(self.aid)  # farm_state 行を作る
        self._give("fish", 5)
        conn = self._connect()
        try:
            conn.execute(
                "UPDATE farm_state SET hunger = 100, hunger_updated_at = ? WHERE account_id = ?",
                (datetime.now().isoformat(timespec="seconds"), self.aid),
            )
            conn.commit()
        finally:
            conn.close()

        data = self.store.eat(self.aid, "fish", 1)
        self.assertEqual(data["farm"]["hunger"], 82)
        self.assertEqual(data["inventory"]["fish"], 4)

        data = self.store.convert_to_feed(self.aid, "fish", 1)
        self.assertEqual(data["inventory"]["fish"], 3)
        self.assertEqual(data["inventory"]["feed"], 3)

        self.store.add_points(self.aid, "テスト", 1000)
        animal = self.store.buy_animal(self.aid, "chicken")["animals"][0]
        data = self.store.feed_animal(self.aid, animal["id"], "fish", 1)
        self.assertEqual(data["inventory"]["fish"], 2)
        self.assertGreater(data["animals"][0]["fullness"], 0)


class CookingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = ProgressStore(os.path.join(self.tmp.name, "cooking.sqlite3"))
        self.account = self.store.create_account("りょうり", "1234")
        self.aid = self.account["id"]

    def tearDown(self):
        self.tmp.cleanup()

    def _connect(self):
        import sqlite3
        conn = sqlite3.connect(self.store.path)
        conn.row_factory = sqlite3.Row
        return conn

    def _give(self, resource, amount):
        conn = self._connect()
        try:
            conn.execute(
                "INSERT INTO farm_inventory (account_id, resource, amount) VALUES (?, ?, ?) "
                "ON CONFLICT(account_id, resource) DO UPDATE SET amount = amount + excluded.amount",
                (self.aid, resource, amount),
            )
            conn.commit()
        finally:
            conn.close()

    def _meet(self, worker_key="taro"):
        for i in range(5):
            self.store.record("算数", 1, "calc_add", f"1+{i}", True, "2", "2", self.aid)
        self.store.check_worker_encounters(self.aid, correct=True, streak=5)

    def _set_hunger(self, value):
        from datetime import datetime
        self.store.get_farm(self.aid)  # farm_state 行を作る
        conn = self._connect()
        try:
            conn.execute(
                "UPDATE farm_state SET hunger = ?, hunger_updated_at = ? WHERE account_id = ?",
                (value, datetime.now().isoformat(timespec="seconds"), self.aid),
            )
            conn.commit()
        finally:
            conn.close()

    def _set_bond(self, worker_key, value):
        conn = self._connect()
        try:
            conn.execute(
                "UPDATE farm_workers SET bond = ? WHERE account_id = ? AND worker_key = ?",
                (value, self.aid, worker_key),
            )
            conn.commit()
        finally:
            conn.close()

    def _set_worker_ready(self, worker_key):
        from datetime import datetime, timedelta
        moment = (datetime.now() - timedelta(seconds=999)).isoformat(timespec="seconds")
        conn = self._connect()
        try:
            conn.execute(
                "UPDATE farm_workers SET ready_at = ? WHERE account_id = ? AND worker_key = ?",
                (moment, self.aid, worker_key),
            )
            conn.commit()
        finally:
            conn.close()

    def test_catalog_defines_dishes_and_relationships(self):
        from study_app import farm as farm_catalog
        catalog = farm_catalog.catalog()
        dish_keys = [dish["key"] for dish in catalog["dishes"]]
        self.assertIn("vegetable_soup", dish_keys)
        self.assertIn("big_fish_stew", dish_keys)
        self.assertEqual([level["bond"] for level in catalog["relationship_levels"]], [0, 3, 6, 10])
        self.assertEqual(farm_catalog.relationship_title(10), "たいせつな とも")
        self.assertEqual(farm_catalog.relationship_info(3)["yield_bonus"], 10)
        soup = farm_catalog.RESOURCE_META["vegetable_soup"]
        self.assertEqual(soup["category"], "dish")
        self.assertEqual(soup["feed_value"], 0)  # 料理は飼料にできない
        self.assertGreater(soup["eat_value"], 0)

    def test_cook_consumes_ingredients_and_adds_exp(self):
        before_exp = self.store.get_farm(self.aid)["farm"]["exp"]
        self._give("vegetable", 4)
        data = self.store.cook(self.aid, "vegetable_soup", 2)
        self.assertEqual(data["inventory"]["vegetable"], 0)
        self.assertEqual(data["inventory"]["vegetable_soup"], 2)
        self.assertEqual(data["farm"]["exp"], before_exp + 8)  # cook_exp 4 × 2
        self.assertIn("野菜スープ", data["event"]["message"])
        with self.assertRaises(ValueError):
            self.store.cook(self.aid, "vegetable_soup")

    def test_dish_eating_gives_hunger_exp_and_skill_xp(self):
        from study_app import farm as farm_catalog
        self._give("study_omurice", 1)
        self._set_hunger(100)
        before_exp = self.store.get_farm(self.aid)["farm"]["exp"]
        before_skills = self.store.get_skills(self.aid)
        data = self.store.eat(self.aid, "study_omurice", 1)
        self.assertEqual(data["farm"]["hunger"], 100 - farm_catalog.DISHES["study_omurice"]["effects"]["hunger"])
        self.assertEqual(data["farm"]["exp"], before_exp + 10)
        skills = data["skills"]
        self.assertEqual(skills["math"]["xp"], before_skills["math"]["xp"] + 1)
        self.assertEqual(skills["japanese"]["xp"], before_skills["japanese"]["xp"] + 1)
        self.assertEqual(data["inventory"]["study_omurice"], 0)

    def test_dish_can_deepen_resident_bond(self):
        self._meet()
        self._give("milky_pudding", 1)
        data = self.store.eat(self.aid, "milky_pudding", 1)
        taro = next(w for w in data["workers"] if w["key"] == "taro")
        self.assertEqual(taro["bond"], 1)
        self.assertEqual(data["farm"]["exp"], 6)

    def test_gift_requires_encounter_and_rewards_favorite(self):
        self._give("vegetable", 3)
        with self.assertRaises(ValueError):
            self.store.gift_worker(self.aid, "taro", "vegetable")

        self._meet()
        data = self.store.gift_worker(self.aid, "taro", "vegetable", 1)
        taro = next(w for w in data["workers"] if w["key"] == "taro")
        self.assertEqual(taro["bond"], 4)  # gift_value 2 + 好物 2
        self.assertEqual(taro["relationship_name"], "なじみ")
        self.assertEqual(data["inventory"]["vegetable"], 2)
        self.assertTrue(data["event"]["favorite"])

        data = self.store.gift_worker(self.aid, "taro", "vegetable", 1)
        taro = next(w for w in data["workers"] if w["key"] == "taro")
        self.assertEqual(taro["bond"], 8)
        self.assertEqual(taro["relationship_name"], "ともだち")

        with self.assertRaises(ValueError):
            self.store.gift_worker(self.aid, "taro", "wood")

    def test_relationship_boosts_worker_yield_and_shortens_interval(self):
        self.store.add_points(self.aid, "テスト", 1000)
        self._meet()
        self._set_bond("taro", 6)
        self._give("vegetable", 10)
        data = self.store.hire_worker(self.aid, "taro")
        taro = next(w for w in data["workers"] if w["key"] == "taro")
        self.assertEqual(taro["yield_bonus"], 20)
        self.assertEqual(taro["interval_cut"], 10)
        self._set_worker_ready("taro")
        data = self.store.collect_worker(self.aid, "taro")
        self.assertEqual(data["inventory"]["vegetable"], 14)  # 雇用で10消費 → round(12*1.2) を得る
        self.assertIn("20%", data["event"]["message"])


class WeatherVisitorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = ProgressStore(os.path.join(self.tmp.name, "weather.sqlite3"))
        self.account = self.store.create_account("おてんき", "1234")
        self.aid = self.account["id"]
        self.store.add_points(self.aid, "テスト", 1000)

    def tearDown(self):
        self.tmp.cleanup()

    def _connect(self):
        import sqlite3
        conn = sqlite3.connect(self.store.path)
        conn.row_factory = sqlite3.Row
        return conn

    def _give(self, resource, amount):
        conn = self._connect()
        try:
            conn.execute(
                "INSERT INTO farm_inventory (account_id, resource, amount) VALUES (?, ?, ?) "
                "ON CONFLICT(account_id, resource) DO UPDATE SET amount = amount + excluded.amount",
                (self.aid, resource, amount),
            )
            conn.commit()
        finally:
            conn.close()

    def test_weather_is_daily_and_in_catalog(self):
        from study_app import farm as farm_catalog
        first = farm_catalog.weather_for(self.aid, "2026-11-29")
        again = farm_catalog.weather_for(self.aid, "2026-11-29")
        self.assertEqual(first["key"], again["key"])
        self.assertIn(first["key"], farm_catalog.WEATHERS)
        keys = [w["key"] for w in farm_catalog.catalog()["weather"]]
        self.assertEqual(set(keys), set(farm_catalog.WEATHERS))
        catalog = farm_catalog.catalog()
        self.assertEqual(catalog["bond_max"], 10)
        self.assertEqual(catalog["follow_bond"], 8)
        self.assertEqual(catalog["gift_bond_daily_cap"], 2)

        data = self.store.get_farm(self.aid)
        self.assertIn(data["weather"]["key"], keys)
        self.assertTrue(data["weather"]["date"])
        self.assertIn("grow_factor", data["weather"])
        again = self.store.get_farm(self.aid)
        self.assertEqual(again["weather"]["key"], data["weather"]["key"])
        self.assertEqual(len(data["visitors"]), 1)
        visitor = data["visitors"][0]
        self.assertIn(visitor["key"], farm_catalog.ANIMALS)
        self.assertTrue(visitor["nickname"])
        self.assertFalse(visitor["can_invite"])

    def test_gift_visitor_grows_friendship_gradually_and_invite(self):
        from study_app import farm as farm_catalog
        self._give("vegetable", 6)
        data = self.store.get_farm(self.aid)
        visitor = data["visitors"][0]
        weather = data["weather"]
        animal_def = farm_catalog.ANIMALS[visitor["key"]]
        favorite = ("vegetable" in animal_def.get("favorite_food", [])
                    or visitor["favorite_gift"] == "vegetable")
        raw = 1 + (1 if favorite else 0) + int(weather.get("friendship_bonus", 0))
        expected = min(farm_catalog.GIFT_BOND_DAILY_CAP, raw)

        data = self.store.gift_visitor(self.aid, visitor["id"], "vegetable", 1)
        gifted = data["visitors"][0]
        self.assertEqual(gifted["bond"], expected)
        self.assertEqual(data["inventory"]["vegetable"], 5)
        self.assertEqual(data["event"]["bond_gain"], expected)
        self.assertEqual(data["event"]["gift_bond_left"], farm_catalog.GIFT_BOND_DAILY_CAP - expected)
        self.assertTrue(data["event"]["favorite"] == favorite)

        left = farm_catalog.GIFT_BOND_DAILY_CAP - expected
        if left:
            data = self.store.gift_visitor(self.aid, visitor["id"], "vegetable", 1)
            self.assertEqual(data["visitors"][0]["bond"], farm_catalog.GIFT_BOND_DAILY_CAP)
        with self.assertRaises(ValueError):
            self.store.gift_visitor(self.aid, visitor["id"], "vegetable", 1)

        with self.assertRaises(ValueError):
            self.store.invite_visitor(self.aid, visitor["id"])

        conn = self._connect()
        try:
            conn.execute("UPDATE farm_visitors SET bond = 10 WHERE id = ?", (visitor["id"],))
            conn.commit()
        finally:
            conn.close()

        data = self.store.invite_visitor(self.aid, visitor["id"])
        self.assertEqual(len(data["animals"]), 1)
        self.assertEqual(len(data["visitors"]), 1)
        self.assertNotEqual(data["visitors"][0]["id"], visitor["id"])
        self.assertEqual(data["animals"][0]["bond"], 10)
        self.assertEqual(data["animals"][0]["nickname"], visitor["nickname"])

    def test_bond_is_capped_per_day_and_animal_can_follow(self):
        from study_app import farm as farm_catalog
        self._give("vegetable", 10)
        animal = self.store.buy_animal(self.aid, "chicken")["animals"][0]
        data = self.store.gift_animal(self.aid, animal["id"], "vegetable", 5)
        gifted = data["animals"][0]
        self.assertLessEqual(data["event"]["bond_gain"], farm_catalog.GIFT_BOND_DAILY_CAP)
        self.assertEqual(gifted["bond"], data["event"]["bond_gain"])
        self.assertFalse(gifted["can_follow"])
        self.assertEqual(data["inventory"]["vegetable"], 5)
        with self.assertRaises(ValueError):
            self.store.gift_animal(self.aid, animal["id"], "vegetable", 1)

        conn = self._connect()
        try:
            conn.execute(
                "UPDATE farm_animals SET bond = ?, bond_gift_date = ? WHERE id = ?",
                (farm_catalog.FOLLOW_BOND - 2, "2000-01-01", animal["id"]),
            )
            conn.commit()
        finally:
            conn.close()

        data = self.store.gift_animal(self.aid, animal["id"], "vegetable", 1)
        followed = data["animals"][0]
        self.assertEqual(followed["bond"], farm_catalog.FOLLOW_BOND)
        self.assertTrue(followed["can_follow"])
        self.assertTrue(data["event"]["can_follow"])

    def test_dish_can_be_gifted_to_owned_animal(self):
        self._give("milky_pudding", 1)
        animal = self.store.buy_animal(self.aid, "chicken")["animals"][0]
        data = self.store.gift_animal(self.aid, animal["id"], "milky_pudding", 1)
        self.assertEqual(data["inventory"]["milky_pudding"], 0)
        self.assertEqual(data["animals"][0]["bond"], 1)
        self.assertEqual(data["event"]["bond_gain"], 1)
        with self.assertRaises(ValueError):
            self.store.gift_animal(self.aid, animal["id"], "wood", 1)

    def test_yellow_bird_is_rare_visitor_and_can_join_ranch(self):
        from study_app import farm as farm_catalog
        # ??????????????????????????????
        self.assertIn("yellow_bird", farm_catalog.ANIMALS)
        bird = farm_catalog.ANIMALS["yellow_bird"]
        self.assertTrue(bird.get("encounter_only"))
        self.assertLess(int(bird.get("visitor_weight", 10)), 10)
        with self.assertRaises(ValueError):
            self.store.buy_animal(self.aid, "yellow_bird")

        # ??????????????????????????
        found = None
        for day in range(1, 120):
            date = f"2026-01-{day % 28 + 1:02d}"
            picked = farm_catalog.roll_visitor(self.aid, "sunny", set(), date)
            if picked["animal"] == "yellow_bird":
                found = picked
                break
        self.assertIsNotNone(found, "yellow_bird should appear occasionally")
        self.assertEqual(found["favorite"], bird["favorite_gift"])

        # ?????????????????????
        conn = self._connect()
        try:
            conn.execute(
                "INSERT INTO farm_visitors (account_id, animal, nickname, personality, favorite, greeting, bond, appeared_on, last_gift_at) "
                "VALUES (?, 'yellow_bird', '??', 'genki', ?, '?????', 10, '2026-04-01', NULL)",
                (self.aid, bird["favorite_gift"]),
            )
            visitor_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
            conn.commit()
        finally:
            conn.close()

        data = self.store.invite_visitor(self.aid, visitor_id)
        self.assertTrue(any(a["key"] == "yellow_bird" and a["nickname"] == "??" for a in data["animals"]))
        joined = [a for a in data["animals"] if a["key"] == "yellow_bird"][0]
        self.assertEqual(joined["bond"], 10)
        self.assertEqual(joined["product"], "??????")

class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import study_app.main as main
        cls._tmp = tempfile.TemporaryDirectory()
        main.store = ProgressStore(os.path.join(cls._tmp.name, "test.sqlite3"))
        cls.main = main

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def _new_account(self, nickname="テスト"):
        from study_app.models import AccountCreate
        return self.main.create_account(AccountCreate(nickname=nickname, pin="1234"))

    def test_account_endpoints(self):
        from study_app.models import LoginRequest
        account = self._new_account("あかり")
        self.assertEqual(self.main.get_account(account["id"])["nickname"], "あかり")
        logged = self.main.login(account["id"], LoginRequest(pin="1234"))
        self.assertEqual(logged["id"], account["id"])
        self.assertTrue(self.main.get_account_progress(account["id"])["account"])

    def test_quiz_answer_points_flow(self):
        from study_app.models import AnswerRequest, QuizRequest
        account = self._new_account("ポイント")
        created = self.main.create_quiz(QuizRequest(
            grade=2, subject="math", topics=["multiplication"], count=3, account_id=account["id"]
        ))
        self.assertEqual(created["total"], 3)
        first = created["questions"][0]
        result = self.main.answer(created["quiz_id"], AnswerRequest(question_id=first["id"], answer="0"))
        self.assertIn("correct", result)
        self.assertGreaterEqual(result["earned"], 2)
        self.assertGreater(result["account"]["total_points"], 0)
        self.assertEqual(self.main.quiz_result(created["quiz_id"])["answered"], 1)
        self.assertEqual(self.main.get_progress(account["id"])["summary"]["total"], 1)

        duplicate = self.main.answer(created["quiz_id"], AnswerRequest(question_id=first["id"], answer="0"))
        self.assertEqual(duplicate["earned"], 0)

    def test_challenge_multiplier_by_age(self):
        from study_app.models import AnswerRequest, QuizRequest

        def first_correct_earned(age, grade):
            account = self.main.store.create_account(f"チャレンジ{age}-{grade}", "1234", age=age)
            created = self.main.create_quiz(QuizRequest(
                grade=grade, subject="math", topics=[], count=3, account_id=account["id"]
            ))
            first = created["questions"][0]
            correct_answer = self.main._get_quiz(created["quiz_id"])["questions"][first["id"]].answer
            result = self.main.answer(
                created["quiz_id"], AnswerRequest(question_id=first["id"], answer=correct_answer)
            )
            return created["challenge"], result

        # 8さい = 想定 小2。小5は 3学年上なので +50%
        high, high_result = first_correct_earned(8, 5)
        self.assertEqual(high["expected_grade"], 2)
        self.assertEqual(high["multiplier"], 1.5)
        self.assertEqual(high["percent"], 50)
        self.assertEqual(high_result["earned"], 15)
        self.assertEqual(high_result["challenge"]["multiplier"], 1.5)

        # 12さい = 想定 小6。小1は 5学年下なので -40%
        low, low_result = first_correct_earned(12, 1)
        self.assertEqual(low["expected_grade"], 6)
        self.assertEqual(low["multiplier"], 0.6)
        self.assertEqual(low["percent"], -40)
        self.assertEqual(low_result["earned"], 6)

        # 同じ学年なら 通常どおり
        same, same_result = first_correct_earned(9, 3)
        self.assertEqual(same["multiplier"], 1.0)
        self.assertEqual(same_result["earned"], 10)

        # 年れい未設定は 通常どおり
        no_age = self._new_account("ねんれいなし")
        created = self.main.create_quiz(QuizRequest(
            grade=6, subject="math", topics=[], count=3, account_id=no_age["id"]
        ))
        self.assertFalse(created["challenge"]["active"])
        self.assertEqual(created["challenge"]["multiplier"], 1.0)

    def test_set_account_age_endpoint(self):
        from study_app.models import AccountAgeRequest
        account = self._new_account("あとから年れい")
        updated = self.main.set_account_age(account["id"], AccountAgeRequest(age=10))
        self.assertEqual(updated["age"], 10)
        cleared = self.main.set_account_age(account["id"], AccountAgeRequest(age=None))
        self.assertIsNone(cleared["age"])

    def test_daily_test_flow(self):
        from fastapi import HTTPException
        from study_app.models import DailyTestAnswerRequest, DailyTestStartRequest

        account = self._new_account("デイリーテスト")
        aid = account["id"]
        started = self.main.start_daily_test(DailyTestStartRequest(account_id=aid, grade=3, subject="math"))
        self.assertEqual(started["total"], 10)
        self.assertEqual(len(started["rivals"]), 5)
        self.assertEqual(started["subject_label"], "算数")

        test = self.main._get_daily_test(started["test_id"])
        result = None
        for question_id in test["order"]:
            question = test["questions"][question_id]
            result = self.main.answer_daily_test(
                started["test_id"], DailyTestAnswerRequest(question_id=question_id, answer=question.answer)
            )
        self.assertTrue(result["completed"])
        self.assertEqual(result["score"], 10)
        self.assertGreaterEqual(result["rank"], 1)
        self.assertLessEqual(result["rank"], 6)
        self.assertEqual(len(result["leaderboard"]), 6)
        self.assertEqual(sum(1 for entry in result["leaderboard"] if entry["is_user"]), 1)
        self.assertIn("reward", result)

        context = self.main.get_daily_tests(aid)
        self.assertFalse(context["can_take"])
        self.assertIsNotNone(context["today"])
        self.assertEqual(context["today"]["score"], 10)
        self.assertFalse(context["today"]["can_claim"])

        with self.assertRaises(HTTPException):
            self.main.start_daily_test(DailyTestStartRequest(account_id=aid, grade=3, subject="japanese"))

    def test_daily_test_reward_claim(self):
        from fastapi import HTTPException
        from study_app.models import DailyTestClaimRequest

        account = self._new_account("テスト報酬")
        aid = account["id"]
        yesterday = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
        saved = self.main.store.save_test_result(
            aid, yesterday, 4, "japanese", 7, 10, 140, 3,
            [{"key": "you", "name": account["nickname"], "rank": 3, "score": 7, "total": 10,
              "elapsed": 140, "is_user": True}],
            70, {"wood": 5, "vegetable": 5},
        )
        context = self.main.get_daily_tests(aid)
        pending = [item for item in context["pending"] if item["id"] == saved["id"]]
        self.assertEqual(len(pending), 1)
        self.assertTrue(pending[0]["can_claim"])

        before = self.main.store.get_account(aid)["total_points"]
        claimed = self.main.claim_daily_test(DailyTestClaimRequest(account_id=aid, result_id=saved["id"]))
        self.assertEqual(claimed["account"]["total_points"], before + 70)
        self.assertGreaterEqual(claimed["inventory"]["wood"], 5)
        self.assertEqual(claimed["reward"]["points"], 70)
        self.assertTrue(claimed["result"]["claimed"])

        with self.assertRaises(HTTPException):
            self.main.claim_daily_test(DailyTestClaimRequest(account_id=aid, result_id=saved["id"]))

    def test_quiz_answer_grows_subject_skill(self):
        from study_app.models import AnswerRequest, QuizRequest
        account = self._new_account("スキル")
        aid = account["id"]
        created = self.main.create_quiz(QuizRequest(
            grade=1, subject="japanese", topics=[], count=1, account_id=aid
        ))
        first = created["questions"][0]
        quiz = self.main._get_quiz(created["quiz_id"])
        correct_answer = quiz["questions"][first["id"]].answer

        result = self.main.answer(
            created["quiz_id"], AnswerRequest(question_id=first["id"], answer=correct_answer)
        )
        gain = result["skill_gain"]
        self.assertEqual(gain["subject"], "japanese")
        self.assertEqual(gain["gained"], 3)
        self.assertEqual(result["skills"]["japanese"]["xp"], 3)
        self.assertEqual(result["skills"]["math"]["xp"], 0)
        self.assertTrue(gain["after_level"] >= gain["before_level"])

        duplicate = self.main.answer(
            created["quiz_id"], AnswerRequest(question_id=first["id"], answer=correct_answer)
        )
        self.assertIsNone(duplicate["skill_gain"])
        self.assertEqual(duplicate["skills"]["japanese"]["xp"], 3)

    def test_wrong_pin_on_login(self):
        from fastapi import HTTPException
        from study_app.models import LoginRequest
        account = self._new_account("PIN確認")
        with self.assertRaises(HTTPException):
            self.main.login(account["id"], LoginRequest(pin="9999"))

    def test_taro_shop_buy_coal_and_iron(self):
        from fastapi import HTTPException
        from study_app.models import FarmShopBuyRequest
        account = self._new_account("たろうさんの店")
        aid = account["id"]
        self.main.store.add_points(aid, "テスト", 200)
        before = self.main.store.get_account(aid)["wallet"]

        catalog = self.main.get_farm(aid)["catalog"]
        self.assertEqual({item["key"] for item in catalog["shop"]}, {"coal", "iron"})
        data = self.main.farm_shop_buy(FarmShopBuyRequest(account_id=aid, resource="iron"))
        self.assertEqual(data["inventory"]["iron"], 1)
        self.assertEqual(data["account"]["wallet"], before - 60)
        self.assertEqual(data["account"]["total_points"], before)  # 累計ポイントは減らさない

        data = self.main.farm_shop_buy(FarmShopBuyRequest(account_id=aid, resource="coal", amount=2))
        self.assertEqual(data["inventory"]["coal"], 4)
        self.assertEqual(data["account"]["wallet"], before - 60 - 60)
        self.assertIn("石炭", data["event"]["message"])

        with self.assertRaises(HTTPException):  # 売っていない資材
            self.main.farm_shop_buy(FarmShopBuyRequest(account_id=aid, resource="wood"))
        poor = self._new_account("お店びんぼう")
        with self.assertRaises(HTTPException):  # ポイント不足
            self.main.farm_shop_buy(FarmShopBuyRequest(account_id=poor["id"], resource="iron"))

    def test_farm_endpoints(self):
        from fastapi import HTTPException
        from study_app.models import (
            FarmAccountRequest, FarmAnimalBuyRequest, FarmBuildingRequest,
            FarmCollectRequest, FarmGatherRequest, FarmHarvestRequest, FarmPlantRequest,
        )
        account = self._new_account("農場API")
        account_id = account["id"]
        self.main.store.add_points(account_id, "テスト", 2000)
        starting_wallet = self.main.store.get_account(account_id)["wallet"]

        data = self.main.get_farm(account_id)
        self.assertEqual(data["farm"]["unlocked_plots"], 9)
        self.assertEqual(len(data["catalog"]["crops"]), 4)
        self.assertIn("vegetable", data["inventory"])
        self.assertIn("feed", data["inventory"])
        self.assertEqual(len(data["gathers"]), 4)

        data = self.main.farm_plant(FarmPlantRequest(account_id=account_id, plot=0, crop="cabbage"))
        self.assertEqual(data["plots"][0]["crop"], "cabbage")
        with self.assertRaises(HTTPException):  # 育つ前は収穫できない
            self.main.farm_harvest(FarmHarvestRequest(account_id=account_id, plot=0))

        data = self.main.farm_buy_animal(FarmAnimalBuyRequest(account_id=account_id, animal="chicken"))
        self.assertEqual(len(data["animals"]), 1)
        with self.assertRaises(HTTPException):  # まだ産んでいない
            self.main.farm_collect_animal(FarmCollectRequest(account_id=account_id, animal_id=data["animals"][0]["id"]))

        # 建物はポイント+資材が必要
        import sqlite3
        with sqlite3.connect(self.main.store.path) as conn:
            conn.execute(
                "INSERT INTO farm_inventory (account_id, resource, amount) VALUES (?, 'wood', 40) "
                "ON CONFLICT(account_id, resource) DO UPDATE SET amount = amount + 40",
                (account_id,),
            )
        data = self.main.farm_buy_building(FarmBuildingRequest(account_id=account_id, building="barn"))
        self.assertEqual(data["buildings"][0]["count"], 1)
        data = self.main.farm_buy_building(FarmBuildingRequest(account_id=account_id, building="barn"))
        self.assertEqual(data["buildings"][0]["count"], 2)
        self.assertEqual(data["inventory"]["wood"], 10)  # 40 - 15 - 15

        data = self.main.farm_expand(FarmAccountRequest(account_id=account_id))
        self.assertEqual(data["farm"]["unlocked_plots"], 12)
        self.assertEqual(data["account"]["wallet"], starting_wallet - (10 + 80 + 200 * 2 + 150))

        # 採集: 資材は農場内で貯める（木材は建物で10残っている）
        data = self.main.farm_gather(FarmGatherRequest(account_id=account_id, spot="forest"))
        self.assertEqual(data["inventory"]["wood"], 16)
        with self.assertRaises(HTTPException):
            self.main.farm_gather(FarmGatherRequest(account_id=account_id, spot="forest"))

        poor = self._new_account("農場びんぼう")
        with self.assertRaises(HTTPException):
            self.main.farm_plant(FarmPlantRequest(account_id=poor["id"], plot=0, crop="cabbage"))

    def test_fishing_api(self):
        from fastapi import HTTPException
        from study_app.models import FarmFishRequest
        account = self._new_account("釣りAPI")
        aid = account["id"]

        data = self.main.get_farm(aid)
        self.assertEqual([s["key"] for s in data["fishing"]], ["river", "lake"])
        self.assertEqual(data["fishing_profile"]["power"], 2)
        self.assertEqual([s["key"] for s in data["catalog"]["fishing_spots"]], ["river", "lake"])

        data = self.main.farm_fish(FarmFishRequest(account_id=aid, spot="river"))
        self.assertIn("success", data["fishing_result"])
        self.assertIn("rank_name", data["fishing_result"])
        self.assertFalse(next(f for f in data["fishing"] if f["key"] == "river")["ready"])
        with self.assertRaises(HTTPException):  # クールダウン中
            self.main.farm_fish(FarmFishRequest(account_id=aid, spot="river"))
        with self.assertRaises(HTTPException):  # ボートなしで湖の上からは釣れない
            self.main.farm_fish(FarmFishRequest(account_id=aid, spot="lake", on_boat=True))

    def test_cooking_and_gift_api(self):
        from fastapi import HTTPException
        from study_app.models import FarmCookRequest, FarmEatRequest, FarmGiftRequest
        account = self._new_account("料理API")
        aid = account["id"]

        data = self.main.get_farm(aid)
        self.assertIn("vegetable_soup", [d["key"] for d in data["catalog"]["dishes"]])
        self.assertEqual([level["bond"] for level in data["catalog"]["relationship_levels"]], [0, 3, 6, 10])

        import sqlite3
        conn = sqlite3.connect(self.main.store.path)
        try:
            conn.execute(
                "INSERT INTO farm_inventory (account_id, resource, amount) VALUES (?, 'vegetable', 6)",
                (aid,),
            )
            conn.execute(
                "INSERT INTO farm_workers (account_id, worker_key, hired, met_at, bond) "
                "VALUES (?, 'taro', 0, datetime('now','localtime'), 0)",
                (aid,),
            )
            conn.commit()
        finally:
            conn.close()

        data = self.main.farm_cook(FarmCookRequest(account_id=aid, dish="vegetable_soup", amount=2))
        self.assertEqual(data["inventory"]["vegetable_soup"], 2)
        self.assertEqual(data["inventory"]["vegetable"], 2)

        data = self.main.farm_eat(FarmEatRequest(account_id=aid, resource="vegetable_soup", amount=1))
        self.assertEqual(data["inventory"]["vegetable_soup"], 1)
        self.assertIn("空腹度", data["event"]["message"])

        data = self.main.farm_gift_worker(FarmGiftRequest(
            account_id=aid, worker_key="taro", resource="vegetable_soup", amount=1
        ))
        taro = next(w for w in data["workers"] if w["key"] == "taro")
        self.assertEqual(taro["bond"], 5)  # gift_value 3 + 好物 2
        self.assertEqual(taro["relationship_name"], "なじみ")

        with self.assertRaises(HTTPException):
            self.main.farm_cook(FarmCookRequest(account_id=aid, dish="unknown", amount=1))
        with self.assertRaises(HTTPException):
            self.main.farm_gift_worker(FarmGiftRequest(
                account_id=aid, worker_key="hana", resource="vegetable_soup", amount=1
            ))

    def test_weather_and_visitor_api(self):
        from fastapi import HTTPException
        from study_app.models import FarmGiftVisitorRequest, FarmInviteVisitorRequest
        account = self._new_account("天気API")
        aid = account["id"]

        data = self.main.get_farm(aid)
        self.assertIn("weather", data)
        visitor = data["visitors"][0]

        import sqlite3
        conn = sqlite3.connect(self.main.store.path)
        try:
            conn.execute(
                "INSERT INTO farm_inventory (account_id, resource, amount) VALUES (?, 'milky_pudding', 2)", (aid,)
            )
            conn.commit()
        finally:
            conn.close()

        with self.assertRaises(HTTPException):
            self.main.farm_invite_visitor(FarmInviteVisitorRequest(account_id=aid, visitor_id=visitor["id"]))

        data = self.main.farm_gift_visitor(FarmGiftVisitorRequest(
            account_id=aid, visitor_id=visitor["id"], resource="milky_pudding", amount=1
        ))
        self.assertGreater(data["visitors"][0]["bond"], 0)
        self.assertEqual(data["inventory"]["milky_pudding"], 1)

        conn = sqlite3.connect(self.main.store.path)
        try:
            conn.execute("UPDATE farm_visitors SET bond = 10 WHERE id = ?", (visitor["id"],))
            conn.commit()
        finally:
            conn.close()

        data = self.main.farm_invite_visitor(FarmInviteVisitorRequest(account_id=aid, visitor_id=visitor["id"]))
        self.assertEqual(len(data["animals"]), 1)
        self.assertEqual(len(data["visitors"]), 1)
        self.assertNotEqual(data["visitors"][0]["id"], visitor["id"])

    def test_workshop_development_api(self):
        from fastapi import HTTPException
        from study_app.models import FarmBuildingRequest, FarmBuyToolRequest, FarmToolActionRequest
        account = self._new_account("工房API")
        account_id = account["id"]
        self.main.store.add_points(account_id, "テスト", 1000)
        import sqlite3
        with sqlite3.connect(self.main.store.path) as conn:
            for key, amount in (("wood", 60), ("stone", 40), ("iron", 20), ("coal", 10)):
                conn.execute(
                    "INSERT OR REPLACE INTO farm_inventory (account_id, resource, amount) VALUES (?, ?, ?)",
                    (account_id, key, amount),
                )

        with self.assertRaises(HTTPException):
            self.main.farm_develop_tool(FarmBuyToolRequest(account_id=account_id, tool="power_axe"))
        data = self.main.farm_buy_building(FarmBuildingRequest(account_id=account_id, building="workshop"))
        self.assertTrue(data["workshop_built"])
        with self.assertRaises(HTTPException):
            self.main.farm_develop_tool(FarmBuyToolRequest(account_id=account_id, tool="power_axe"))

        self.main.farm_buy_tool(FarmBuyToolRequest(account_id=account_id, tool="axe"))
        data = self.main.farm_develop_tool(FarmBuyToolRequest(account_id=account_id, tool="power_axe"))
        self.assertTrue(any(b["key"] == "power_axe" and b["owned"] for b in data["blueprints"]))

        before = data["inventory"]["wood"]
        data = self.main.farm_tool_action(FarmToolActionRequest(account_id=account_id, action="chop_many"))
        self.assertEqual(data["inventory"]["wood"], before + 12)

    def test_worker_encounter_hire_collect_api(self):
        from study_app.models import AnswerRequest, FarmCollectWorkerRequest, FarmHireWorkerRequest, QuizRequest
        account = self._new_account("働き手")
        aid = account["id"]
        self.main.store.add_points(aid, "テスト", 1000)

        # 出会い: streak 5
        created = self.main.create_quiz(QuizRequest(
            grade=1, subject="math", topics=["calc_add"], count=5, account_id=aid
        ))
        encountered = []
        for q in created["questions"]:
            # 正解を送る
            from study_app.generator.base import answers_match
            # find correct answer by trying to answer via store? easier: get quiz internal
            quiz = self.main._get_quiz(created["quiz_id"])
            correct_ans = quiz["questions"][q["id"]].answer
            res = self.main.answer(created["quiz_id"], AnswerRequest(question_id=q["id"], answer=correct_ans))
            encountered.extend(res.get("encounters", []))
        self.assertTrue(any(e["worker_key"] == "taro" for e in encountered))

        # 野菜を付与して雇用
        import sqlite3
        with sqlite3.connect(self.main.store.path) as conn:
            conn.execute(
                "INSERT INTO farm_inventory (account_id, resource, amount) VALUES (?, 'vegetable', 20) "
                "ON CONFLICT(account_id, resource) DO UPDATE SET amount = amount + 20",
                (aid,),
            )
        data = self.main.farm_hire_worker(FarmHireWorkerRequest(account_id=aid, worker_key="taro"))
        taro = next(w for w in data["workers"] if w["key"] == "taro")
        self.assertTrue(taro["hired"])

        # 時間を進めて収穫
        from datetime import datetime, timedelta
        moment = (datetime.now() - timedelta(seconds=999)).isoformat(timespec="seconds")
        with sqlite3.connect(self.main.store.path) as conn:
            conn.execute(
                "UPDATE farm_workers SET ready_at = ? WHERE account_id = ? AND worker_key = ?",
                (moment, aid, "taro"),
            )
        data = self.main.farm_collect_worker(FarmCollectWorkerRequest(account_id=aid, worker_key="taro"))
        self.assertGreaterEqual(data["inventory"]["vegetable"], 22)


if __name__ == "__main__":
    unittest.main()
