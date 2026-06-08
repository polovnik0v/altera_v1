import re
from datetime import date, datetime, timedelta
from typing import Set

import httpx
from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    Message,
    ReplyKeyboardMarkup,
)

from bot.services.api_client import api_client

router = Router()

# ── Онбординг: состояния ──────────────────────────────────────────────────────
_OB_AWAITING_CONTEXT    = "awaiting_context"
_OB_AWAITING_PROFILE    = "awaiting_profile_confirm"
_OB_AWAITING_PLAN       = "awaiting_plan_confirm"
_OB_AWAITING_PLAN_EDIT  = "awaiting_plan_edit"

_user_ob_state: dict[str, str] = {}  # tg_id → текущий шаг онбординга
_pending_ob: dict[str, dict]   = {}  # tg_id → {preferences, tasks, raw_message, profile_saved}
_onboarding_users: Set[str]    = set()

# ── Emoji палитра ──────────────────────────────────────────────────────────────
_STATUS_EMOJI = {"backlog": "📋", "scheduled": "📅", "done": "✅", "cancelled": "❌"}
_CATEGORY_EMOJI = {"work": "💼", "personal": "👤", "health": "🏃"}
_BLOCK_EMOJI = {
    "focus": "🎯", "admin": "🗂", "break": "☕",
    "recovery": "🌿", "planning": "📊", "milestone": "🏆",
}
_PERIOD_LABEL = {"day": "День", "week": "Неделя", "month": "Месяц", "year": "Год"}
_SKIP_REASONS = {
    "tired":     "😴 Устал",
    "no_time":   "⏰ Не было времени",
    "postponed": "📌 Отложил",
    "cancelled": "❌ Отменил",
    "other":     "✍️ Другое",
}
_WEEKDAYS_RU = {
    0: "Понедельник", 1: "Вторник", 2: "Среда",
    3: "Четверг", 4: "Пятница", 5: "Суббота", 6: "Воскресенье",
}

# Тексты кнопок главного меню
_BTN_PLAN_DAY   = "📅 План на завтра"
_BTN_PLAN_WEEK  = "📅 На неделю"
_BTN_PLAN_MONTH = "📅 На месяц"
_BTN_TASKS      = "📋 Задачи"
_BTN_RETRO      = "📊 Ретро дня"
_BTN_PROFILE    = "👤 Профиль"


# ── Клавиатуры ────────────────────────────────────────────────────────────────

def _main_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=_BTN_PLAN_DAY),   KeyboardButton(text=_BTN_PLAN_WEEK)],
            [KeyboardButton(text=_BTN_TASKS),       KeyboardButton(text=_BTN_RETRO)],
            [KeyboardButton(text=_BTN_PROFILE),     KeyboardButton(text=_BTN_PLAN_MONTH)],
        ],
        resize_keyboard=True,
        input_field_placeholder="Напиши задачу или выбери действие…",
    )


def _profile_confirm_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="✅ Всё верно",  callback_data="ob:profile_ok"),
        InlineKeyboardButton(text="✏️ Изменить", callback_data="ob:profile_redo"),
    ]])


def _plan_confirm_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Принять план", callback_data="ob:plan_ok")],
        [
            InlineKeyboardButton(text="✏️ Изменить",    callback_data="ob:plan_edit"),
            InlineKeyboardButton(text="🔄 Перестроить", callback_data="ob:plan_redo"),
        ],
    ])


def _after_task_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="📅 Построить план", callback_data="plan:day"),
        InlineKeyboardButton(text="📋 Все задачи",     callback_data="show:tasks"),
    ]])


def _task_row_keyboard(task_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="✅ Выполнено",  callback_data=f"done:{task_id}"),
        InlineKeyboardButton(text="⏭ Пропустить", callback_data=f"skip_ask:{task_id}"),
    ]])


def _skip_reason_keyboard(task_id: int) -> InlineKeyboardMarkup:
    items = list(_SKIP_REASONS.items())
    rows = []
    for i in range(0, len(items), 2):
        row = [InlineKeyboardButton(text=items[i][1], callback_data=f"skip:{task_id}:{items[i][0]}")]
        if i + 1 < len(items):
            row.append(InlineKeyboardButton(text=items[i + 1][1], callback_data=f"skip:{task_id}:{items[i + 1][0]}"))
        rows.append(row)
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _plan_tasks_keyboard(selected_task_ids: list, tasks_by_id: dict) -> InlineKeyboardMarkup | None:
    active = [tid for tid in selected_task_ids if tid in tasks_by_id][:8]
    if not active:
        return None
    rows = []
    for tid in active:
        title = tasks_by_id[tid].get("text", f"Задача #{tid}")
        short = title[:28] + "…" if len(title) > 28 else title
        rows.append([
            InlineKeyboardButton(text=f"✅ {short}", callback_data=f"done:{tid}"),
            InlineKeyboardButton(text="⏭",           callback_data=f"skip_ask:{tid}"),
        ])
    return InlineKeyboardMarkup(inline_keyboard=rows)


