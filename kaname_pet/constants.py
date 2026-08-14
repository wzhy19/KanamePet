# -*- coding: utf-8 -*-
"""全局常量：B站相关、状态机、素材映射、文案、默认设置等。"""

import os
import sys

# 动态/直播相关常量
BILIBILI_MID = "3546956349573220"
BILIBILI_ROOM_ID = "1950857048"
BILIBILI_DYNAMIC_URL = "https://space.bilibili.com/{}/dynamic".format(BILIBILI_MID)
BILIBILI_LIVE_URL = "https://live.bilibili.com/{}".format(BILIBILI_ROOM_ID)
if sys.platform.startswith("win"):
    DYNAMIC_FILE = os.path.join(
        os.environ.get("APPDATA") or os.path.expanduser("~"), "PetDynamic.json"
    )
else:
    DYNAMIC_FILE = os.path.join(
        os.path.expanduser("~"), ".kanamepet", "PetDynamic.json"
    )
APP_NAME = "三雲要kaname桌宠"
APP_VERSION = "1.0.0_release"
APP_DATE = "2026-08-06"

IDLE_DAY = "IDLE_DAY"
IDLE_NIGHT = "IDLE_NIGHT"
ACTION = "ACTION"
RARE = "RARE"
WALL = "WALL"
DRAG = "DRAG"

IDLE_TIMEOUT_MS = 60 * 1000      # 空闲基础时长，实际在 [60,180] 秒内随机
IDLE_TIMEOUT_RANDOM = (60, 180)  # 稀有动画触发间隔随机范围（秒）
CLOCK_CHECK_MS = 30 * 1000       # 每 30 秒检查昼夜切换
EDGE_TOLERANCE = 5               # 边缘碰撞容差（像素）
DRAG_THRESHOLD = 5               # 判定拖动的最小位移（像素）
DISPLAY_SCALE = 0.27             # 显示缩放：素材为 500x500，缩小到约原来的 2/3
CLICK_WINDOW_MS = 10 * 1000      # 连击互动计数的时间窗口（10 秒）
CLICK_REACTION_RESET_MS = 5 * 1000  # 处于摸头/变态/慌/生气反应中时，5 秒无互动即重置计数
COUNTDOWN_TICK_MS = 1000         # 前台可视倒计时的刷新间隔（1 秒）
BUBBLE_SHOW_MS = 3330            # 气泡文字框的显示时长（对话框 3.33 秒自动关闭）
DIALOG_AUTOCLOSE_MS = 3330       # 信息/确认型对话框的自动关闭时长（3.33 秒）
DDL_REMIND_S = 30 * 60           # 待机 DDL 提醒的最小间隔（30 分钟）
HOVER_TRIGGER_MS = 2 * 1000      # 悬停 2 秒后判定互动
HOVER_COOLDOWN_S = 25            # 悬停互动的最小间隔（秒）

# 记忆持久化文件：程序重启/关机后记忆仍保留，
# 仅“清空记忆”或队列满（maxlen=333）淘汰最旧记忆才会删除
if sys.platform.startswith("win"):
    MEMORY_FILE = os.path.join(
        os.environ.get("APPDATA") or os.path.expanduser("~"), "PetMemory.json"
    )
else:
    MEMORY_FILE = os.path.join(
        os.path.expanduser("~"), ".kanamepet", "PetMemory.json"
    )

# 设置持久化文件：置顶 / 开机启动等开关在重启后保持
if sys.platform.startswith("win"):
    SETTINGS_FILE = os.path.join(
        os.environ.get("APPDATA") or os.path.expanduser("~"), "PetSettings.json"
    )
else:
    SETTINGS_FILE = os.path.join(
        os.path.expanduser("~"), ".kanamepet", "PetSettings.json"
    )
DEFAULT_SETTINGS = {
    "always_on_top": True,
    "auto_start": False,
    "file_feed": True,
    "click_through": False,
    "bilibili_reminder": True,
    "bilibili_route": "edge"if sys.platform.startswith("win") else "chrome",
    "bilibili_poll_interval_min": 10,
    "cloud_tape_fav_url": "https://space.bilibili.com/18872141/lists/6942902?type=season",
    "cloud_tape_cache_limit": 5,
    "auto_clear_done": False,
}

# 养成系统持久化文件
if sys.platform.startswith("win"):
    RAISE_FILE = os.path.join(
        os.environ.get("APPDATA") or os.path.expanduser("~"), "PetRaise.json"
    )
else:
    RAISE_FILE = os.path.join(
        os.path.expanduser("~"), ".kanamepet", "PetRaise.json"
    )

