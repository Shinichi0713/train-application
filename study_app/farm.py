"""農場ゲームの定義（作物・動物・建物・採集スポットと育成計算）。

ルール:
- お金 = 学習アプリで貯めたポイント（wallet）
- 食料・資材 = 農場ゲーム内で貯める資源
- 食料: 農業（作物）・酪農/畜産（どうぶつ）で獲得
- 資材: 付近の森・鉱脈（木材・石・石炭・鉄）で獲得
"""
from __future__ import annotations

import random
from datetime import datetime, timedelta
from typing import Any, Dict, Optional

# 作物: 種代はポイント(wallet)、収穫で食料を得る
CROPS: Dict[str, Dict[str, Any]] = {
    "cabbage": {"name": "キャベツ", "emoji": "🥬", "cost": 10, "grow": 30, "yield": 8, "resource": "vegetable", "food_type": "野菜"},
    "tomato": {"name": "トマト", "emoji": "🍅", "cost": 20, "grow": 60, "yield": 16, "resource": "vegetable", "food_type": "野菜"},
    "strawberry": {"name": "イチゴ", "emoji": "🍓", "cost": 35, "grow": 120, "yield": 30, "resource": "fruit", "food_type": "くだもの"},
    "sunflower": {"name": "ひまわり", "emoji": "🌻", "cost": 50, "grow": 180, "yield": 45, "resource": "fruit", "food_type": "くだもの"},
}

# どうぶつ: 購入はポイント(wallet)。畑の収穫物を与えると満腹度が上がり、一定以上で食料を生産する
ANIMALS: Dict[str, Dict[str, Any]] = {
    "chicken": {"name": "にわとり", "emoji": "🐔", "cost": 80,
                "product": "たまご", "product_emoji": "🥚", "yield": 10, "resource": "egg",
                "fullness_need": 60, "favorite_food": ["vegetable", "fruit", "fish"],
                "favorite_gift": "fish_grill"},
    "rabbit": {"name": "うさぎ", "emoji": "🐰", "cost": 140,
               "product": "にんじん", "product_emoji": "🥕", "yield": 18, "resource": "carrot",
               "fullness_need": 70, "favorite_food": ["vegetable", "carrot"],
               "favorite_gift": "fruit_salad"},
    "cow": {"name": "うし", "emoji": "🐄", "cost": 300,
            "product": "ミルク", "product_emoji": "🥛", "yield": 35, "resource": "milk",
            "fullness_need": 80, "favorite_food": ["vegetable", "fruit", "fish"],
            "favorite_gift": "milky_pudding"},
}

ANIMAL_PERSONALITIES: Dict[str, Dict[str, Any]] = {
    "genki": {"name": "元気", "emoji": "✨", "description": "いつも 元気いっぱい。ときどき おまけを くれる"},
    "otonashii": {"name": "おとなしい", "emoji": "🌸", "description": "おだやかで なつきやすい。きずなが 育ちやすい"},
    "kuishinbo": {"name": "くいしんぼう", "emoji": "🍽️", "description": "ごはんが 大好き。食料イベントが 起きやすい"},
    "nonbiri": {"name": "のんびり", "emoji": "☁️", "description": "マイペース。ゆっくり 仲良く なれる"},
    "nakayoshi": {"name": "なかよし", "emoji": "💛", "description": "人なつっこい。お世話イベントが 起きやすい"},
}

ANIMAL_NICKNAMES = [
    "モモ", "ココ", "ソラ", "ミルク", "ハナ", "マル", "ポチ", "チロ", "ルナ", "ピコ",
    "ふわり", "ころん", "ぽんた", "きなこ", "みかん", "すず", "こむぎ", "そらまめ",
]

# 主人公の学習スキル。正解・挑戦で XP がたまり、レベルが上がると工房の設計図が増える。
SKILLS: Dict[str, Dict[str, Any]] = {
    "math": {
        "name": "算数スキル", "emoji": "📐",
        "description": "問題を とくと レベルアップ。計算や はかり方の 設計図が ひらく。",
    },
    "japanese": {
        "name": "国語スキル", "emoji": "📖",
        "description": "読んだり 書いたりすると レベルアップ。ことばの 設計図が ひらく。",
    },
}
SKILL_SUBJECT_ALIASES: Dict[str, str] = {
    "math": "math", "算数": "math",
    "japanese": "japanese", "国語": "japanese",
}