# ── Утилиты ───────────────────────────────────────────────────────────────────

async def _safe_answer(message: Message, text: str, **kwargs) -> None:
    await message.answer(text[:4000], parse_mode="HTML", **kwargs)


def _confidence_bar(confidence: float) -> str:
    filled = round(confidence * 10)
    return f"{'█' * filled}{'░' * (10 - filled)} {int(confidence * 100)}%"


def _is_date_str(s: str) -> bool:
    return bool(s and re.match(r"^\d{4}-\d{2}-\d{2}$", s))


# ── Форматирование ─────────────────────────────────────────────────────────────

def _onboarding_intro() -> str:
    return (
        "📝 <b>Расскажи о себе одним сообщением</b>\n\n"
        "Чем больше контекста — тем точнее план. Полезно указать:\n\n"
        "• Чем занимаешься и какой график\n"
        "• Когда встаёшь и ложишься\n"
        "• Рабочие окна и ограничения\n"
        "• Долгосрочные цели\n"
        "• Конкретные задачи, которые нужно трекать\n\n"
        "<i>Пример:</i>\n"
        "<blockquote>Я разработчик, работаю 10:00–18:00, встаю в 8:00, ложусь в 23:30. "
        "Цели на 3 месяца: запустить MVP и наладить спорт. "
        "Сейчас нужно: подготовить демо, написать pitch deck, 3 раза сходить на тренировку.</blockquote>"
    )


def _format_profile_preview(preferences: dict, tasks: list) -> str:
    """Карточка профиля с задачами для подтверждения во время онбординга."""
    lines = ["👤 <b>Вот что я понял — проверь, всё ли верно</b>\n"]

    if preferences.get("about"):
        lines.append(f"<i>{preferences['about'][:200]}</i>\n")
    if preferences.get("occupation"):
        lines.append(f"💼 <b>Занятость:</b> {preferences['occupation']}")
    wake, sleep = preferences.get("wake_time"), preferences.get("sleep_time")
    if wake or sleep:
        lines.append(f"🌅 <b>Режим:</b> подъём {wake or '?'} · сон {sleep or '?'}")
    windows = preferences.get("work_windows") or []
    if windows:
        lines.append(f"⏰ <b>Рабочие окна:</b> {', '.join(windows)}")
    if preferences.get("focus_limit_min"):
        lines.append(f"⚡ <b>Фокус-лимит:</b> {preferences['focus_limit_min']} мин/день")
    constraints = preferences.get("constraints") or []
    if constraints:
        lines.append(f"⚠️ <b>Ограничения:</b> {', '.join(constraints)}")
    goals = preferences.get("long_term_goals") or preferences.get("goals") or []
    if goals:
        lines.append("\n🎯 <b>Долгосрочные цели:</b>")
        lines.extend(f"  • {g}" for g in goals)

    if tasks:
        lines.append("\n📋 <b>Задачи из контекста:</b>")
        for t in tasks:
            cat = t.get("category", "personal")
            est = t.get("estimate_min")
            est_str = f" · {est} мин" if est else ""
            lines.append(f"  {_CATEGORY_EMOJI.get(cat, '👤')} {t['text']}{est_str}")
    else:
        lines.append("\n<i>Конкретных задач не нашёл — добавишь сам позже.</i>")

    return "\n".join(lines)


def _format_week_plan_onboarding(plan: dict) -> str:
    """Недельный план по дням для шага онбординга."""
    date_range = plan.get("date_range") or {}
    start_str, end_str = date_range.get("start", ""), date_range.get("end", "")
    try:
        s = datetime.strptime(start_str, "%Y-%m-%d")
        e = datetime.strptime(end_str, "%Y-%m-%d")
        date_label = f"{s.strftime('%d.%m')} – {e.strftime('%d.%m.%Y')}"
    except ValueError:
        date_label = f"{start_str} – {end_str}"

    lines = [f"📅 <b>Предварительный план на неделю</b>\n<i>{date_label}</i>\n"]

    blocks = plan.get("blocks") or []
    blocks_by_day: dict[str, list] = {}
    for block in blocks:
        # Prefer explicit "date" field; fall back to date-format "start"
        date_key = block.get("date")
        if not date_key and _is_date_str(block.get("start") or ""):
            date_key = block.get("start")
        if date_key:
            blocks_by_day.setdefault(date_key, []).append(block)

    if blocks_by_day:
        for day_str in sorted(blocks_by_day.keys()):
            try:
                d = datetime.strptime(day_str, "%Y-%m-%d")
                day_label = f"<b>{_WEEKDAYS_RU[d.weekday()]}, {d.strftime('%d.%m')}</b>"
            except (ValueError, KeyError):
                day_label = f"<b>{day_str}</b>"
            lines.append(day_label)
            for block in blocks_by_day[day_str]:
                ico = _BLOCK_EMOJI.get(block.get("type") or "focus", "🎯")
                b_start = block.get("start") or ""
                b_end = block.get("end") or ""
                time_part = f"<code>{b_start}–{b_end}</code>  " if b_start and not _is_date_str(b_start) else ""
                lines.append(f"  {ico} {time_part}{block.get('title', 'Задача')}")
            lines.append("")
    elif blocks:
        # time-only blocks without date — show flat
        for block in blocks:
            b_start = block.get("start") or ""
            b_end = block.get("end") or ""
            time_part = f"<code>{b_start}–{b_end}</code>  " if b_start and not _is_date_str(b_start) else ""
            ico = _BLOCK_EMOJI.get(block.get("type") or "focus", "🎯")
            lines.append(f"{ico} {time_part}{block.get('title', 'Задача')}")
        lines.append("")
    else:
        lines.append("<i>Задач для планирования пока нет — добавишь после онбординга.</i>\n")

    if plan.get("rationale"):
        lines.append("💡 <b>Логика:</b>")
        lines.extend(f"  • {item}" for item in plan["rationale"][:3])
        lines.append("")

    lines.append(f"📊 <b>Уверенность:</b> {_confidence_bar(plan.get('confidence', 0))}")
    return "\n".join(lines)