DEFAULT_RAISE_SETTINGS = {
    "enabled": True,
    "nickname": "人类前辈",
    "tick_rate": "medium",  # slow / medium / fast
}

# 养成系统 tick 节奏：毫秒、低饱腹时体力衰减、高饱腹时恢复系数
# 饱腹度按cos前 1/4 周期衰减（前期慢降、后期快降）：satiety = 30 × cos(elapsed / SATIETY_EMPTY_TIME × π / 2)
# 满仓到归零统一为 SATIETY_EMPTY_TIME（3 小时），三档真实时间重合。
# 体力衰减/恢复仍随档位有不同真实流速（设计意图）。
SATIETY_EMPTY_TIME_S = 3 * 3600  # 饱腹度从 30 降到 0 的时长（秒）
RAISE_TICK_RATES = {
    # 缓慢档恢复系数 0.20：行动力 0→60 约 90 分钟，确保不超过饱腹度 30→20 的窗口（约 96 分钟）
    "slow": {"ms": 3 * 60 * 1000, "stamina_decay": 0.2, "recovery_ratio": 0.20},
    "medium": {"ms": 30 * 1000, "stamina_decay": 0.06, "recovery_ratio": 0.05},
    "fast": {"ms": 3 * 1000, "stamina_decay": 0.125, "recovery_ratio": 0.05},
}

# 等级曲线：Lv.N = round(333 × sin(exp / RAISE_MAX_EXP × π / 2))
# 取 sin 前 1/4 周期，exp = RAISE_MAX_EXP 时达到 Lv.333（满级）。
RAISE_MAX_EXP = 10000.0

# 每次升级自动恢复的体力（控制奖励幅度，防止体力通货膨胀）
RAISE_LEVEL_UP_STAMINA_RECOVER = 6.0

# 奶茶计数器：每天最多请要喝 12 杯有收益的奶茶（右键菜单喝点 / 滚轮上滚）
MILK_DAILY_LIMIT = 12

# 已通关：等级 Lv.333 且友情点达到 333.33 后置位；此后友情点每天自动 -3（非负）
CLEAR_FRIENDSHIP_DAILY_DECAY = 3.0

# 互动与养成数值映射：stamina/体力, satiety/饱腹, friendship/友情, exp/经验
INTERACTION_REWARDS = {
    # 单击 / 连击
    "touch": {"stamina": -2, "satiety": 0, "friendship": 0.3, "exp": 3},
    "shock": {"stamina": -3, "satiety": 0, "friendship": 0.2, "exp": 2},
    "panic": {"stamina": -3, "satiety": 0, "friendship": 0.1, "exp": 1},
    "angry": {"stamina": -3, "satiety": 0, "friendship": -0.2, "exp": 1},
    # 菜单 / 直接互动
    "menu_drink": {"stamina": 0, "satiety": 5, "friendship": 0.1, "exp": 1, "low_stamina_immune": True},
    "menu_stick": {"stamina": -4, "satiety": 0, "friendship": 0.6, "exp": 5},
    "menu_like": {"stamina": -4, "satiety": 0, "friendship": 0.6, "exp": 5},
    "menu_call": {"stamina": -5, "satiety": 0, "friendship": 0.4, "exp": 5},
    # 拖放 / 记忆
    "eat": {"stamina": 0, "satiety": 5, "friendship": 0.1, "exp": 2, "low_stamina_immune": True},
    "create_memory": {"stamina": -2, "satiety": 0, "friendship": 0.8, "exp": 4},
    "text_drop": {"stamina": -2, "satiety": 0, "friendship": 0.8, "exp": 4},
    # 任务 / 提醒 / 其他
    "complete_task": {"stamina": -1, "satiety": 0, "friendship": 0.4, "exp": 2},
    "clean": {"stamina": -3, "satiety": 0, "friendship": 0.1, "exp": 6},
    "bilibili_manual": {"stamina": -6, "satiety": 0, "friendship": 0.3, "exp": 3},
    "food_reward": {"stamina": 0, "satiety": 10, "friendship": 0.1, "exp": 3, "low_stamina_immune": True},
    # 稀有动作自动播放：陪伴式长期奖励
    "rare_idle": {"stamina": -0.1, "satiety": 0, "friendship": 0.03, "exp": 0.03, "low_stamina_immune": True},
    # 实用功能奖励：以 complete_task 为基准
    "cloud_tape_play": {"stamina": -1, "satiety": 0, "friendship": 0.4, "exp": 2},
    "screenshot": {"stamina": -1, "satiety": 0, "friendship": 0.4, "exp": 2},
}

