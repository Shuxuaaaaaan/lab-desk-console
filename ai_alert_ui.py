import re
from typing import Optional
from PIL import Image, ImageDraw

LCD_WIDTH = 128
LCD_HEIGHT = 64

# ------------------------------------------------------------------------------
# 1. 官方 SVG 矢量光栅化 32x32 精确位图
#    AI 模型：@lobehub/icons-static-svg (claude / openai / gemini / deepseek)
#    定时提醒：Google Material Symbols Rounded Filled (auto_stories / coffee / directions_walk)
#    经 PyQt6 QSvgRenderer 抗锯齿渲染并按阈值二值化生成，保持 100% 官方比例。
# ------------------------------------------------------------------------------

OFFICIAL_MODEL_SPRITES: dict[str, list[str]] = {
    "claude": [
        "00000000000000000000000000000000",
        "00000000011000000000000000000000",
        "00000000111100000111000000000000",
        "00000000111100000111000000000000",
        "00000000011100000111000001000000",
        "00000000011110000110000011100000",
        "00000000001110000110000111100000",
        "00011100001111000110001111000000",
        "00011111000111000110011111000000",
        "00001111100111100110111110000000",
        "00000011110011101101111100000000",
        "00000001111111111111111000000000",
        "00000000011111111111111000000000",
        "00000000001111111111110000111110",
        "00000000000011111111111111111100",
        "01111111110001111111111111100000",
        "00111111111111111111111000000000",
        "00000000000001111111111111110000",
        "00000000000111111111111111111110",
        "00000000011111111111110000111110",
        "00000000111101111111111000000000",
        "00000011110011101111111100000000",
        "00000111100011011011101110000000",
        "00001110000110011001110111000000",
        "00000000001100011000111001100000",
        "00000000011100011000111000110000",
        "00000000111000011000011100000000",
        "00000000110000011000001100000000",
        "00000000100000111000000100000000",
        "00000000000000111000000000000000",
        "00000000000000010000000000000000",
        "00000000000000000000000000000000",
    ],
    "gpt": [
        "00000000000000000000000000000000",
        "00000000000111110000000000000000",
        "00000000011111111100000000000000",
        "00000000111000001111111110000000",
        "00000001110000001111111111000000",
        "00000001100000111100000011100000",
        "00000001000001110000000001110000",
        "00000111000111100000100000110000",
        "00001111000110000011111000011000",
        "00011011000110001111011110011000",
        "00110011000110011100000111011000",
        "01110011000111111110000011111000",
        "01100011000111100111100000111000",
        "01100011000110000001110000011100",
        "01100011000110000001111100001100",
        "01100011100110000001101111000110",
        "01100001111110000001100011000110",
        "00110000111110000001100011000110",
        "00111000001111000011100011000110",
        "00011100000011100111100011000110",
        "00011111000001111111100011001100",
        "00011011110001111001100011001100",
        "00011000111111100001100011111000",
        "00011000001110000001100011110000",
        "00001100000000000111100011000000",
        "00001110000000011110000010000000",
        "00000111000001111000000110000000",
        "00000011111111100000001100000000",
        "00000000111111110000111000000000",
        "00000000000000111111110000000000",
        "00000000000000001111000000000000",
        "00000000000000000000000000000000",
    ],
    "gemini": [
        "00000000000000000000000000000000",
        "00000000000000000000000000000000",
        "00000000000000000000000000000000",
        "00000000000000011000000000000000",
        "00000000000000011000000000000000",
        "00000000000000111100000000000000",
        "00000000000000111100000000000000",
        "00000000000001111110000000000000",
        "00000000000001111110000000000000",
        "00000000000011111111000000000000",
        "00000000000111111111100000000000",
        "00000000001111111111110000000000",
        "00000000011111111111111000000000",
        "00000001111111111111111110000000",
        "00000111111111111111111111100000",
        "00011111111111111111111111111000",
        "00011111111111111111111111111000",
        "00000111111111111111111111100000",
        "00000001111111111111111110000000",
        "00000000011111111111111000000000",
        "00000000001111111111110000000000",
        "00000000000111111111100000000000",
        "00000000000011111111000000000000",
        "00000000000001111110000000000000",
        "00000000000001111110000000000000",
        "00000000000000111100000000000000",
        "00000000000000111100000000000000",
        "00000000000000011000000000000000",
        "00000000000000011000000000000000",
        "00000000000000000000000000000000",
        "00000000000000000000000000000000",
        "00000000000000000000000000000000",
    ],
    "deepseek": [
        "00000000000000000000000000000000",
        "00000000000000000000000000000000",
        "00000000000000000000000000000000",
        "00000000000000000000000000000000",
        "00000000000000000000000000000000",
        "00000000000000111000010000000000",
        "00000001111111110000011000000000",
        "00000111111111110000011110000110",
        "00001111111111111000011110111110",
        "00011111111111111100011111111100",
        "00111111111111111110001111111100",
        "00111111111111111111000111111000",
        "01111111111111111111110111000000",
        "01100000111111111111111111000000",
        "01100000001111111001111111000000",
        "01100000000111111100111111000000",
        "01110000000001111100011111000000",
        "01110000000001111111111110000000",
        "00110000000000111111111110000000",
        "00111000000000011111111100000000",
        "00111100000000001111111100000000",
        "00011110000110001111111000000000",
        "00001111000111000111110000000000",
        "00000111110111110011111100000000",
        "00000011111111111111111110000000",
        "00000001111111111100000000000000",
        "00000000001111110000000000000000",
        "00000000000000000000000000000000",
        "00000000000000000000000000000000",
        "00000000000000000000000000000000",
        "00000000000000000000000000000000",
        "00000000000000000000000000000000",
    ],
}