def _format_profile(pref: dict) -> str:
    goals = pref.get("long_term_goals") or pref.get("goals") or []
    constraints = pref.get("constraints") or []
    focus = pref.get("current_focus") or []
    windows = pref.get("work_windows") or []

    lines = ["👤 <b>Твой профиль</b>\n"]
    if pref.get("about"):
        lines.append(f"<i>{pref['about']}</i>\n")
    if pref.get("occupation"):
        lines.append(f"💼 <b>Занятость:</b> {pref['occupation']}")
    wake, sleep = pref.get("wake_time"), pref.get("sleep_time")
    if wake or sleep:
        lines.append(f"🌅 <b>Режим:</b> подъём {wake or '?'} · сон {sleep or '?'}")
    if windows:
        lines.append(f"⏰ <b>Рабочие окна:</b> {', '.join(windows)}")
    if pref.get("focus_limit_min"):
        lines.append(f"⚡ <b>Фокус-лимит:</b> {pref['focus_limit_min']} мин/день")
    if constraints:
        lines.append(f"⚠️ <b>Ограничения:</b> {', '.join(constraints)}")
    if goals:
        lines.append("\n🎯 <b>Долгосрочные цели:</b>")
        lines.extend(f"  • {g}" for g in goals)
    if focus:
        lines.append("\n🔥 <b>Текущий фокус:</b>")
        lines.extend(f"  • {f}" for f in focus)
    if len(lines) == 1:
        return "👤 Профиль пока пустой. Пройди /onboarding, чтобы заполнить."
    return "\n".join(lines)


def _format_task(task: dict) -> str:
    status = task.get("status", "backlog")
    cat = task.get("category") or "personal"
    priority = task.get("priority") if task.get("priority") is not None else 1
    estimate = task.get("estimate_min")
    estimate_str = f" · {estimate} мин" if estimate else ""
    priority_str = f" · p{priority}" if priority > 1 else ""
    return (
        f"{_STATUS_EMOJI.get(status, '📋')} <b>#{task['id']}</b> {task['text']}"
        f"\n    {_CATEGORY_EMOJI.get(cat, '👤')} {cat}{estimate_str}{priority_str}"
    )


def _format_task_inline(task: dict) -> str:
    status = task.get("status", "backlog")
    estimate = task.get("estimate_min")
    estimate_str = f" ({estimate} мин)" if estimate else ""
    return f"{_STATUS_EMOJI.get(status, '📋')} {task['text']}{estimate_str}"