# 低饱腹度时的临时动作文案（仅在养成系统开启时随机替换）
HUNGRY_LINES = (
    "呜……{nickname}，要肚子饿了……",
    "有点想吃东西了……对了，{nickname}今天吃了啥？",
    "（肚子咕噜噜）{nickname}，给要投喂点吃的吧！",
    "饿了啦！{nickname}，带要去吃好吃的！",
    "再不吃东西，要就得回去冬眠了……{nickname}舍得让我走嘛？！",
)

# 低体力时的临时动作文案（仅在养成系统开启时随机替换）
TIRED_LINES = (
    "{nickname}…要现在好累哦…",
    "呜，没力气陪你闹了……让要歇一下……",
    "现在要的电量不足了……{nickname}晚安！（缩）",
    "{nickname}，别再折腾要了啦……",
    "好累……要快变成一滩蛞蝓了……",
)

# 友情台阶解锁台词：每 37 友情解锁 3 句，共 9 级，最多 27 句；含昵称占位
FRIENDSHIP_LINES = (
    ("{nickname}……要已经记住你了！", "{nickname}，今天也来和要一起玩吗？", "要希望{nickname}能和大家好好相处、互相包容、友善交流！"),
    ("{nickname}，谢谢你的陪伴…", "{nickname}，谢谢你愿意投喂要；；", "要好好睡觉好好吃饭…{nickname}，你也是！"),
    ("要也想和{nickname}玩游戏！", "要吃到好吃的也想分一点给{nickname}！", "来和要一起听歌嘛？LSC、STRANGE POP、ハイファイ新書，{nickname}，你挑一张！"),
    ("{nickname}知道嘛？神秘生物其实不是真正的蛞蝓！", "{nickname}知道嘛？谜之蛞蝓并不是从外星来的！", "{nickname}知道嘛？kaname的性别就是knm啊！"),
    ("{nickname}，为什么晚上偷偷煮面吃！也不让要知道！！", "哼哼……看来下个夺舍的目标对象，就是{nickname}了……", "{nickname}，要偷看了你的浏览器记录…你告诉要，柔情猫娘是什么…（盯"),
    ("梦到了不好的事情！梦里大家离我而去……{nickname}也会离开吗；；", "梦见所有人都被外星人抓走…{nickname}你也是…好可怕；；", "给{nickname}一则忠告：饮料离床远点，瓶盖随时拧紧；；"),
    ("{nickname}，立刻带要出去吃牛肉面！牛肉饭也可以！！", "{nickname}，要现在命令你，监督本蛞蝓练歌！", "{nickname}！要想决定你穿什么衣服！！做好觉悟吧w"),
    ("{nickname}，在要看不到你的时候，你会在想要的事情么…", "谢谢{nickname}！！要，好开心…", "好喜欢直播哦！{nickname}看要的直播也会很开心嘛？"),
    ("{nickname}，约好了，一直陪伴着要，一起加油生活吧！", "能参与{nickname}的生活感觉很好 可能是邪恶蛞蝓的侵略性", "要很贪心，要还想做更多事，想思考更多、创造更多……"),
)

RAISE_PANEL_COLOR = "#96b5dd"

# 便签条配色：只取现实中常见便利贴的颜色（黄/粉/橙/绿/蓝/紫）
NOTE_COLORS = ("#F2E39B", "#F0CFD9", "#EDD3AC", "#C9DEC2", "#C3D9EE", "#DCCDE7")

# 单击时若存在未完成任务，随机挑选的提醒文案
TASK_REMINDERS = (
    "「{}」的任务完成了么？",
    "该做「{}」咯！",
    "别忘了「{}」哦～",
)

