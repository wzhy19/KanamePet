# -*- coding: utf-8 -*-
"""养成系统：体力、饱腹度、友情、经验、等级与解锁台词。"""

import json
import os
import random
import traceback
from datetime import datetime

from PySide6.QtCore import QObject, QTimer, Signal

from . import constants as cst
from .utils import _log_error


class RaiseSystem(QObject):
    """独立的养成数值模块；关闭时不启动 tick、不参与任何交互。"""

    # 数值发生变化（用于浮层显示）
    # dict: {"stamina": delta, "satiety": delta, "friendship": delta, "exp": delta,
    #         "stamina_old": ..., "satiety_old": ..., ...}
    values_changed = Signal(dict)
    # 友情台阶解锁：threshold_index（0..8）, new_line（单条台词）
    friendship_milestone = Signal(int, str)
    # 答谢食物掉落：图片路径
    food_falling = Signal(str)
    # 已通关标志 False -> True 转换时发射（仅一次）
    game_cleared = Signal()

    def __init__(self, pet):
        super().__init__(pet)
        self.pet = pet
        self._enabled = False
        self._nickname = cst.DEFAULT_RAISE_SETTINGS["nickname"]
        self._tick_rate = cst.DEFAULT_RAISE_SETTINGS["tick_rate"]
        self.stamina = 60.0
        self.satiety = 30.0
        self._satiety_elapsed = 0.0  # 饱腹度从满开始经过的秒数
        self.friendship = 0.0  # 初始友情为 0，Lv.0 上限为 30.3
        self.exp = 0.0
        self._level = 0
        self._unlocked_lines = set()
        self.milk_count = 0      # 今日已请要喝的奶茶杯数（每日重置）
        self.completed = False   # 已通关标志：Lv.333 且友情点满 333.33 后置位
        self._daily_date = ""    # 上次执行“每日一次”处理的日期
        self._load()

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._sync_timer()

    # -----------------------------------------------------------------------
    # 持久化
    # -----------------------------------------------------------------------
    def _load(self):
        try:
            with open(cst.RAISE_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception:
            return
        if not isinstance(data, dict):
            return

        self._enabled = bool(data.get("enabled", self._enabled))
        self._nickname = str(data.get("nickname", self._nickname))[:16]
        self._tick_rate = str(data.get("tick_rate", self._tick_rate))
        if self._tick_rate not in cst.RAISE_TICK_RATES:
            self._tick_rate = cst.DEFAULT_RAISE_SETTINGS["tick_rate"]

        self.stamina = float(data.get("stamina", self.stamina))
        self.friendship = float(data.get("friendship", self.friendship))
        self.exp = float(data.get("exp", self.exp))
        self._unlocked_lines = set(data.get("unlocked_lines", []))
        self.milk_count = int(data.get("milk_count", 0))
        self.completed = bool(data.get("completed", False))
        self._daily_date = str(data.get("daily_date", ""))
        # 旧存档没有 satiety_elapsed，按 satiety 反推；以 satiety_elapsed 为权威值
        if "satiety_elapsed" in data:
            self._satiety_elapsed = float(data["satiety_elapsed"])
        else:
            self.satiety = float(data.get("satiety", self.satiety))
            self._satiety_elapsed = self._elapsed_from_satiety(self.satiety)
        # 必须先按 exp 还原等级，再 clamp，否则 friendship 会被旧的 Lv.0 上限截断
        self._level = self.level_from_exp(self.exp)
        self._clamp_values()

    def _save(self):
        try:
            data = {
                "enabled": self._enabled,
                "nickname": self._nickname,
                "tick_rate": self._tick_rate,
                "stamina": self.stamina,
                "satiety": self.satiety,
                "satiety_elapsed": self._satiety_elapsed,
                "friendship": self.friendship,
                "exp": self.exp,
                "unlocked_lines": sorted(self._unlocked_lines),
                "milk_count": self.milk_count,
                "completed": self.completed,
                "daily_date": self._daily_date,
            }
            with open(cst.RAISE_FILE, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False)
        except Exception:
            _log_error(traceback.format_exc())

    # -----------------------------------------------------------------------
    # 计算属性
    # -----------------------------------------------------------------------
    @staticmethod
    def level_from_exp(exp):
        """经验 -> 等级，sin 前 1/4 周期，exp=RAISE_MAX_EXP 时达到 Lv.333。"""
        if exp <= 0:
            return 0
        if exp >= cst.RAISE_MAX_EXP:
            return 333
        import math

        return int(round(333.0 * math.sin(exp / cst.RAISE_MAX_EXP * math.pi / 2.0)))

    @property
    def max_stamina(self):
        # 固定上限 60：体力是全程需要管理的资源（隔夜会饿到见底、连刷会锁死），
        # 不随等级膨胀，否则互动定额消耗相对上限迅速失效（仿真核对）。
        # 成长感由友情上限与友情台阶台词承载。
        return 60.0

    @property
    def max_friendship(self):
        # 满级 = 30.3 + 0.91×333 = 333.33：取整显示为 333（保留 333 的特殊意义），
        # 同时给友情台阶 9（333 点）留出 0.33 余量，保证可达（自检钉死）。
        return 30.3 + self.level * 0.91

    @property
    def level(self):
        return self._level

    @staticmethod
    def _satiety_from_elapsed(elapsed):
        """根据已流逝秒数计算当前饱腹度（余弦前 1/4 周期）。"""
        if elapsed <= 0:
            return 30.0
        if elapsed >= cst.SATIETY_EMPTY_TIME_S:
            return 0.0
        import math

        return 30.0 * math.cos(elapsed / cst.SATIETY_EMPTY_TIME_S * math.pi / 2.0)

    @staticmethod
    def _elapsed_from_satiety(satiety):
        """根据当前饱腹度反推已流逝秒数。"""
        if satiety <= 0:
            return cst.SATIETY_EMPTY_TIME_S
        if satiety >= 30.0:
            return 0.0
        import math

        return cst.SATIETY_EMPTY_TIME_S * (2.0 / math.pi) * math.acos(satiety / 30.0)

    def _clamp_values(self):
        self.stamina = max(0.0, min(float(self.stamina), self.max_stamina))
        self._satiety_elapsed = max(
            0.0, min(cst.SATIETY_EMPTY_TIME_S, float(self._satiety_elapsed))
        )
        self.satiety = self._satiety_from_elapsed(self._satiety_elapsed)
        self.friendship = max(0.0, min(float(self.friendship), self.max_friendship))
        self.exp = max(0.0, min(float(self.exp), cst.RAISE_MAX_EXP))

    def _recalc_level(self):
        new_level = self.level_from_exp(self.exp)
        old_level = self._level
        if new_level > old_level:
            self._level = new_level
            # 每升 1 级自动恢复固定体力（连升多级则累加）
            levels_gained = new_level - old_level
            self.stamina = min(
                self.max_stamina,
                self.stamina + cst.RAISE_LEVEL_UP_STAMINA_RECOVER * levels_gained,
            )
            self._clamp_values()
            self._save()
        self._check_completed()
        return new_level

    # -----------------------------------------------------------------------
    # 设置接口
    # -----------------------------------------------------------------------
    def is_enabled(self):
        return self._enabled

    def set_enabled(self, enabled):
        self._enabled = bool(enabled)
        self._sync_timer()
        self._save()

    def tick_rate(self):
        return self._tick_rate

    def set_tick_rate(self, rate):
        if rate not in cst.RAISE_TICK_RATES:
            rate = cst.DEFAULT_RAISE_SETTINGS["tick_rate"]
        self._tick_rate = rate
        self._sync_timer()
        self._save()

    def nickname(self):
        return self._nickname

    def set_nickname(self, name):
        self._nickname = str(name).strip()[:16]
        if not self._nickname:
            self._nickname = cst.DEFAULT_RAISE_SETTINGS["nickname"]
        self._save()

    def reset(self):
        """重置养成数据到初始值。"""
        self._enabled = cst.DEFAULT_RAISE_SETTINGS["enabled"]
        self._nickname = cst.DEFAULT_RAISE_SETTINGS["nickname"]
        self._tick_rate = cst.DEFAULT_RAISE_SETTINGS["tick_rate"]
        self.stamina = 60.0
        self.satiety = 30.0
        self._satiety_elapsed = 0.0
        self.friendship = 0.0  # 重置后友情回到 0
        self.exp = 0.0
        self._level = 0
        self._unlocked_lines = set()
        self.milk_count = 0
        self.completed = False
        self._daily_date = ""
        self._clamp_values()
        self._sync_timer()
        self._save()

    # -----------------------------------------------------------------------
    # tick 与自然变化
    # -----------------------------------------------------------------------
    def _sync_timer(self):
        if self._enabled:
            ms = cst.RAISE_TICK_RATES[self._tick_rate]["ms"]
            self._timer.start(ms)
        else:
            self._timer.stop()

    def _tick(self):
        if not self._enabled:
            return
        self._check_daily()
        rate = cst.RAISE_TICK_RATES[self._tick_rate]
        stamina_decay = rate["stamina_decay"]
        recovery_ratio = rate["recovery_ratio"]

        changes = {}
        old = {"stamina": self.stamina, "satiety": self.satiety}

        # 饱腹度按余弦前 1/4 周期衰减，三档 tick 间隔不同但真实时间一致
        self._satiety_elapsed += rate["ms"] / 1000.0
        self.satiety = self._satiety_from_elapsed(self._satiety_elapsed)
        if self.satiety >= 20.0:
            # 高饱腹：体力按与上限差值的百分比恢复，并保证最小增量
            delta = max(0.05, (self.max_stamina - self.stamina) * recovery_ratio)
            self.stamina = min(self.max_stamina, self.stamina + delta)
        elif self.satiety >= 10.0:
            delta = 0.0
        else:
            # 低饱腹：体力衰减
            self.stamina = max(0.0, self.stamina - stamina_decay)

        self._clamp_values()
        self._recalc_level()
        self._check_friendship_milestone()
        self._save()

        if self.satiety != old["satiety"]:
            changes["satiety"] = self.satiety - old["satiety"]
        if self.stamina != old["stamina"]:
            changes["stamina"] = self.stamina - old["stamina"]
        if changes:
            self.values_changed.emit(self._pack_changes(changes, old))

    # -----------------------------------------------------------------------
    # 每日一次的处理：奶茶计数器清零；已通关后友情点每天 -3（非负）
    # -----------------------------------------------------------------------
    def _check_daily(self):
        today = datetime.now().strftime("%Y-%m-%d")
        if self._daily_date == today:
            return
        self._daily_date = today
        self.milk_count = 0
        if self.completed and self.friendship > 0.0:
            old = self.friendship
            self.friendship = max(0.0, self.friendship - cst.CLEAR_FRIENDSHIP_DAILY_DECAY)
            delta = round(self.friendship - old, 2)
            if abs(delta) > 1e-9:
                self.values_changed.emit({
                    "friendship": delta,
                    "friendship_old": old,
                    "friendship_new": self.friendship,
                })
        self._check_clear_regression()
        self._save()

    def _check_completed(self):
        """已通关判定：等级 Lv.333 且友情点达到上限 333.33 时置位（仅一次）。"""
        if self.completed:
            return
        if self._level >= 333 and self.friendship >= self.max_friendship - 1e-9:
            self.completed = True
            self._save()
            self.game_cleared.emit()

    def _check_clear_regression(self):
        """通关回落：已通关且友情点跌破 37（第一个友情台阶）时，
        重新锁住全部已解锁特殊台词（音符进度清零），并将通关标志复位。"""
        if not self.completed:
            return
        if self.friendship >= 37.0:
            return
        self.completed = False
        self._unlocked_lines.clear()
        self._save()

    # -----------------------------------------------------------------------
    # 互动结算
    # -----------------------------------------------------------------------
    def apply_interaction(self, name, low_stamina_immune=False):
        """根据互动名称结算数值，返回变化字典（未启用时返回空）。

        当互动需要消耗体力且当前体力不足以支付时，桌宠仍可响应互动，
        但不产生任何数值变动（包括不扣体力）；不消耗体力的互动（如投喂）
        不受体力为 0 的限制，仍会正常结算。
        """
        if not self._enabled:
            return {}
        table = cst.INTERACTION_REWARDS
        if name not in table:
            return {}
        self._check_daily()

        reward = dict(table[name])
        # 该互动所需体力（负数表示消耗，正数/零表示不消耗）
        stamina_cost = -min(0, reward.get("stamina", 0))
        # 需要消耗体力但不足以支付时：可响应，无收益
        if stamina_cost > 0 and self.stamina < stamina_cost:
            return {}

        old = {
            "stamina": self.stamina,
            "satiety": self.satiety,
            "friendship": self.friendship,
            "exp": self.exp,
        }
        low_immune = reward.pop("low_stamina_immune", False) or low_stamina_immune

        # 低体力惩罚：非免疫互动友情与经验收益减半
        if self.is_low_stamina() and not low_immune:
            reward["friendship"] = reward.get("friendship", 0) * 0.5
            reward["exp"] = reward.get("exp", 0) * 0.5

        self.stamina = max(0.0, self.stamina + reward.get("stamina", 0))
        new_satiety = max(0.0, min(30.0, self.satiety + reward.get("satiety", 0)))
        self._satiety_elapsed = self._elapsed_from_satiety(new_satiety)
        self.satiety = new_satiety
        self.friendship = max(
            0.0, min(self.max_friendship, self.friendship + reward.get("friendship", 0))
        )
        if self.exp < cst.RAISE_MAX_EXP:
            self.exp = min(cst.RAISE_MAX_EXP, self.exp + reward.get("exp", 0))

        self._clamp_values()
        self._recalc_level()
        self._check_friendship_milestone()
        self._check_completed()
        self._check_clear_regression()
        self._save()

        return self._pack_changes(reward, old)

    def apply_milk_drink(self):
        """请要喝奶茶（右键菜单喝点 / 滚轮上滚）：每天最多 12 杯有收益。

        计数器已满时仍返回空变化字典：动画与气泡照常播放，
        但不产生任何数值变动，也不会弹出数值浮层。
        """
        if not self._enabled:
            return {}
        self._check_daily()
        if self.milk_count >= cst.MILK_DAILY_LIMIT:
            return {}
        self.milk_count += 1
        return self.apply_interaction("menu_drink", low_stamina_immune=True)

    def stamina_insufficient_for(self, name):
        """该互动当前是否因体力不足而完全无收益（对应互动不结算的情形）。"""
        table = cst.INTERACTION_REWARDS
        if name not in table:
            return False
        stamina_cost = -min(0, table[name].get("stamina", 0))
        return stamina_cost > 0 and self.stamina < stamina_cost

    def food_reward(self):
        """答谢食物：掉落动画 + 数值奖励。"""
        if not self._enabled:
            return {}
        # 随机选择食物图片
        food_dir = os.path.join("assets", "food")
        full_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), food_dir)
        try:
            pics = [
                p for p in os.listdir(full_dir)
                if p.lower().endswith((".png", ".jpg", ".jpeg", ".gif", ".bmp"))
            ]
            pic = random.choice(pics) if pics else None
        except Exception:
            pic = None
        if pic:
            self.food_falling.emit(os.path.join(food_dir, pic))
        return self.apply_interaction("food_reward", low_stamina_immune=True)

    # -----------------------------------------------------------------------
    # 状态查询与文案
    # -----------------------------------------------------------------------
    def is_low_stamina(self):
        return 0 < self.stamina < 6

    def is_hungry(self):
        # 喂饭提醒阈值：饱腹度低于 20（中高饱腹分界线）时即可触发
        return self.satiety < 20.0

    def random_hungry_line(self):
        return random.choice(cst.HUNGRY_LINES)

    def random_tired_line(self):
        return random.choice(cst.TIRED_LINES)

    def format_line(self, line):
        return line.replace("{nickname}", self._nickname)

    def random_unlocked_friendship_line(self):
        lines = self.get_unlocked_friendship_lines()
        if not lines:
            return None
        return self.format_line(random.choice(lines))

    def get_unlocked_friendship_lines(self):
        lines = []
        for idx in sorted(self._unlocked_lines):
            if 0 <= idx < len(cst.FRIENDSHIP_LINES):
                lines.extend(cst.FRIENDSHIP_LINES[idx])
        return lines

    def get_panel_data(self):
        return {
            "stamina": self.stamina,
            "max_stamina": self.max_stamina,
            "satiety": self.satiety,
            "max_satiety": 30.0,
            "friendship": self.friendship,
            "max_friendship": self.max_friendship,
            "exp": self.exp,
            "level": self.level,
            "nickname": self._nickname,
            "unlocked_count": len(self._unlocked_lines),
        }

    # -----------------------------------------------------------------------
    # 内部工具
    # -----------------------------------------------------------------------
    def _pack_changes(self, deltas, old):
        """打包实际数值变化（考虑 clamp 后的真实增量，规避浮点噪声）。"""
        result = {}
        for key in ("stamina", "satiety", "friendship", "exp"):
            if key in deltas and deltas[key] != 0:
                new_val = getattr(self, key)
                actual = round(new_val - old[key], 2)
                if abs(actual) > 1e-9:
                    result[key] = actual
                    result[key + "_old"] = old[key]
                    result[key + "_new"] = new_val
        return result

    def _check_friendship_milestone(self):
        thresholds = [37 * (i + 1) for i in range(9)]  # 37..333
        for i, threshold in enumerate(thresholds):
            if self.friendship >= threshold and i not in self._unlocked_lines:
                self._unlocked_lines.add(i)
                self._save()
                if 0 <= i < len(cst.FRIENDSHIP_LINES):
                    line = random.choice(cst.FRIENDSHIP_LINES[i])
                    self.friendship_milestone.emit(i, self.format_line(line))