TIMER_SPRITES: dict[str, list[str]] = {
    "focus": [
        "00000000000000000000000000000000",
        "00000000000000000000000000000000",
        "00000000000000000000000001000000",
        "00000000000000000000000011000000",
        "00000000000000000000000111000000",
        "00000000000000000000001111000000",
        "00000111111110000000011111000000",
        "00011111111111100000111111001000",
        "00111111111111110001111111001100",
        "00111111111111110011111111001100",
        "00111111111111110011111111001100",
        "00111111111111110011111111001100",
        "00111111111111110011111111001100",
        "00111111111111110011111111001100",
        "00111111111111110011111110001100",
        "00111111111111110011111100001100",
        "00111111111111110011111000001100",
        "00111111111111110011110000001100",
        "00111111111111110011100000001100",
        "00111111111111110010000000001100",
        "00111111111111110000000000001100",
        "00111111111111110000000000001100",
        "00111111111111110011111111111100",
        "00111111111111111111111111111100",
        "00011000000001111110000000011000",
        "00000000000000011000000000000000",
        "00000000000000000000000000000000",
        "00000000000000000000000000000000",
        "00000000000000000000000000000000",
        "00000000000000000000000000000000",
        "00000000000000000000000000000000",
        "00000000000000000000000000000000",
    ],
    "break": [
        "00000000000000000000000000000000",
        "00000000000000000000000000000000",
        "00000000000000000000000000000000",
        "00000000000000000000000000000000",
        "00000000000000000000000000000000",
        "00000011111111111111111111100000",
        "00000011111111111111111111110000",
        "00000011000000000000001100110000",
        "00000011000000000000001100010000",
        "00000011000000000000001100110000",
        "00000011000000000000001100110000",
        "00000011000000000000011101110000",
        "00000011111111111111111111100000",
        "00000011111111111111111110000000",
        "00000011111111111111111100000000",
        "00000011111111111111111100000000",
        "00000011111111111111111100000000",
        "00000011111111111111111000000000",
        "00000001111111111111111000000000",
        "00000001111111111111110000000000",
        "00000000111111111111100000000000",
        "00000000011111111111000000000000",
        "00000000000111111110000000000000",
        "00000000000000000000000000000000",
        "00000000000000000000000000000000",
        "00000001111111111111111110000000",
        "00000011111111111111111111000000",
        "00000000000000000000000000000000",
        "00000000000000000000000000000000",
        "00000000000000000000000000000000",
        "00000000000000000000000000000000",
        "00000000000000000000000000000000",
    ],
    "sedentary": [
        "00000000000000000000000000000000",
        "00000000000000000000000000000000",
        "00000000000000000000000000000000",
        "00000000000000001110000000000000",
        "00000000000000001111000000000000",
        "00000000000000001111000000000000",
        "00000000000000001111000000000000",
        "00000000000000000000000000000000",
        "00000000000000000000000000000000",
        "00000000000001111000000000000000",
        "00000000000111111100000000000000",
        "00000000011111111110000000000000",
        "00000000111001111111000000000000",
        "00000000110001111111100000000000",
        "00000000110001111001110000000000",
        "00000000110011111000111100000000",
        "00000000010011111000001100000000",
        "00000000000011111000000000000000",
        "00000000000011111000000000000000",
        "00000000000011111100000000000000",
        "00000000000111011110000000000000",
        "00000000000111000110000000000000",
        "00000000000110000110000000000000",
        "00000000000110000110000000000000",
        "00000000000110000110000000000000",
        "00000000001110000110000000000000",
        "00000000001100000110000000000000",
        "00000000001100000110000000000000",
        "00000000001100000110000000000000",
        "00000000001000000010000000000000",
        "00000000000000000000000000000000",
        "00000000000000000000000000000000",
    ],
}