def _format_period_plan(plan: dict) -> str:
    date_range = plan.get("date_range") or {}
    period = plan.get("period", "day")
    start, end = date_range.get("start", ""), date_range.get("end", "")
    try:
        d = datetime.strptime(start, "%Y-%m-%d")
        if period == "day":
            date_str = f"{_WEEKDAYS_RU[d.weekday()]}, {d.strftime('%d.%m.%Y')}"
        else:
            try:
                e = datetime.strptime(end, "%Y-%m-%d")
                date_str = f"{d.strftime('%d.%m')} – {e.strftime('%d.%m.%Y')}"
            except ValueError:
                date_str = start if start == end else f"{start} – {end}"
    except (ValueError, KeyError):
        date_str = start if start == end else f"{start} – {end}"

    lines = [f"📅 <b>План · {_PERIOD_LABEL.get(period, period)}</b>\n<i>{date_str}</i>"]

    blocks = plan.get("blocks") or []

    if period == "week":
        # Group by day
        blocks_by_day: dict[str, list] = {}
        for block in blocks:
            date_key = block.get("date")
            if not date_key and _is_date_str(block.get("start") or ""):
                date_key = block.get("start")
            if date_key:
                blocks_by_day.setdefault(date_key, []).append(block)

        if blocks_by_day:
            lines.append("")
            for day_str in sorted(blocks_by_day.keys()):
                try:
                    dv = datetime.strptime(day_str, "%Y-%m-%d")
                    day_label = f"<b>{_WEEKDAYS_RU[dv.weekday()]}, {dv.strftime('%d.%m')}</b>"
                except (ValueError, KeyError):
                    day_label = f"<b>{day_str}</b>"
                lines.append(day_label)
                for block in blocks_by_day[day_str]:
                    ico = _BLOCK_EMOJI.get(block.get("type") or "focus", "🎯")
                    b_start = block.get("start") or ""
                    b_end = block.get("end") or ""
                    time_part = f"<code>{b_start}–{b_end}</code>  " if b_start and not _is_date_str(b_start) else ""
                    lines.append(f"  {ico} {time_part}{block.get('title', 'Задача')}")
                lines.append("")
        elif blocks:
            for block in blocks:
                ico = _BLOCK_EMOJI.get(block.get("type") or "focus", "🎯")
                b_start = block.get("start") or ""
                b_end = block.get("end") or ""
                time_part = f"<code>{b_start}–{b_end}</code>  " if b_start and not _is_date_str(b_start) else ""
                lines.append(f"\n{ico} {time_part}<b>{block.get('title', 'Блок')}</b>")
        else:
            lines.append("\n<i>Задач в плане на эту неделю нет.</i>")
    elif not blocks:
        lines.append("\n<i>На этот день задач нет.</i>")
    else:
        for block in blocks:
            b_start, b_end = block.get("start") or "", block.get("end") or ""
            time_part = f"<code>{b_start}–{b_end}</code>  " if b_start and b_end and not _is_date_str(b_start) else ""
            ico = _BLOCK_EMOJI.get(block.get("type") or "focus", "🎯")
            lines.append(f"\n{ico} {time_part}<b>{block.get('title', 'Блок')}</b>")

    if plan.get("rationale"):
        lines.append("\n💡 <b>Почему такой план:</b>")
        lines.extend(f"  • {item}" for item in plan["rationale"])
    if plan.get("risks"):
        lines.append("\n⚠️ <b>Риски:</b>")
        lines.extend(f"  • {item}" for item in plan["risks"])
    if plan.get("fallback_plan"):
        lines.append("\n🔄 <b>Если день сорвётся:</b>")
        lines.extend(f"  • {item}" for item in plan["fallback_plan"])
    if plan.get("questions"):
        lines.append("\n❓ <b>Вопросы агента:</b>")
        lines.extend(f"  • {item}" for item in plan["questions"])

    lines.append(f"\n📊 <b>Уверенность:</b> {_confidence_bar(plan.get('confidence', 0))}")
    return "\n".join(lines)


def _format_retro(result: dict) -> str:
    lines = ["📊 <b>Ретро дня</b>\n"]
    if wins := result.get("wins"):
        lines.append("✅ <b>Что получилось:</b>")
        lines.extend(f"  • {item}" for item in wins)
        lines.append("")
    if fails := result.get("fails"):
        lines.append("❌ <b>Что сорвалось:</b>")
        for f in fails:
            if isinstance(f, dict):
                reason = f" — <i>{f['reason']}</i>" if f.get("reason") else ""
                lines.append(f"  • задача #{f.get('task_id', '?')}{reason}")
            else:
                lines.append(f"  • {f}")
        lines.append("")
    if adjustments := result.get("adjustments_for_tomorrow"):
        lines.append("🔧 <b>На завтра:</b>")
        lines.extend(f"  • {item}" for item in adjustments)
        lines.append("")
    if rule := result.get("one_small_rule"):
        lines.append(f"📌 <b>Правило дня:</b> {rule}")
    if len(lines) == 1:
        lines.append("Данных пока нет. Отмечай задачи — тогда ретро будет точнее.")
    return "\n".join(lines)


# ── Онбординг: внутренние действия ────────────────────────────────────────────

async def _start_onboarding(message: Message) -> None:
    tg_id = str(message.from_user.id)
    _onboarding_users.add(tg_id)
    _user_ob_state[tg_id] = _OB_AWAITING_CONTEXT
    _pending_ob.pop(tg_id, None)
    await message.answer(
        "👋 Привет! Я помогу тебе планировать день так, чтобы планы реально выполнялись.\n\n"
        "Для начала расскажи мне о себе.",
        parse_mode="HTML",
    )
    await message.answer(_onboarding_intro(), parse_mode="HTML")


async def _parse_and_preview_onboarding(message: Message, text: str) -> None:
    """Шаг 1: парсим контекст, показываем профиль для подтверждения."""
    tg_id = str(message.from_user.id)
    await message.answer("⏳ Анализирую твой контекст…", parse_mode="HTML")
    try:
        result = await api_client.onboarding_parse(text)
    except httpx.HTTPError:
        await message.answer("❌ Не смог проанализировать: backend недоступен.", parse_mode="HTML")
        return

    preferences = result.get("preferences") or {}
    tasks = result.get("tasks") or []

    _pending_ob[tg_id] = {
        "preferences": preferences,
        "tasks": tasks,
        "raw_message": text,
        "profile_saved": False,
    }
    _user_ob_state[tg_id] = _OB_AWAITING_PROFILE

    await _safe_answer(
        message,
        _format_profile_preview(preferences, tasks),
        reply_markup=_profile_confirm_keyboard(),
    )