# 动作触发文案：触发对应动作时，用气泡显示一句要口吻的台词（随机挑选）。
# 例外：待机/停靠为循环状态不配文案。
ACTION_LINES = {
    "touch": ("好哦，摸摸头～", "谢谢摸摸；；", "要也很想摸摸你！"),
    "shock": ("变态！不要乱碰啦！", "哼，你这个人……", "干嘛！！"),
    "panic": ("别这样！！", "要、要慌掉了……", "所以说，请适可而止！"),
    "angry": ("要生气了哦！", "喂——不要太过分！", "想被蛞蝓人揍飞吗？"),
    "drag": ("呜哇——放要下来！", "要、要被吊起来了……", "请不要把要丢走；；"),
    "eat": ("啊呜啊呜……谢谢投喂！", "这个要就收下啦（唔姆唔姆）", "呀米呀米～"),
    "question": ("咦？这个……奇怪，存不下来诶", "唔？你想让要记住什么呀？", "啥玩意儿这个是？"),
    "clean": ("嘿咻嘿咻…好，擦干净咯！", "屏幕亮晶晶～", "要喜欢做清洁！你也喜欢吗？太好了！"),
    "menu_drink": ("咕噜咕噜……奶茶最棒了！", "唔——活过来了！", "真奶 + 好茶 + 无糖 = 一杯健康的奶茶！"),
    "menu_stick": ("贴贴！", "你怎么这么黏人呀… ww", "嗯嗯…贴贴也会让你很安心呢…"),
    "menu_like": ("诶？！我、我吗……", "干嘛！突然说这种话……", "不过，『喜欢』说多了可是会贬值的！"),
    "menu_call": ("谢谢打call；；", "请一直为要应援哦～", "收到！要也为你应援哦！！加油加油！！！"),
    "yes": ("记住啦！交给要吧！", "嗯嗯，已经好好记住了哦", "要会好好保存这个的！"),
    "praise": ("做得漂亮！给你点赞！", "任务完成！好厉害！", "👍真棒！"),
    "tongue": ("收到！要会提醒你的～", "到时间了要会叫你的！", "要会准时喊你的！所以，要开播时你也得准时来！"),
    "shout": ("时间到——！！快看过来！！", "喂——！时间到了啦！！", "起床啦！快起床！……诶？原来不是叫你起床嘛"),
    "want": ("你是不是想要啦www", "人，你好像好想kaname；；", "等等，让要想想…今天要写什么动态好呢…"),
}

# 稀有动画池台词：每个 GIF 对应 3 句。
RARE_LINES = {
    "A/启动.gif": ("可爱小蛞蝓突然出现！！", "人，早/上中下午/晚好！", "要回来了！有没有想我ww"),
    "B/启动.gif": ("要启动！", "要努力赚钱！", "人，你是不是又买小铁皮小塑料小纸片了！"),
    "A/举牌.gif": ("一百昏！", "要觉得你很棒！", "雲记忆真的都很强！"),
    "A/口水.gif": ("看着好好吃！想要吃掉！！", "要流口水了…", "要按时吃饭！"),
    "A/哼哼.gif": ("哼哼～", "要现在心情不错哦～", "今天也在浴室唱了歌！感觉挺好的！"),
    "A/喝茶.gif": ("来杯茶休息一下吧！", "饮茶先啦～", "今天你想喝什么茶？"),
    "A/对手指.gif": ("那个……理理要？", "你…没把要忘记吧；；", "你还在嘛…要有点担心！"),
    "A/疑惑.gif": ("咦？这是什么呀？", "要不太懂诶…（脑袋空空）", "看不懂！人，你来教教要！"),
    "A/拉泪.gif": ("泪，流了下来", "不要离开要……", "多给要的动态评论！多跟要发弹幕聊聊天！"),
    "A/灵光.gif": ("要确信已发现了占领星球的方法，可惜这里空白的地方太小，写不下！", "要又想到一个好主意了！", "居然…居然还能这样！"),
    "A/端详.gif": ("这是在干啥？让要看看", "盯着你看哦～", "让要想想怎么能骇入你的电脑……没有，开玩笑啦！"),
    "A/震惊.gif": ("震惊！竟然有这种事！", "要惊呆了！", "这...这这这，这这这！！！"),
    "A/喜欢.gif": ("希望明天也会见到你～要会在这里一直陪着你的！", "是的，要真的很喜欢唱歌！！", "苹果 蓝莓 砂糖橘 (≧ω≦)"),
    "A/上工.gif": ("上工上工！你也得工！", "要加油干活啦！", "唔…工作真的好难捏！"),
    "B/中指.gif": ("干嘛不理要！", "要怀疑你是DD！", "请尊重kaname的想法！"),
    "B/噗呲.gif": ("这个……感觉挺微妙呢w", "感觉还是挺有趣的www", "这个有点生草ww"),
    "B/思考.gif": ("好难懂欸；；", "好深奥哦……", "听不懂欸～"),
    "B/扣脸.gif": ("要对很多事情其实不太明白…", "要也有很坚持的准则！！", "这个是否有点……"),
    "B/抱抱.gif": ("如果感到辛苦的话…就来要这里吧～", "奖励你一个赛博拥抱！", "人……你已经很努力了……要一直都看着呢……；；"),
    "B/捏脸.gif": ("喂！干什么！", "别捏我啦！", "虽然要确实想成为有用的事物…但不是让你这么用的啦！！"),
    "B/捏鼻.gif": ("何异味……", "二次元味太冲了w", "染上班味就不好了！要适当休息哦！"),
    "B/无语.gif": ("……无语了啦！", "啊这……", "人类的世界好复杂"),
    "B/比x.gif": ("禁止无视要！", "不可以做坏事哦～", "所以说，别那么容易就把要忘了！！"),
    "B/浇水.gif": ("嘿嘿 浇浇水！", "还在发呆吗？要给你浇浇水w", "你渴了吧？给你来点水哦～"),
    "B/阴险.gif": ("在干什么呀……", "我会一直盯着你的👁️\u2060👁️……", "别忘了蛞蝓人可是邪恶的存在～"),
    "dlc/可恶.gif": ("可恶！不准你背叛要！", "感觉你有点受欢迎了… 你朋友太多了啊… 要觉得你有要就足够了…", "（特别特别凶，咬一口也是特别特别疼）"),
}