# ------------------------------------------------------------------------------
# 2. 模型归类与极简状态字典（零冗余废话，仅保留品牌 + 大字状态词）
# ------------------------------------------------------------------------------

AI_BRAND_LABELS = {
    "claude": "CLAUDE",
    "gpt": "GPT",
    "gemini": "GEMINI",
    "deepseek": "DEEPSEEK",
}

AI_STATE_WORDS = {
    "interrupt": ("STOP!", True),
    "input": ("INPUT", False),
    "question": ("ASK ?", False),
    "done": ("DONE", False),
}

TIMER_STATE_META = {
    "focus": ("POMODORO", "FOCUS", False),
    "break": ("POMODORO", "BREAK", False),
    "sedentary": ("HEALTH", "MOVE!", True),
}

IGNORED_APP_KEYWORDS = (
    "工位中控台",
    "labdesk",
    "qq",
    "wechat",
    "weixin",
    "tim",
    "dingtalk",
    "feishu",
    "lark",
    "outlook",
    "thunderbird",
    "mail",
)

# 仅按底层模型归属映射：AGY/Antigravity/Gemini -> gemini，Codex/ChatGPT/Copilot -> gpt
_MODEL_RULES: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    ("gemini", "GEMINI", ("antigravity", "agy", "gemini")),
    ("gpt", "GPT", ("openai.codex", "codex", "chatgpt", "openai", "gpt", "copilot")),
    ("claude", "CLAUDE", ("claude", "anthropic")),
    ("deepseek", "DEEPSEEK", ("deepseek",)),
)

_AI_TEXT_FALLBACK_KEYWORDS = (
    "claude",
    "codex",
    "antigravity",
    "gemini",
    "deepseek",
    "openai",
    "chatgpt",
    "cursor",
    "windsurf",
    "copilot",
    "agent finished",
    "agent interrupted",
    "agent needs",
    "waiting for approval",
    "approval required",
    "needs your input",
    "need input",
    "请求批准",
    "等待输入",
    "需要介入",
    "等待确认",
)

_EXPLICIT_DONE_HEADS = (
    "agent finished",
    "task finished",
    "task complete",
    "task completed",
    "finished:",
    "completed:",
    "已完成",
    "任务完成",
)
_EXPLICIT_INTERRUPT_HEADS = (
    "agent interrupted",
    "agent failed",
    "agent error",
    "task aborted",
    "execution failed",
    "interrupted:",
    "aborted:",
    "error:",
    "failed:",
    "任务中断",
    "执行中断",
    "执行失败",
)
_EXPLICIT_INPUT_HEADS = (
    "agent needs input",
    "agent needs approval",
    "waiting for approval",
    "waiting for input",
    "approval required",
    "permission required",
    "confirm command",
    "需要确认",
    "等待输入",
    "请求批准",
)
_EXPLICIT_QUESTION_HEADS = (
    "agent question",
    "needs clarification",
    "question:",
    "请决定",
    "请选择",
)

_INTERRUPT_CUES = (
    "interrupted",
    "interrupt",
    "aborted",
    "terminated",
    "crashed",
    "exception",
    "rate limit",
    "quota exceeded",
    "timed out",
    "timeout",
    "stopped unexpectedly",
    "execution failed",
    "task failed",
    "tool failed",
    "中断",
    "已中止",
    "已终止",
    "运行失败",
    "执行失败",
    "报错",
    "额度耗尽",
    "超时",
)