async def _send_period_plan(message: Message, period: str, start_date: str) -> None:
    tg_id = str(message.from_user.id)
    await message.answer(
        f"⏳ Строю план на {_PERIOD_LABEL.get(period, period).lower()}…",
        parse_mode="HTML",
    )
    try:
        result = await api_client.period_plan(period, {"tg_id": tg_id, "date": start_date})
    except httpx.HTTPError:
        await message.answer("❌ Не смог построить план: backend недоступен.", parse_mode="HTML")
        return

    await _safe_answer(message, _format_period_plan(result))


# ── Онбординг: колбэки ────────────────────────────────────────────────────────

@router.callback_query(F.data == "ob:profile_ok")
async def cb_ob_profile_ok(callback: CallbackQuery):
    """Шаг 2: профиль подтверждён → сохраняем → генерируем план на неделю."""
    tg_id = str(callback.from_user.id)
    pending = _pending_ob.get(tg_id)
    if not pending:
        await callback.answer("Сессия истекла. Начни заново: /onboarding", show_alert=True)
        return

    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.answer()
    await callback.message.answer("⏳ Сохраняю профиль и генерирую план на неделю…", parse_mode="HTML")

    try:
        save_result = await api_client.onboarding_save({
            "tg_id": tg_id,
            "preferences": pending["preferences"],
            "tasks": pending["tasks"],
            "raw_message": pending["raw_message"],
        })
    except httpx.HTTPError:
        await callback.message.answer("❌ Не смог сохранить профиль: backend недоступен.", parse_mode="HTML")
        return

    _pending_ob[tg_id]["profile_saved"] = True

    tasks_created = save_result.get("tasks_created") or []
    if tasks_created:
        task_lines = "\n".join(_format_task_inline(t) for t in tasks_created)
        await callback.message.answer(
            f"✅ <b>Профиль сохранён</b>\n\n📋 <b>Задачи добавлены:</b>\n{task_lines}",
            parse_mode="HTML",
        )
    else:
        await callback.message.answer("✅ <b>Профиль сохранён</b>", parse_mode="HTML")

    # Генерируем план на неделю
    try:
        plan_result = await api_client.period_plan("week", {
            "tg_id": tg_id,
            "date": date.today().isoformat(),
        })
    except httpx.HTTPError:
        await callback.message.answer(
            "⚠️ Профиль сохранён, но план не удалось сгенерировать.\nПопробуй /plan_week позже.",
            parse_mode="HTML",
            reply_markup=_main_keyboard(),
        )
        _onboarding_users.discard(tg_id)
        _user_ob_state.pop(tg_id, None)
        return

    _pending_ob[tg_id]["plan"] = plan_result
    _user_ob_state[tg_id] = _OB_AWAITING_PLAN

    await _safe_answer(
        callback.message,
        _format_week_plan_onboarding(plan_result),
        reply_markup=_plan_confirm_keyboard(),
    )


@router.callback_query(F.data == "ob:profile_redo")
async def cb_ob_profile_redo(callback: CallbackQuery):
    """Пользователь хочет изменить контекст — запускаем заново."""
    tg_id = str(callback.from_user.id)
    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.answer()
    _pending_ob.pop(tg_id, None)
    _user_ob_state[tg_id] = _OB_AWAITING_CONTEXT
    await callback.message.answer(
        "Окей, давай переделаем. Расскажи о себе ещё раз — можешь добавить детали или исправить.",
        parse_mode="HTML",
    )
    await callback.message.answer(_onboarding_intro(), parse_mode="HTML")


@router.callback_query(F.data == "ob:plan_ok")
async def cb_ob_plan_ok(callback: CallbackQuery):
    """Шаг 3: план подтверждён → сохраняем финальный план (с правками) → онбординг завершён."""
    tg_id = str(callback.from_user.id)
    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.answer("🎉 Готово!")

    # Persist confirmed plan (may differ from initially saved plan if user edited it)
    pending = _pending_ob.get(tg_id)
    if pending and pending.get("plan"):
        try:
            await api_client.plan_upsert({"tg_id": tg_id, "plan": pending["plan"]})
        except httpx.HTTPError:
            pass  # Non-critical — initial plan was already saved

    _onboarding_users.discard(tg_id)
    _user_ob_state.pop(tg_id, None)
    _pending_ob.pop(tg_id, None)

    name = callback.from_user.first_name or ""
    greeting = f"Отлично, {name}!" if name else "Отлично!"
    await callback.message.answer(
        f"🎉 <b>{greeting} Всё готово.</b>\n\n"
        "Пиши задачи обычным текстом или используй кнопки ниже.",
        parse_mode="HTML",
        reply_markup=_main_keyboard(),
    )


