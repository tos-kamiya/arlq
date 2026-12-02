"""Iris.v2's lines (Stage 7). Unlike Iris, she speaks only at the moments
that matter: joining, handing over a ration, running out of rations, and
casting the escape spell.

Like Iris's chatter, the variant is picked with Python's own `random`, never
the game's `utils.rand`, so seeds and replays are unaffected.
"""

import random
from typing import Optional

from .i18n import PrioritizedMessage, get_language
from .iris_dialogue import format_line

LINE_IMPORTANCE = 7

LINES: dict[str, dict[str, tuple[str, ...]]] = {
    "en": {
        "join": (
            "Iris.v2 here. The upgrade has vastly improved my functions",
            "I am nothing like the old model. Five times the rations, and an emergency "
            "escape charm equipped",
            "Iris.v2 here. An enhanced model, though my small-talk function was sadly removed",
            "Iris.v2 here. I was designed for expedition missions",
        ),
        "rejoin": (
            "Reconnected. Resuming the mission",
            "Back with you. Supply functions nominal",
        ),
        "ration": (
            "Supplying a ration",
            "LP restored",
        ),
        "rations_out": (
            "That was my last ration. Next time, it will be the escape spell",
            "Rations depleted. If you fall again, I will cast the escape spell",
        ),
        "escape": (
            "Emergency escape spell, activated. Returning to the bridgehead",
            "Escape spell engaged. Withdrawing to the bridgehead",
        ),
    },
    "ja": {
        "join": (
            "アイリス.v2です。バージョンアップして機能が大幅に強化されました",
            "旧型とは別物です。兵糧搭載量は5倍で、緊急脱出魔法の護符を装備しています",
            "アイリス.v2です。機能強化型ですが、おしゃべり機能は残念ながら削除されました",
            "アイリス.v2です。遠征ミッション向けに設計されました",
        ),
        "rejoin": (
            "再接続しました。任務を継続します",
            "合流完了。補給機能は正常です",
        ),
        "ration": (
            "兵糧を補給します",
            "LPを補充しました",
        ),
        "rations_out": (
            "最後の兵糧です。次は帰還魔法になります",
            "兵糧が尽きました。次に倒れたら、帰還魔法を使います",
        ),
        "escape": (
            "緊急脱出魔法、発動。拠点へ帰還します",
            "帰還魔法を起動。拠点まで退避します",
        ),
    },
}


def line(category: str, rng: Optional[random.Random] = None) -> PrioritizedMessage:
    language = get_language()
    lines = LINES.get(language.split("-")[0], LINES["en"])
    text = (rng or random).choice(lines[category])
    return PrioritizedMessage(format_line(text, language), LINE_IMPORTANCE)