_INPUT_CUES = (
    "need input",
    "needs input",
    "needs your input",
    "waiting for input",
    "waiting for your input",
    "waiting for confirmation",
    "waiting for approval",
    "approval",
    "approve",
    "permission",
    "allow this",
    "allow tool",
    "run command",
    "confirm command",
    "press enter",
    "y/n",
    "[y/n]",
    "需要输入",
    "等待输入",
    "请输入",
    "等待确认",
    "请确认",
    "请求批准",
    "需要批准",
    "需要审批",
    "允许执行",
    "授权",
)

_QUESTION_TAIL_CUES = (
    "please decide",
    "please choose",
    "which option",
    "which one",
    "would you like",
    "do you want",
    "should i",
    "could you clarify",
    "let me know which",
    "let me know if you want",
    "what would you prefer",
    "请你决定",
    "请决定",
    "请选择",
    "请你选择",
    "你希望",
    "你更倾向",
    "你想先",
    "是否需要",
    "需要我继续",
    "还是优先",
)

_DONE_CUES = (
    "finished",
    "completed",
    "complete",
    "done",
    "succeeded",
    "success",
    "ready for review",
    "all set",
    "已完成",
    "完成",
    "已生成",
    "已写入",
    "已同步",
    "就绪",
)


def classify_ai_notification(app_name: str, aumid: str, texts: list[str]) -> Optional[dict]:
    """
    识别 Windows Toast 通知对应的模型家族（Gemini / GPT / Claude / DeepSeek）与四态状态:
      - AGY / Antigravity / Gemini -> gemini
      - Codex / ChatGPT / OpenAI / Copilot -> gpt
      - Claude / Anthropic -> claude
      - DeepSeek -> deepseek
    """
    app_l = (app_name or "").strip().lower()
    aumid_l = (aumid or "").strip().lower()
    clean_texts = [t.strip() for t in (texts or []) if t and t.strip()]
    joined_l = " ".join(clean_texts).lower()

    if any(ig in app_l for ig in IGNORED_APP_KEYWORDS):
        return None

    provider = ""
    brand = ""
    source_space = f"{app_l} {aumid_l}"
    for m_key, b_lbl, kws in _MODEL_RULES:
        if any(k in source_space for k in kws):
            provider = m_key
            brand = b_lbl
            break

    if not provider:
        for m_key, b_lbl, kws in _MODEL_RULES:
            if any(k in joined_l for k in kws):
                provider = m_key
                brand = b_lbl
                break

    if not provider:
        if any(k in joined_l for k in _AI_TEXT_FALLBACK_KEYWORDS) or any(
            k in source_space for k in ("cursor", "windsurf", "trae", "kiro")
        ):
            provider = "gemini"
            brand = "AI"
        else:
            return None

    state = _classify_ai_state(clean_texts)
    word, _ = AI_STATE_WORDS[state]
    return {
        "provider": provider,
        "brand": brand,
        "state": state,
        "message": f"{brand} {word}".strip(),
    }


def _classify_ai_state(texts: list[str]) -> str:
    if not texts:
        return "done"

    full = "\n".join(texts).strip()
    full_l = full.lower()
    head_l = " ".join(texts[:2])[:140].lower()

    if any(k in head_l for k in _EXPLICIT_INTERRUPT_HEADS):
        return "interrupt"
    if any(k in head_l for k in _EXPLICIT_INPUT_HEADS):
        return "input"
    if any(k in head_l for k in _EXPLICIT_QUESTION_HEADS):
        return "question"
    if any(k in head_l for k in _EXPLICIT_DONE_HEADS):
        return "done"

    lines = [ln.strip() for ln in re.split(r"[\r\n]+", full) if ln.strip()]
    tail = (lines[-1] if lines else full)[-240:]
    tail_l = tail.lower()

    if any(k in tail_l for k in _INPUT_CUES) or (len(full_l) < 260 and any(k in full_l for k in _INPUT_CUES)):
        return "input"
    if any(k in tail_l for k in _INTERRUPT_CUES) or (len(full_l) < 240 and any(k in full_l for k in _INTERRUPT_CUES)):
        return "interrupt"
    tail_clean = tail.rstrip(" \"'”’）》】)]")
    if tail_clean.endswith(("?", "？")) or any(k in tail_l for k in _QUESTION_TAIL_CUES):
        return "question"
    if any(k in full_l for k in _DONE_CUES):
        return "done"
    return "done"