@router.callback_query(F.data == "ob:plan_redo")
async def cb_ob_plan_redo(callback: CallbackQuery):
    """Перегенерировать план на неделю."""
    tg_id = str(callback.from_user.id)
    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.answer()
    await callback.message.answer("⏳ Генерирую новый вариант плана…", parse_mode="HTML")

    try:
        plan_result = await api_client.period_plan("week", {
            "tg_id": tg_id,
            "date": date.today().isoformat(),
        })
    except httpx.HTTPError:
        await callback.message.answer("❌ Не смог сгенерировать план: backend недоступен.", parse_mode="HTML")
        return

    _pending_ob.setdefault(tg_id, {})["plan"] = plan_result
    _user_ob_state[tg_id] = _OB_AWAITING_PLAN

    await _safe_answer(
        callback.message,
        _format_week_plan_onboarding(plan_result),
        reply_markup=_plan_confirm_keyboard(),
    )


@router.callback_query(F.data == "ob:plan_edit")
async def cb_ob_plan_edit(callback: CallbackQuery):
    """Пользователь хочет изменить план через LLM."""
    tg_id = str(callback.from_user.id)
    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.answer()
    _user_ob_state[tg_id] = _OB_AWAITING_PLAN_EDIT
    await callback.message.answer(
        "✏️ <b>Что изменить в плане?</b>\n\n"
        "<i>Примеры:\n"
        "• «перенеси демо на пятницу»\n"
        "• «добавь тренировку в среду в 19:00»\n"
        "• «сделай меньше задач — устану»</i>",
        parse_mode="HTML",
    )


# ── Задачи / план: колбэки ────────────────────────────────────────────────────

@router.callback_query(F.data.startswith("done:"))
async def cb_done(callback: CallbackQuery):
    task_id = int(callback.data.split(":")[1])
    tg_id = str(callback.from_user.id)
    try:
        task = await api_client.update_task_status(task_id, {"tg_id": tg_id, "status": "done"})
    except httpx.HTTPError:
        await callback.answer("❌ Не смог отметить задачу", show_alert=True)
        return
    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.message.answer(f"✅ <b>Выполнено!</b>\n\n{_format_task(task)}", parse_mode="HTML")
    await callback.answer("✅ Отмечено!")


@router.callback_query(F.data.startswith("skip_ask:"))
async def cb_skip_ask(callback: CallbackQuery):
    task_id = int(callback.data.split(":")[1])
    await callback.message.answer(
        "Почему пропускаешь?",
        parse_mode="HTML",
        reply_markup=_skip_reason_keyboard(task_id),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("skip:"))
async def cb_skip(callback: CallbackQuery):
    parts = callback.data.split(":", 2)
    task_id = int(parts[1])
    reason_code = parts[2] if len(parts) > 2 else "other"
    reason_labels = {"tired": "устал", "no_time": "не было времени",
                     "postponed": "отложил", "cancelled": "отменил", "other": "другое"}
    reason = reason_labels.get(reason_code, "без причины")
    tg_id = str(callback.from_user.id)
    try:
        task = await api_client.update_task_status(
            task_id, {"tg_id": tg_id, "status": "cancelled", "reason": reason}
        )
    except httpx.HTTPError:
        await callback.answer("❌ Не смог зафиксировать пропуск", show_alert=True)
        return
    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.message.answer(
        f"⏭ <b>Пропущено</b> <i>({reason})</i>\n\n{_format_task(task)}",
        parse_mode="HTML",
    )
    await callback.answer("⏭ Зафиксировано")


@router.callback_query(F.data.startswith("plan:"))
async def cb_plan(callback: CallbackQuery):
    period = callback.data.split(":")[1]
    start_date = (date.today() + timedelta(days=1)).isoformat() if period == "day" else date.today().isoformat()
    await callback.answer()
    await _send_period_plan(callback.message, period, start_date)


@router.callback_query(F.data == "show:tasks")
async def cb_show_tasks(callback: CallbackQuery):
    await callback.answer()
    await _handle_tasks(callback.message, str(callback.from_user.id))


# ── Хэндлеры команд ───────────────────────────────────────────────────────────

@router.message(CommandStart())
async def start(message: Message):
    tg_id = str(message.from_user.id)
    try:
        status = await api_client.onboarding_status(tg_id)
    except httpx.HTTPError:
        await message.answer("❌ Backend недоступен. Проверь, что API запущен.", parse_mode="HTML")
        return

    if not status.get("onboarding_done"):
        await _start_onboarding(message)
        return

    name = message.from_user.first_name or ""
    greeting = f"👋 Привет, {name}!" if name else "👋 Привет!"
    await message.answer(
        f"{greeting}\n\nПиши задачи текстом или используй кнопки ниже.",
        parse_mode="HTML",
        reply_markup=_main_keyboard(),
    )