def skill_key_for_subject(subject: str) -> Optional[str]:
    """問題の subject（キーまたは日本語ラベル）をスキルキーに変換する。"""
    return SKILL_SUBJECT_ALIASES.get(str(subject))


SKILL_TITLES: Dict[str, list] = {
    "math": ["数やっこ", "かぞえかた", "けいさんの達人", "すうがく博士", "計算の王者"],
    "japanese": ["ひらがな", "かんじ名人", "ものがたり好き", "ことばの達人", "読書の王者"],
}
SKILL_XP_PER_CORRECT = 3
SKILL_XP_PER_WRONG = 1
SKILL_XP_PER_LEVEL = 10
MAX_SKILL_LEVEL = len(SKILL_TITLES["math"])


def skill_level(xp: int) -> int:
    """XP からスキルレベルを求める（上限あり）。"""
    return min(MAX_SKILL_LEVEL, max(0, int(xp)) // SKILL_XP_PER_LEVEL + 1)


def skill_title(subject: str, level: int) -> str:
    titles = SKILL_TITLES.get(subject, SKILL_TITLES["math"])
    return titles[min(len(titles) - 1, max(0, level - 1))]


# 釣り: 川と湖の釣り場。腕前は算数＋国語スキルの合計で決まる。
FISHING_SPOTS: Dict[str, Dict[str, Any]] = {
    "river": {
        "name": "川", "emoji": "🌊", "resource": "fish", "base_yield": 2,
        "interval": 20, "description": "川辺で 竿を 出す。手軽に さかなが とれる。",
    },
    "lake": {
        "name": "湖", "emoji": "💧", "resource": "fish", "base_yield": 3,
        "interval": 25, "description": "湖の ほとり、または ボートの上から つる。大きな さかなが ねらえる。",
    },
}
FISHING_RANKS = ["さかな 見習い", "川の 名人", "ベテラン漁師", "大漁の 達人", "伝説の 釣り師"]


def fishing_profile(math_level: int, japanese_level: int) -> Dict[str, Any]:
    """算数＋国語スキルから釣りの腕前を計算する。

    power は 2〜10。レベルが上がるほど成功率・漁獲量・大物率が上がる。
    """
    power = max(2, min(MAX_SKILL_LEVEL * 2, int(math_level) + int(japanese_level)))
    rank_index = min(len(FISHING_RANKS) - 1, max(0, (power - 2) // 2))
    return {
        "power": power,
        "rank": rank_index + 1,
        "rank_name": FISHING_RANKS[rank_index],
        "success_rate": round(min(0.97, 0.5 + 0.055 * (power - 2)), 3),
        "yield_bonus": (power - 2) // 2,
        "big_fish_rate": round(0.04 * (power - 2), 3),
    }


def roll_fishing(profile: Dict[str, Any], spot: Dict[str, Any], on_boat: bool = False,
                 rng: random.Random | None = None) -> Dict[str, Any]:
    """釣り結果を 1 回ぶん 決める（rng はテストから差し替え可能）。"""
    rng = rng or random.Random()
    success = rng.random() < float(profile["success_rate"])
    total = int(spot["base_yield"]) + int(profile["yield_bonus"]) + (1 if on_boat else 0)
    big = 0
    if success and rng.random() < float(profile["big_fish_rate"]):
        big = 1 if profile["power"] < 8 else 2
    fish = max(0, total - big)
    return {
        "success": success, "fish": fish if success else 0,
        "big_fish": big if success else 0, "on_boat": bool(on_boat),
        "success_rate": profile["success_rate"], "rank": profile["rank"],
        "rank_name": profile["rank_name"], "power": profile["power"],
    }


# 料理: 食材を組み合わせて作る。食べると空腹度以外の効果も得られる。
DISHES: Dict[str, Dict[str, Any]] = {
    "vegetable_soup": {
        "name": "野菜スープ", "emoji": "🥣", "ingredients": {"vegetable": 2},
        "description": "野菜を ことこと。からだが ぽかぽか します。",
        "effects": {"hunger": 30, "exp": 5}, "cook_exp": 4, "gift_value": 3,
    },
    "fruit_salad": {
        "name": "くだものサラダ", "emoji": "🥗", "ingredients": {"fruit": 2, "carrot": 1},
        "description": "色とりどりの サラダ。ことばが 浮かぶ 気がします。",
        "effects": {"hunger": 25, "exp": 5, "skill_xp": {"japanese": 1}}, "cook_exp": 5, "gift_value": 3,
    },
    "fish_grill": {
        "name": "さかなの塩焼き", "emoji": "🍢", "ingredients": {"fish": 1, "wood": 1},
        "description": "薪で 焼いた さかな。いい においに みんなが 集まる。",
        "effects": {"hunger": 45, "exp": 8}, "cook_exp": 6, "gift_value": 4,
    },
    "study_omurice": {
        "name": "まなびオムライス", "emoji": "🍳", "ingredients": {"egg": 2, "vegetable": 1, "carrot": 1},
        "description": "二人で 食べると 算数も 国語も 少し はかどる。",
        "effects": {"hunger": 55, "exp": 10, "skill_xp": {"math": 1, "japanese": 1}},
        "cook_exp": 8, "gift_value": 5,
    },
    "milky_pudding": {
        "name": "ミルクプリン", "emoji": "🍮", "ingredients": {"milk": 2, "fruit": 1},
        "description": "つるつる おいしい。食べると にこにこ します。",
        "effects": {"hunger": 35, "exp": 6, "resident_bond": 1}, "cook_exp": 6, "gift_value": 4,
    },
    "big_fish_stew": {
        "name": "おおさかなのシチュー", "emoji": "🍲",
        "ingredients": {"big_fish": 1, "carrot": 2, "milk": 1},
        "description": "みんなで わける ごちそう。住人との きずなが 深まります。",
        "effects": {"hunger": 80, "exp": 18, "resident_bond": 2}, "cook_exp": 12, "gift_value": 7,
    },
}

# 住人との関係度。おくりもので bond を上げると、仕事の成果とセリフが変わる。
RELATIONSHIP_LEVELS = [
    {"level": 0, "bond": 0, "name": "はじめまして", "yield_bonus": 0, "interval_cut": 0},
    {"level": 1, "bond": 3, "name": "なじみ", "yield_bonus": 10, "interval_cut": 5},
    {"level": 2, "bond": 6, "name": "ともだち", "yield_bonus": 20, "interval_cut": 10},
    {"level": 3, "bond": 10, "name": "たいせつな とも", "yield_bonus": 30, "interval_cut": 15},
]


def relationship_info(bond: int) -> Dict[str, Any]:
    info = RELATIONSHIP_LEVELS[0]
    for entry in RELATIONSHIP_LEVELS:
        if int(bond) >= entry["bond"]:
            info = entry
    return dict(info)


def relationship_title(bond: int) -> str:
    return relationship_info(bond)["name"]


# どうぶつ・ひょう客のなかよし度。一度に大きく上がらず、少しずつ育つ。
BOND_MAX = 10
FOLLOW_BOND = 8           # この値以上で どうぶつが 主人公についてくる
GIFT_BOND_GAIN = 1        # おくりもの 1 回の基本上昇量
GIFT_BOND_DAILY_CAP = 2   # 1 日に あがる なかよし度の上限


def today_str() -> str:
    return datetime.now().strftime("%Y-%m-%d")


# 建物: ポイントと資材で建設する
BUILDINGS: Dict[str, Dict[str, Any]] = {
    "barn": {"name": "こや", "emoji": "🏠", "cost": {"points": 200, "wood": 15}, "description": "農場が にぎやかに なる"},
    "pond": {"name": "いけ", "emoji": "💧", "cost": {"points": 350, "stone": 20}, "description": "みずが たまって きれい"},
    "windmill": {"name": "かざぐるま", "emoji": "🌬️", "cost": {"points": 500, "wood": 20, "iron": 5}, "description": "かぜで くるくる まわります"},
    "workshop": {"name": "道具工房", "emoji": "🔧", "cost": {"points": 250, "wood": 20, "stone": 15, "iron": 3}, "description": "資材を 持ち寄って 新しい道具を 開発できる"},
}

# 道具: 資材とポイントで入手。次のグレードの道具や動作を解放する
TOOLS: Dict[str, Dict[str, Any]] = {
    "axe": {
        "name": "オノ", "emoji": "🪓", "grade": 1, "prereq": None,
        "cost": {"points": 100, "wood": 5, "stone": 2},
        "description": "木を うまく 切れる。森で 追加の木材を 集められる。",
        "unlocks": ["chop_bonus"],
        "unlock_label": "木材ボーナス採集",
    },
    "pickaxe": {
        "name": "ツルハシ", "emoji": "⛏️", "grade": 1, "prereq": None,
        "cost": {"points": 120, "wood": 5, "stone": 5},
        "description": "石炭こうみゃくで 採掘できるようになる。",
        "unlocks": ["mine_coal"],
        "unlock_label": "石炭こうみゃく採掘",
    },
    "watering_can": {
        "name": "ジョウロ", "emoji": "🪣", "grade": 1, "prereq": None,
        "cost": {"points": 80, "wood": 8},
        "description": "畑に水をやって、作物の成長を早められる。",
        "unlocks": ["water_crop"],
        "unlock_label": "作物に水やり",
    },
    "steel_pickaxe": {
        "name": "鋼のツルハシ", "emoji": "⚒️", "grade": 2, "prereq": "pickaxe",
        "cost": {"points": 250, "iron": 5, "wood": 10},
        "description": "鉄こうみゃくで 採掘できるようになる。",
        "unlocks": ["mine_iron"],
        "unlock_label": "鉄こうみゃく採掘",
    },
    "hammer": {
        "name": "ハンマー", "emoji": "🔨", "grade": 2, "prereq": "axe",
        "cost": {"points": 220, "iron": 4, "wood": 8},
        "description": "丈夫な工作ができる。採集した資材を まとめて 加工できる。",
        "unlocks": ["craft_bundle"],
        "unlock_label": "資材加工",
    },
}

# 道具工房で開発できる上位道具。対応する道具が前提
TOOL_BLUEPRINTS: Dict[str, Dict[str, Any]] = {
    "power_axe": {
        "name": "パワーオノ", "emoji": "🪓✨", "grade": 3, "prereq": "axe",
        "cost": {"points": 180, "wood": 20, "stone": 12, "iron": 6},
        "unlocks": ["chop_many"], "unlock_label": "木材まとめ切り",
        "description": "工房で 磨いたオノ。木材を 一度に たくさん 集められる。",
    },
    "sprinkler": {
        "name": "スプリンクラー", "emoji": "🚿", "grade": 3, "prereq": "watering_can",
        "cost": {"points": 200, "wood": 15, "stone": 10, "iron": 8},
        "unlocks": ["water_all"], "unlock_label": "畑に 一斉水やり",
        "description": "工房で 作った水やり道具。育ち中の 畑ぜんぶに 水を やれる。",
    },
    "deep_drill": {
        "name": "深掘りドリル", "emoji": "🌀", "grade": 3, "prereq": "steel_pickaxe",
        "cost": {"points": 260, "stone": 20, "iron": 12, "coal": 8},
        "unlocks": ["mine_deep"], "unlock_label": "深部採掘（鉄＋石炭）",
        "description": "工房の 力を 込めたドリル。地下の 資源を まとめて 掘り出す。",
    },
    "boat": {
        "name": "ボート", "emoji": "🛶", "grade": 3, "prereq": None,
        "cost": {"points": 180, "wood": 25, "stone": 10},
        "unlocks": ["ride_boat"], "unlock_label": "湖に船で入れる",
        "description": "工房で 作った 小さなボート。湖の上を 移動できるようになる。",
    },
    "math_compass": {
        "name": "算数コンパス", "emoji": "🧭", "grade": 4, "prereq": None,
        "cost": {"points": 220, "wood": 18, "stone": 12},
        "skill_requirement": {"subject": "math", "level": 3},
        "unlocks": ["field_survey"], "unlock_label": "畑をまとめて10秒はやめる",
        "description": "算数スキル Lv.3 で ひらく設計図。数字を 使って 畑の 成長を 計算する。",
    },
    "story_book": {
        "name": "ことばの絵本", "emoji": "📖", "grade": 4, "prereq": None,
        "cost": {"points": 220, "wood": 12, "stone": 8},
        "skill_requirement": {"subject": "japanese", "level": 3},
        "unlocks": ["story_time"], "unlock_label": "どうぶつ全員のなかよし度+2",
        "description": "国語スキル Lv.3 で ひらく設計図。おはなしを 読んで どうぶつと 仲良くなる。",
    },
}

# 働き手候補: 学習イベントで出会い、牧場で雇用できる
WORKER_CANDIDATES: Dict[str, Dict[str, Any]] = {
    "taro": {
        "name": "タロウ", "emoji": "👨‍🌾", "role": "農夫",
        "description": "畑の手伝いが得意。野菜を育ててくれる。",
        "hire_cost": {"points": 120, "vegetable": 10},
        "work_interval": 120, "yield": {"vegetable": 12},
        "favorite_foods": ["vegetable", "carrot", "vegetable_soup"],
        "encounter": {"type": "correct_streak", "value": 5, "text": "畑仕事が得意な タロウ と出会った！"},
    },
    "hana": {
        "name": "ハナ", "emoji": "👩‍🌾", "role": "酪農家",
        "description": "どうぶつの世話が上手。たまごやミルクを集めてくれる。",
        "hire_cost": {"points": 150, "carrot": 8, "wood": 5},
        "work_interval": 150, "yield": {"egg": 8, "milk": 6},
        "favorite_foods": ["milk", "carrot", "milky_pudding"],
        "encounter": {"type": "total_correct", "value": 30, "text": "どうぶつ好きの ハナ と出会った！"},
    },
    "ken": {
        "name": "ケン", "emoji": "🪓", "role": "木こり",
        "description": "森で木材を集めるのが速い。",
        "hire_cost": {"points": 140, "wood": 5},
        "work_interval": 140, "yield": {"wood": 10},
        "favorite_foods": ["fish", "fruit", "fish_grill"],
        "encounter": {"type": "random_correct", "chance": 0.08, "text": "森の近くで 木こりの ケン と出会った！"},
    },
    "mina": {
        "name": "ミナ", "emoji": "⛏️", "role": "鉱夫",
        "description": "こうみゃくで石や石炭を掘ってくれる。",
        "hire_cost": {"points": 180, "stone": 4},
        "work_interval": 180, "yield": {"stone": 6, "coal": 3},
        "favorite_foods": ["vegetable_soup", "carrot", "big_fish_stew"],
        "encounter": {"type": "total_answered", "value": 50, "text": "こうみゃくを調べていた ミナ と出会った！"},
    },
    "sora": {
        "name": "ソラ", "emoji": "🔧", "role": "整備士",
        "description": "機械の修理が得意。鉄を見つけてくれる。",
        "hire_cost": {"points": 220, "iron": 2, "wood": 4},
        "work_interval": 210, "yield": {"iron": 4, "stone": 2},
        "favorite_foods": ["fish", "big_fish", "study_omurice"],
        "encounter": {"type": "random_correct", "chance": 0.04, "text": "旅する整備士 ソラ と出会った！"},
    },
}


# 採集スポット: 時間がたつと資材を集められる（農場内で資材を貯める）
GATHER_SPOTS: Dict[str, Dict[str, Any]] = {
    "forest": {"name": "もり", "emoji": "🌲", "resource": "wood", "resource_name": "木材",
               "interval": 45, "yield": 6, "description": "木を きって 木材を 集める", "required_tool": None},
    "quarry": {"name": "いしきりば", "emoji": "🪨", "resource": "stone", "resource_name": "石",
               "interval": 60, "yield": 5, "description": "石を ほって 石材を 集める", "required_tool": None},
    "coal_mine": {"name": "石炭こうみゃく", "emoji": "⛏️", "resource": "coal", "resource_name": "石炭",
                  "interval": 90, "yield": 4, "description": "石炭こうみゃくで 石炭を 掘る", "required_tool": "pickaxe"},
    "iron_mine": {"name": "鉄こうみゃく", "emoji": "🔩", "resource": "iron", "resource_name": "鉄",
                  "interval": 120, "yield": 3, "description": "鉄こうみゃくで 鉄を 掘る", "required_tool": "steel_pickaxe"},
}

# たろうさんの いえの 売店: ポイントだけで 買える 資材
# amount は 1回の お買いもので 手に入る 個数（鉄から 始められる ように 用意）
SHOP_OFFERS: Dict[str, Dict[str, Any]] = {
    "coal": {
        "name": "石炭", "emoji": "⚫", "resource": "coal",
        "cost": {"points": 30}, "amount": 2,
        "description": "ストーブや 道具づくりに 使える 石炭を 2こ 買えます。",
    },
    "iron": {
        "name": "鉄", "emoji": "🔩", "resource": "iron",
        "cost": {"points": 60}, "amount": 1,
        "description": "道具や 工房づくりに 必要な 鉄を 1こ 買えます。",
    },
}

RESOURCE_META: Dict[str, Dict[str, Any]] = {
    "vegetable": {"name": "野菜", "emoji": "🥬", "category": "food", "feed_value": 2, "eat_value": 12, "gift_value": 2},
    "fruit": {"name": "くだもの", "emoji": "🍓", "category": "food", "feed_value": 2, "eat_value": 10, "gift_value": 2},
    "egg": {"name": "たまご", "emoji": "🥚", "category": "food", "feed_value": 1, "eat_value": 15, "gift_value": 2},
    "milk": {"name": "ミルク", "emoji": "🥛", "category": "food", "feed_value": 1, "eat_value": 14, "gift_value": 2},
    "carrot": {"name": "にんじん", "emoji": "🥕", "category": "food", "feed_value": 2, "eat_value": 8, "gift_value": 2},
    "feed": {"name": "飼料", "emoji": "🌾", "category": "food", "feed_value": 0, "eat_value": 4, "gift_value": 1},
    "fish": {"name": "さかな", "emoji": "🐟", "category": "food", "feed_value": 3, "eat_value": 18, "gift_value": 3},
    "big_fish": {"name": "おおさかな", "emoji": "🐠", "category": "food", "feed_value": 5, "eat_value": 28, "gift_value": 5},
    "wood": {"name": "木材", "emoji": "🪵", "category": "material", "feed_value": 0, "eat_value": 0, "gift_value": 0},
    "stone": {"name": "石", "emoji": "🪨", "category": "material", "feed_value": 0, "eat_value": 0, "gift_value": 0},
    "coal": {"name": "石炭", "emoji": "⚫", "category": "material", "feed_value": 0, "eat_value": 0, "gift_value": 0},
    "iron": {"name": "鉄", "emoji": "🔩", "category": "material", "feed_value": 0, "eat_value": 0, "gift_value": 0},
}
for _dish_key, _dish in DISHES.items():
    RESOURCE_META[_dish_key] = {
        "name": _dish["name"], "emoji": _dish["emoji"], "category": "dish",
        "feed_value": 0, "eat_value": int(_dish["effects"].get("hunger", 0)),
        "gift_value": int(_dish["gift_value"]),
    }

# 主人公の空腹度: 時間で上がる。食べ物で下げる。
HUNGER_MAX = 100
HUNGER_INTERVAL_SECONDS = 120  # この秒数ごとに+1
HUNGER_WARNING = 70
HUNGER_STARVING = 100
HUNGER_PENALTY_POINTS_PER_TICK = 2  # 満腹度が限界を超えて放置された時のポイント減少

# どうぶつ: 畑の収穫物を与えると満腹度が上がり、一定以上で食料を生産
ANIMAL_FULLNESS_MAX = 100
ANIMAL_FULLNESS_DECAY_PER_HOUR = 8  # 放置で減る（さぼると赤字）
ANIMAL_PRODUCE_THRESHOLD = 80

ANIMAL_EVENTS = [
    {"key": "bonus_food", "name": "おまけ", "message": "{nickname} が うれしそう！ {product} を おまけで {bonus} こ くれたよ。", "bonus": 3, "bond": 1, "weight": 18},
    {"key": "big_bonus", "name": "大サービス", "message": "{nickname} は きょう とっても ごきげん！ {product} が {bonus} こ 多かった！", "bonus": 6, "bond": 2, "weight": 8},
    {"key": "bond_up", "name": "なついた", "message": "{nickname} が あなたに なついた！ きずなが ふかまったよ。", "bonus": 0, "bond": 2, "weight": 14},
    {"key": "play", "name": "あそんだ", "message": "{nickname} と いっしょに あそんだ。{nickname} は にこにこ！", "bonus": 0, "bond": 1, "weight": 14},
    {"key": "normal", "name": "いつもどおり", "message": "{nickname} は げんきに {product} を とらせてくれたよ。", "bonus": 0, "bond": 1, "weight": 46},
]


def pick_personality(rng: random.Random) -> str:
    return rng.choice(list(ANIMAL_PERSONALITIES.keys()))


def pick_nickname(rng: random.Random, existing: set[str] | None = None) -> str:
    existing = existing or set()
    candidates = [name for name in ANIMAL_NICKNAMES if name not in existing]
    if candidates:
        return rng.choice(candidates)
    return rng.choice(ANIMAL_NICKNAMES)


def roll_animal_event(animal: Dict[str, Any], personality_key: str, bond: int, rng: random.Random) -> Dict[str, Any]:
    personality = ANIMAL_PERSONALITIES.get(personality_key, {})
    weights = []
    for event in ANIMAL_EVENTS:
        weight = event["weight"]
        if personality_key == "genki" and event["bonus"] > 0:
            weight += 8
        if personality_key == "kuishinbo" and event["key"] == "bonus_food":
            weight += 10
        if personality_key == "nakayoshi" and event["bond"] >= 2:
            weight += 8
        if personality_key == "otonashii" and event["key"] == "bond_up":
            weight += 6
        if bond >= 10 and event["bonus"] > 0:
            weight += 4
        weights.append(weight)
    chosen = rng.choices(ANIMAL_EVENTS, weights=weights, k=1)[0]
    bonus = chosen["bonus"]
    if bonus and personality_key == "genki":
        bonus += 1
    message = chosen["message"].format(
        nickname=animal.get("nickname", animal.get("name", "どうぶつ")),
        product=animal.get("product", "たべもの"),
        bonus=bonus,
    )
    return {
        "key": chosen["key"],
        "name": chosen["name"],
        "message": message,
        "bonus_yield": bonus,
        "bond_gain": chosen["bond"],
        "personality": personality.get("name", ""),
    }


# 天候: その日アカウントごとに決まる。作物の育ち方と ひょう客との きずなに影響する。
WEATHERS: Dict[str, Dict[str, Any]] = {
    "sunny": {
        "key": "sunny", "name": "はれ", "emoji": "☀️", "weight": 5,
        "description": "お日さまが ぴかぴか。お散歩に ぴったりの おてんき。",
        "grow_factor": 0.95, "friendship_bonus": 0,
        "hint": "作物が 少し 早く 育ちます",
    },
    "cloudy": {
        "key": "cloudy", "name": "くもり", "emoji": "☁️", "weight": 4,
        "description": "雲が ふわふわ。どうぶつも のんびり しています。",
        "grow_factor": 1.0, "friendship_bonus": 0,
        "hint": "いつもの ペースで 育ちます",
    },
    "rain": {
        "key": "rain", "name": "あめ", "emoji": "🌧️", "weight": 3,
        "description": "雨の 音が やさしい。畑も ひょう客も うれしそう。",
        "grow_factor": 0.7, "friendship_bonus": 1,
        "hint": "作物が はやく 育ち・おくりものの きずなが +1",
    },
    "snow": {
        "key": "snow", "name": "ゆき", "emoji": "❄️", "weight": 2,
        "description": "牧場が しんしん。あったかい おくりものが 喜ばれます。",
        "grow_factor": 1.25, "friendship_bonus": 1,
        "hint": "作物は ゆっくり・おくりものの きずなが +1",
    },
}
WEATHER_KEYS = list(WEATHERS.keys())


def roll_weather() -> str:
    """天気を重み付きランダムで 1 つ選ぶ。日付が変わったときに呼ぶ。"""
    return random.choices(WEATHER_KEYS, weights=[WEATHERS[k]["weight"] for k in WEATHER_KEYS], k=1)[0]


def weather_for(account_id: int, date_str: Optional[str] = None) -> Dict[str, Any]:
    """天気情報を返す。日付を指定すると再現可能、省略するとランダムに選ぶ。"""
    explicit_date = date_str is not None
    date_str = date_str or today_str()
    if explicit_date:
        rng = random.Random(f"weather:{account_id}:{date_str}")
        key = rng.choices(WEATHER_KEYS, weights=[WEATHERS[k]["weight"] for k in WEATHER_KEYS], k=1)[0]
    else:
        key = roll_weather()
    info = dict(WEATHERS[key])
    info["date"] = date_str
    return info


def roll_visitor(account_id: int, weather_key: str, existing_nicknames: Optional[set[str]] = None,
                 date_str: Optional[str] = None) -> Dict[str, Any]:
    """その日に 牧場へ 遊びに来る どうぶつを決める。"""
    date_str = date_str or datetime.now().strftime("%Y-%m-%d")
    rng = random.Random(f"visitor:{account_id}:{date_str}:{weather_key}")
    animal_key = rng.choice(list(ANIMALS.keys()))
    animal = ANIMALS[animal_key]
    greeting = rng.choice([
        "ひょっこり あそびに 来たよ！", "いい においが したから 来てみた✨",
        "きょうは 牧場で あそびたいな", "あなたに 会いに 来たよ💛",
    ])
    return {
        "animal": animal_key,
        "nickname": pick_nickname(rng, existing_nicknames),
        "personality": pick_personality(rng),
        "favorite": animal.get("favorite_gift") or animal["favorite_food"][0],
        "greeting": greeting,
    }


MAX_PLOTS = 18
PLOTS_PER_ROW = 3
PLOT_EXPANSION_COST = 150


def catalog() -> Dict[str, Any]:
    return {
        "crops": [{"key": key, **value} for key, value in CROPS.items()],
        "animals": [{"key": key, **value} for key, value in ANIMALS.items()],
        "buildings": [{"key": key, **value} for key, value in BUILDINGS.items()],
        "tools": [{"key": key, **value} for key, value in TOOLS.items()],
        "tool_blueprints": [{"key": key, **value} for key, value in TOOL_BLUEPRINTS.items()],
        "gather_spots": [{"key": key, **value} for key, value in GATHER_SPOTS.items()],
        "fishing_spots": [{"key": key, **value} for key, value in FISHING_SPOTS.items()],
        "dishes": [{"key": key, **value} for key, value in DISHES.items()],
        "relationship_levels": RELATIONSHIP_LEVELS,
        "weather": [{"key": key, **value} for key, value in WEATHERS.items()],
        "bond_max": BOND_MAX,
        "follow_bond": FOLLOW_BOND,
        "gift_bond_gain": GIFT_BOND_GAIN,
        "gift_bond_daily_cap": GIFT_BOND_DAILY_CAP,
        "visitor_bond_max": BOND_MAX,
        "resources": [{"key": key, **value} for key, value in RESOURCE_META.items()],
        "shop": [{"key": key, **value} for key, value in SHOP_OFFERS.items()],
        "personalities": [{"key": key, **value} for key, value in ANIMAL_PERSONALITIES.items()],
        "workers": [{"key": key, **value} for key, value in WORKER_CANDIDATES.items()],
        "skills": [{"key": key, **value} for key, value in SKILLS.items()],
        "plot_expansion_cost": PLOT_EXPANSION_COST,
        "max_plots": MAX_PLOTS,
    }


def now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def remaining_seconds(target_iso: str) -> int:
    try:
        target = datetime.fromisoformat(target_iso)
    except (TypeError, ValueError):
        return 0
    return max(0, int((target - datetime.now()).total_seconds()))


def growth_info(started_iso: str, grow_seconds: int) -> Dict[str, Any]:
    try:
        started = datetime.fromisoformat(started_iso)
    except (TypeError, ValueError):
        started = datetime.now()
    elapsed = max(0.0, (datetime.now() - started).total_seconds())
    progress = min(1.0, elapsed / grow_seconds) if grow_seconds else 1.0
    return {
        "ready": progress >= 1.0,
        "progress": round(progress, 3),
        "remaining": max(0, int(grow_seconds - elapsed)),
        "ready_at": (started + timedelta(seconds=grow_seconds)).isoformat(timespec="seconds"),
    }


def farm_level(exp: int) -> int:
    return exp // 100 + 1