# ---------------------------------------------------------------------------
# GIF 素材与动作映射（保持画师原始文件名，不重命名）
# ---------------------------------------------------------------------------
ACTION_GIFS = {
    "idle_day": "A/戳戳.gif",
    "idle_night": "dlc/睡了.gif",
    "touch": "dlc/摸头.gif",
    "shock": "dlc/变态！.gif",
    "panic": "A/慌.gif",
    "angry": "A/生气.gif",
    "drag": "A/上吊.gif",
    "eat": "B/吃薯片.gif",
    "question": "A/疑惑.gif",
    "clean": "B/我擦.gif",
    "menu_drink": "B/摇奶茶.gif",
    "menu_stick": "dlc/贴脸.gif",
    "menu_like": "B/害羞.gif",
    "menu_call": "A/鼓掌.gif",
    "wall": "B/扶墙.gif",
    "box": "B/纸箱.gif",
    "yes": "B/yes.gif",
    "praise": "A/点赞.gif",
    "tongue": "B/吐舌.gif",
    "shout": "dlc/大叫.gif",
    "want": "A/想要.gif",
}

# 稀有动画池：阈值越高触发概率越低。
# 空闲时在 [60,180] 秒随机间隔后掷 [0,1] 随机数，命中第一个 随机数 > 阈值 的条目即播放。
# 其中唯一一个 0 阈值动作为保底机制，保证每次定时器走完必然出现稀有动作。
RARE_POOL = [
    ("B/启动.gif", 0.935),
    ("A/启动.gif", 0.905),
    ("B/中指.gif", 0.875),
    ("A/口水.gif", 0.845),
    ("A/哼哼.gif", 0.815),
    ("A/喝茶.gif", 0.785),
    ("A/对手指.gif", 0.755),
    ("A/拉泪.gif", 0.725),
    ("A/灵光.gif", 0.695),
    ("A/端详.gif", 0.665),
    ("A/震惊.gif", 0.635),
    ("A/举牌.gif", 0.605),
    ("B/噗呲.gif", 0.575),
    ("A/喜欢.gif", 0.545),
    ("B/思考.gif", 0.515),
    ("B/扣脸.gif", 0.485),
    ("B/抱抱.gif", 0.455),
    ("B/捏脸.gif", 0.425),
    ("B/捏鼻.gif", 0.395),
    ("B/无语.gif", 0.365),
    ("B/比x.gif", 0.335),
    ("B/浇水.gif", 0.305),
    ("B/阴险.gif", 0.275),
    ("dlc/可恶.gif", 0.245),
    ("A/疑惑.gif", 0.215),
    ("A/上工.gif", 0.000),
]

# 贴边停靠配置：边缘 -> (动作键, 是否水平镜像, 是否上下颠倒, 鼠标离开时的定帧)
# 定帧为该 GIF 中“身体藏在边缘后、只露一只手扒着”的画面（0 号为停靠初始帧）。
WALL_EDGES = {
    "right": ("wall", False, False, 4),
    "left": ("wall", True, False, 4),
    "bottom": ("box", False, False, 4),
    "top": ("box", False, True, 4),
}

# 10 秒时间窗口内累计互动次数对应的反应（>=4 次都是生气）
CLICK_REACTIONS = {1: "touch", 2: "shock", 3: "panic", 4: "angry"}

# 快捷入口：截图 / Ctrl+左键打开网易云歌单网页版
SCREENCLIP_URI = "ms-screenclip:"
SNIPPING_TOOL_PATH = r"C:\Windows\System32\SnippingTool.exe"
NETEASE_PLAYLIST_URL = (
    "https://music.163.com/playlist?id=17960262465"
    "&uct2=U2FsdGVkX1/es2HhJ9IR1/JlPBIeZcteNP2qfmKUik8="
)