@router.message(Command("profile"))
async def profile_cmd(message: Message):
    tg_id = str(message.from_user.id)
    try:
        status = await api_client.onboarding_status(tg_id)
    except httpx.HTTPError:
        await message.answer("❌ Backend недоступен.", parse_mode="HTML")
        return
    await _safe_answer(message, _format_profile(status.get("preferences") or {}))


@router.message(Command("onboarding"))
async def onboarding_cmd(message: Message):
    await _start_onboarding(message)


async def _handle_tasks(message: Message, tg_id: str) -> None:
    try:
        items = await api_client.tasks(tg_id)
    except httpx.HTTPError:
        await message.answer("❌ Не смог получить задачи: backend недоступен.", parse_mode="HTML")
        return
    if not items:
        await message.answer(
            "📭 Задач пока нет.\nНапиши задачу — например: <i>позвонить Пете</i>",
            parse_mode="HTML",
        )
        return

    by_status: dict[str, list] = {}
    for item in items:
        by_status.setdefault(item.get("status", "backlog"), []).append(item)

    lines = [f"📋 <b>Задачи ({len(items)})</b>"]
    for key, label in [("scheduled", "📅 Запланированы"), ("backlog", "📋 Бэклог"),
                       ("done", "✅ Выполнены"), ("cancelled", "❌ Отменены")]:
        group = by_status.get(key, [])
        if group:
            lines.append(f"\n<b>{label}</b>")
            lines.extend(_format_task_inline(t) for t in group)

    await _safe_answer(message, "\n".join(lines))

    active = [t for t in items if t.get("status") in ("backlog", "scheduled")][:10]
    for task in active:
        short = task["text"][:40] + "…" if len(task["text"]) > 40 else task["text"]
        await message.answer(
            f"{_STATUS_EMOJI.get(task.get('status', 'backlog'), '📋')} {short}",
            parse_mode="HTML",
            reply_markup=_task_row_keyboard(task["id"]),
        )


@router.message(Command("tasks"))
async def tasks_cmd(message: Message):
    await _handle_tasks(message, str(message.from_user.id))


@router.message(Command("plan"))
async def plan_cmd(message: Message):
    await _send_period_plan(message, "day", (date.today() + timedelta(days=1)).isoformat())


@router.message(Command("plan_week"))
async def plan_week_cmd(message: Message):
    await _send_period_plan(message, "week", date.today().isoformat())


@router.message(Command("plan_month"))
async def plan_month_cmd(message: Message):
    await _send_period_plan(message, "month", date.today().isoformat())


@router.message(Command("plan_year"))
async def plan_year_cmd(message: Message):
    await _send_period_plan(message, "year", date.today().isoformat())


@router.message(Command("done"))
async def done_cmd(message: Message):
    args = (message.text or "").split(maxsplit=1)
    if len(args) < 2 or not args[1].strip().isdigit():
        await message.answer("Укажи номер задачи: <code>/done 12</code>", parse_mode="HTML")
        return
    tg_id = str(message.from_user.id)
    try:
        task = await api_client.update_task_status(int(args[1]), {"tg_id": tg_id, "status": "done"})
    except httpx.HTTPError:
        await message.answer("❌ Задача не найдена или backend недоступен.", parse_mode="HTML")
        return
    await message.answer(f"✅ <b>Выполнено!</b>\n\n{_format_task(task)}", parse_mode="HTML")


@router.message(Command("skip"))
async def skip_cmd(message: Message):
    args = (message.text or "").split(maxsplit=2)
    if len(args) < 2 or not args[1].isdigit():
        await message.answer("Укажи номер: <code>/skip 12 причина</code>", parse_mode="HTML")
        return
    task_id = int(args[1])
    if len(args) > 2:
        reason = args[2]
        tg_id = str(message.from_user.id)
        try:
            task = await api_client.update_task_status(
                task_id, {"tg_id": tg_id, "status": "cancelled", "reason": reason}
            )
        except httpx.HTTPError:
            await message.answer("❌ Задача не найдена или backend недоступен.", parse_mode="HTML")
            return
        await message.answer(
            f"⏭ <b>Пропущено</b> <i>({reason})</i>\n\n{_format_task(task)}",
            parse_mode="HTML",
        )
    else:
        await message.answer(
            "Почему пропускаешь?",
            parse_mode="HTML",
            reply_markup=_skip_reason_keyboard(task_id),
        )


def _retro_rebuild_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="🔄 Перестроить план на завтра", callback_data="retro:rebuild_plan"),
    ]])


@router.callback_query(F.data == "retro:rebuild_plan")
async def cb_retro_rebuild(callback: CallbackQuery):
    await callback.answer()
    await callback.message.edit_reply_markup(reply_markup=None)
    await _send_period_plan(
        callback.message,
        "day",
        (date.today() + timedelta(days=1)).isoformat(),
    )