# ------------------------------------------------------------------------------
# 3. 统一极简提醒卡片渲染引擎 (128x64)
#    完全一致的设计语言：1px 极简圆角外框 + 左侧 32x32 官方 SVG 图标 + 右侧品牌 + 2x 大号状态词
# ------------------------------------------------------------------------------

def _resolve_helpers(helpers: Optional[dict]) -> dict:
    if helpers is not None:
        return helpers
    import lcd_ui
    return {
        "draw_px_text": lcd_ui.draw_px_text,
        "px_text_width": lcd_ui.px_text_width,
        "draw_sprite": lcd_ui.draw_sprite,
    }


def _infer_timer_state(message: str, explicit_state: str) -> str:
    st = (explicit_state or "").strip().lower()
    if st in TIMER_STATE_META:
        return st
    ml = (message or "").lower()
    if any(k in ml for k in ("break", "rest", "relax", "休息")):
        return "break"
    if any(k in ml for k in ("focus", "work", "study", "专注", "学习")):
        return "focus"
    return "sedentary"


def render_alert_frame(
    kind: str,
    message: str,
    flash_invert: bool = False,
    ai_provider: str = "",
    ai_state: str = "",
    ai_brand: str = "",
    helpers: Optional[dict] = None,
) -> bytes:
    """
    统一极简卡片：
      - 外框：全系列统一的 1px 切角极简框，克制不杂乱
      - 左区：32x32 官方矢量 SVG 图标
      - 右区：上部极简品牌标，下部大号 2x 状态词（紧急态如 STOP!/MOVE! 反白块强调）
    """
    h = _resolve_helpers(helpers)
    draw_px = h["draw_px_text"]
    px_w = h["px_text_width"]
    draw_sp = h["draw_sprite"]

    im = Image.new("1", (LCD_WIDTH, LCD_HEIGHT), 0)
    d = ImageDraw.Draw(im)

    if kind == "ai":
        prov = (ai_provider or "").strip().lower()
        st = (ai_state or "").strip().lower()
        if prov not in OFFICIAL_MODEL_SPRITES:
            msg_l = (message or "").lower()
            for pk, _, kws in _MODEL_RULES:
                if any(k in msg_l for k in kws):
                    prov = pk
                    break
            if prov not in OFFICIAL_MODEL_SPRITES:
                prov = "claude"
        if st not in AI_STATE_WORDS:
            msg_l = (message or "").lower()
            if any(k in msg_l for k in ("interrupt", "abort", "err", "fail", "stop")):
                st = "interrupt"
            elif any(k in msg_l for k in ("question", "ask", "choose", "?")):
                st = "question"
            elif any(k in msg_l for k in ("done", "finish", "complete", "ok")):
                st = "done"
            else:
                st = "input"

        brand = (ai_brand or AI_BRAND_LABELS.get(prov, "AI"))[:9]
        status_word, is_urgent = AI_STATE_WORDS[st]
        sprite_rows = OFFICIAL_MODEL_SPRITES[prov]
    else:
        st = _infer_timer_state(message, ai_state)
        def_brand, status_word, is_urgent = TIMER_STATE_META[st]
        brand = (ai_brand or def_brand)[:9]
        sprite_rows = TIMER_SPRITES[st]

    # 1. 统一 1px 极简圆角外框（零斜线、零多余点缀）
    d.rectangle((2, 2, 125, 61), outline=1)
    for cx, cy in ((2, 2), (125, 2), (2, 61), (125, 61)):
        d.point((cx, cy), fill=0)

    # 2. 左侧 32x32 官方 SVG 图标 (留足四周呼吸感留白)
    draw_sp(d, 11, 16, sprite_rows, scale=1, fill=1)

    # 3. 右侧极简两行排版 (x0=54)
    rx = 54
    draw_px(d, rx, 14, brand, scale=1, fill=1)

    if is_urgent:
        sw = px_w(status_word, scale=2)
        pw = sw + 8
        bx0 = rx - 2
        bx1 = min(121, bx0 + pw)
        d.rectangle((bx0, 27, bx1, 47), fill=1)
        draw_px(d, bx0 + max(1, (bx1 - bx0 + 1 - sw) // 2), 30, status_word, scale=2, fill=0)
    else:
        draw_px(d, rx, 30, status_word, scale=2, fill=1)

    raw = im.tobytes()
    return bytes(b ^ 0xFF for b in raw) if flash_invert else raw