@router.message(Command("retro"))
async def retro_cmd(message: Message):
    tg_id = str(message.from_user.id)
    await message.answer("⏳ Анализирую день…", parse_mode="HTML")
    try:
        result = await api_client.retro({"tg_id": tg_id, "notes": []})
    except httpx.HTTPError:
        await message.answer("❌ Не смог собрать ретро: backend недоступен.", parse_mode="HTML")
        return
    await _safe_answer(message, _format_retro(result))

    if result.get("pattern_insight"):
        adjustment = result.get("plan_adjustment") or "Следующий план учтёт это."
        await message.answer(
            f"🔍 <b>Замечен паттерн</b>\n\n"
            f"{result['pattern_insight']}\n\n"
            f"<i>{adjustment}</i>",
            parse_mode="HTML",
            reply_markup=_retro_rebuild_keyboard(),
        )
    else:
        await message.answer(
            "🔄 Хочешь перестроить план на завтра с учётом итогов дня?",
            parse_mode="HTML",
            reply_markup=_retro_rebuild_keyboard(),
        )


# ── Свободный текст ────────────────────────────────────────────────────────────

@router.message(F.text)
async def text_message(message: Message):
    tg_id = str(message.from_user.id)
    text = (message.text or "").strip()

    if text.startswith("/"):
        return

    # Кнопки главного меню
    if text == _BTN_PLAN_DAY:
        await _send_period_plan(message, "day", (date.today() + timedelta(days=1)).isoformat())
        return
    if text == _BTN_PLAN_WEEK:
        await _send_period_plan(message, "week", date.today().isoformat())
        return
    if text == _BTN_PLAN_MONTH:
        await _send_period_plan(message, "month", date.today().isoformat())
        return
    if text == _BTN_TASKS:
        await _handle_tasks(message, tg_id)
        return
    if text == _BTN_RETRO:
        await retro_cmd(message)
        return

    if text == _BTN_PROFILE:
        await profile_cmd(message)
        return

    # Онбординг-флоу
    if tg_id in _onboarding_users:
        state = _user_ob_state.get(tg_id, _OB_AWAITING_CONTEXT)
        if state in (_OB_AWAITING_PROFILE, _OB_AWAITING_PLAN):
            await message.answer(
                "Используй кнопки выше ☝️ чтобы продолжить.",
                parse_mode="HTML",
            )
            return
        if state == _OB_AWAITING_PLAN_EDIT:
            pending = _pending_ob.get(tg_id)
            if not pending or not pending.get("plan"):
                _user_ob_state[tg_id] = _OB_AWAITING_CONTEXT
                await message.answer("Сессия истекла. Начни онбординг заново: /onboarding", parse_mode="HTML")
                return
            await message.answer("⏳ Обновляю план…", parse_mode="HTML")
            try:
                plan_result = await api_client.plan_edit({
                    "tg_id": tg_id,
                    "current_plan": pending["plan"],
                    "instruction": text,
                })
            except httpx.HTTPError:
                await message.answer("❌ Не смог изменить план: backend недоступен.", parse_mode="HTML")
                _user_ob_state[tg_id] = _OB_AWAITING_PLAN
                return
            _pending_ob[tg_id]["plan"] = plan_result
            _user_ob_state[tg_id] = _OB_AWAITING_PLAN
            await _safe_answer(
                message,
                _format_week_plan_onboarding(plan_result),
                reply_markup=_plan_confirm_keyboard(),
            )
            return
        if len(text) < 20:
            await message.answer(
                "Нужно чуть больше контекста — расскажи о режиме, целях и задачах.",
                parse_mode="HTML",
            )
            return
        await _parse_and_preview_onboarding(message, text)
        return

    try:
        status = await api_client.onboarding_status(tg_id)
    except httpx.HTTPError:
        await message.answer("❌ Backend недоступен.", parse_mode="HTML")
        return

    if not status.get("onboarding_done"):
        _onboarding_users.add(tg_id)
        _user_ob_state[tg_id] = _OB_AWAITING_CONTEXT
        if len(text) < 20:
            await message.answer(
                "👋 Сначала нужно настроить профиль.\n"
                "Расскажи о себе, режиме, целях и задачах одним сообщением.",
                parse_mode="HTML",
            )
            return
        await _parse_and_preview_onboarding(message, text)
        return

    if len(text) < 3:
        await message.answer(
            "Слишком коротко. Напиши задачу подробнее — например: <i>подготовить отчёт за июнь</i>",
            parse_mode="HTML",
        )
        return

    try:
        task = await api_client.add_task({"tg_id": tg_id, "text": text})
    except httpx.HTTPError:
        await message.answer("❌ Не смог сохранить задачу: backend недоступен.", parse_mode="HTML")
        return

    await message.answer(
        f"➕ <b>Задача добавлена</b>\n\n{_format_task(task)}\n\n<i>Чтобы построить план — /plan</i>",
        parse_mode="HTML",
        reply_markup=_after_task_keyboard(),
    )


def register_handlers(dp):
    dp.include_router(router)
