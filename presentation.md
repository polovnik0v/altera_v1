---
marp: true
title: Smart Planning — Адаптивный ИИ-планировщик
description: Демо-презентация MVP
paginate: true
theme: default
style: |
  :root {
    --color-bg: #0f1117;
    --color-fg: #f0f0f0;
    --color-accent: #6c63ff;
    --color-accent2: #00d4aa;
    --color-muted: #8b8fa8;
    --color-card: #1a1d2e;
    --color-danger: #ff6b6b;
    --color-warn: #ffd166;
  }

  section {
    background: var(--color-bg);
    color: var(--color-fg);
    font-family: 'Inter', 'Segoe UI', sans-serif;
    padding: 48px 64px;
  }

  h1 { color: #ffffff; font-size: 2.6rem; font-weight: 800; margin-bottom: 0.2em; line-height: 1.15; }
  h2 { color: var(--color-accent); font-size: 1.9rem; font-weight: 700; margin-bottom: 0.5em; }
  h3 { color: var(--color-accent2); font-size: 1.3rem; font-weight: 600; }

  p { color: #d0d4e8; font-size: 1.05rem; line-height: 1.65; }

  strong { color: #ffffff; }

  table {
    width: 100%;
    border-collapse: collapse;
    font-size: 1rem;
  }
  th {
    background: var(--color-accent);
    color: #fff;
    padding: 10px 14px;
    text-align: center;
    font-weight: 700;
  }
  td {
    background: var(--color-card);
    color: var(--color-fg);
    padding: 10px 14px;
    text-align: center;
    border-bottom: 1px solid #252840;
  }
  td:first-child { text-align: left; font-weight: 600; color: #d0d4e8; }
  tr:last-child td { border-bottom: none; }

  code {
    background: var(--color-card);
    color: var(--color-accent2);
    padding: 2px 7px;
    border-radius: 4px;
    font-size: 0.95em;
  }

  pre {
    background: var(--color-card);
    border-left: 4px solid var(--color-accent);
    padding: 20px 24px;
    border-radius: 8px;
    font-size: 0.9rem;
  }

  blockquote {
    background: var(--color-card);
    border-left: 5px solid var(--color-accent2);
    padding: 18px 24px;
    border-radius: 0 8px 8px 0;
    margin: 1em 0;
    font-style: italic;
    color: #e8ebff;
    font-size: 1.15rem;
    line-height: 1.6;
  }

  ul { padding-left: 1.4em; }
  li { color: #d0d4e8; margin-bottom: 0.5em; font-size: 1.05rem; }

  .big-number {
    font-size: 5rem;
    font-weight: 900;
    color: var(--color-accent);
    line-height: 1;
    display: block;
  }

  footer { color: var(--color-muted); font-size: 0.8rem; }

  section[data-marpit-pagination]::after {
    color: var(--color-muted);
    font-size: 0.75rem;
  }

  /* Класс для слайда-обложки */
  section.cover {
    background: linear-gradient(135deg, #0f1117 0%, #1a1040 60%, #0f1117 100%);
    display: flex;
    flex-direction: column;
    justify-content: center;
  }
  section.cover h1 { font-size: 3.2rem; }
  section.cover p { font-size: 1.2rem; color: #a0a4c0; }

  /* Слайд с одной большой цифрой */
  section.stat {
    display: flex;
    flex-direction: column;
    justify-content: center;
    align-items: center;
    text-align: center;
  }
  section.stat h1 { font-size: 7rem; color: var(--color-accent); line-height: 1; }
  section.stat h2 { font-size: 1.8rem; color: #fff; }
  section.stat p { font-size: 1.1rem; color: var(--color-muted); max-width: 600px; }

  /* Сетка 2-колонки */
  .cols {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 32px;
    margin-top: 1em;
  }
  .card {
    background: var(--color-card);
    border-radius: 12px;
    padding: 24px;
    border: 1px solid #252840;
  }
  .card h3 { margin: 0 0 0.5em; }
  .card p, .card li { font-size: 0.95rem; }

  /* Цикл-схема */
  .cycle {
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 10px;
    font-size: 0.95rem;
    flex-wrap: wrap;
    margin: 1.5em 0;
  }
  .cycle-node {
    background: var(--color-card);
    border: 2px solid var(--color-accent);
    border-radius: 10px;
    padding: 10px 18px;
    color: #fff;
    font-weight: 600;
    text-align: center;
    min-width: 90px;
  }
  .cycle-arrow {
    color: var(--color-accent2);
    font-size: 1.4rem;
    font-weight: 900;
  }

  /* Архитектурные блоки */
  .arch {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 20px;
    margin-top: 1.5em;
  }
  .arch-block {
    background: var(--color-card);
    border-radius: 10px;
    padding: 20px;
    border-top: 3px solid var(--color-accent);
    text-align: center;
  }
  .arch-block.green { border-top-color: var(--color-accent2); }
  .arch-block.yellow { border-top-color: var(--color-warn); }
  .arch-block h3 { font-size: 1rem; margin: 0 0 0.4em; }
  .arch-block p { font-size: 0.85rem; color: var(--color-muted); margin: 0; }

  /* Метрики */
  .metrics {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 24px;
    margin-top: 1em;
  }
  .metric-card {
    background: var(--color-card);
    border-radius: 12px;
    padding: 28px 20px;
    text-align: center;
    border: 1px solid #252840;
  }
  .metric-card .num { font-size: 2.8rem; font-weight: 900; color: var(--color-accent2); line-height: 1; }
  .metric-card .label { font-size: 0.85rem; color: var(--color-muted); margin-top: 8px; }

  /* Воронка рынка */
  .funnel {
    display: flex;
    flex-direction: column;
    gap: 12px;
    margin-top: 1em;
  }
  .funnel-row {
    display: flex;
    align-items: center;
    gap: 16px;
  }
  .funnel-bar {
    background: var(--color-card);
    border-left: 4px solid var(--color-accent);
    padding: 14px 20px;
    border-radius: 0 8px 8px 0;
    display: flex;
    justify-content: space-between;
    align-items: center;
    flex: 1;
  }
  .funnel-bar.sam { border-left-color: var(--color-accent2); }
  .funnel-bar.som { border-left-color: var(--color-warn); background: #1e1a10; }
  .funnel-bar .ftitle { font-weight: 700; font-size: 1.05rem; }
  .funnel-bar .fnum { font-weight: 900; font-size: 1.3rem; color: var(--color-accent); }
  .funnel-bar.sam .fnum { color: var(--color-accent2); }
  .funnel-bar.som .fnum { color: var(--color-warn); }

  /* Состояния агента */
  .states {
    display: flex;
    align-items: center;
    gap: 8px;
    flex-wrap: nowrap;
    margin: 1.5em 0;
    overflow-x: auto;
  }
  .state-node {
    background: #1e2235;
    border: 2px solid var(--color-accent);
    border-radius: 8px;
    padding: 8px 14px;
    color: #fff;
    font-size: 0.85rem;
    font-weight: 600;
    white-space: nowrap;
  }
  .state-arrow { color: var(--color-accent2); font-size: 1.2rem; }

  /* FSM highlight */
  .highlight-box {
    background: linear-gradient(90deg, #1a1040, #0f1117);
    border: 2px solid var(--color-accent);
    border-radius: 12px;
    padding: 20px 28px;
    margin: 1em 0;
  }
  .highlight-box p { margin: 0; font-size: 1rem; }
---

<!-- _class: cover -->

# Smart Planning

## Адаптивный ИИ‑планировщик в Telegram

Первый планировщик, который **учится на твоих срывах** — и меняет стратегию

<br>

**Никита Половников** · 2026

---

<!-- _class: stat -->

# 91%

## людей регулярно не выполняют планы

Todoist, Notion, Trello принимают задачи.  
Ни один не объясняет, **почему план снова сорвался**.

---

## Проблема

Пользователи говорят:

> **«Планирую — не делаю. Уже не верю себе.»**

> **«Приложений куча, но они все одинаковые.»**

> **«Хочу чтобы кто-то помог разобраться почему не выходит, а не просто напоминал.»**

<br>

Глубинные интервью (метод «Спроси маму»): проблема **не в нехватке приложений**.  
Проблема в том, что ни одно из них **не учится на срывах** конкретного человека.

---

## Рынок и конкуренты

**$58 млрд** — рынок productivity tools к 2026, CAGR 13%

<br>

|  | Todoist | Motion | Reclaim | **Smart Planning** |
|---|:---:|:---:|:---:|:---:|
| Управление задачами | ✅ | ✅ | ✅ | ✅ |
| Авто-расписание | ❌ | ✅ | ✅ | ✅ |
| Анализ причин срывов | ❌ | ❌ | ❌ | **✅** |
| Адаптация паттернов | ❌ | ❌ | ❌ | **✅** |

<br>

Motion и Reclaim перекладывают задачи в календаре. **Поведение не анализируют.**  
Это и есть незакрытый пробел.

---

## Решение: «Контур провала»

<div class="cycle">
  <div class="cycle-node">Задачи</div>
  <div class="cycle-arrow">→</div>
  <div class="cycle-node">Агент</div>
  <div class="cycle-arrow">→</div>
  <div class="cycle-node">План</div>
  <div class="cycle-arrow">→</div>
  <div class="cycle-node">День</div>
  <div class="cycle-arrow">→</div>
  <div class="cycle-node">Ретро</div>
  <div class="cycle-arrow">→</div>
  <div class="cycle-node">Паттерны</div>
  <div class="cycle-arrow">↩</div>
</div>

Каждый вечер бот спрашивает: что сделал, что нет и **почему**.  
Агент накапливает паттерны и **не обвиняет — адаптируется**:

> _«Ты уже 6 раз за 8 дней планировал сложную работу до 11 утра и срывался. Причина — недосып и входящие задачи. Завтра я не буду ставить важное утром. Проверим другой режим.»_

---

## Как это работает — сценарий

<div class="cols">
<div class="card">

### Пользователь делает

- Проходит онбординг: режим дня, цели, загрузка
- Добавляет задачи в свободной форме
  `«созвон с Петей», «отчёт», «спорт»`
- Отмечает вечером ✅ сделал / ❌ нет + причина

</div>
<div class="card">

### Агент делает

- Парсит текст → структура (category / estimate / priority)
- Строит план день/неделя/месяц/год
- Перестраивает при переносах
- Объясняет **почему** план именно такой
- Копит паттерны → меняет стратегию

</div>
</div>

---

## Архитектура

<div class="arch">
<div class="arch-block">
<h3>Telegram Bot</h3>
<p>aiogram · UI слой · команды, кнопки, пуши</p>
</div>
<div class="arch-block">
<h3>FastAPI Backend</h3>
<p>оркестратор · авторизация · хранение состояний · вызовы LLM</p>
</div>
<div class="arch-block green">
<h3>Agent FSM + LLM</h3>
<p>конечный автомат · structured JSON output · Task Parser / Planner / Retro</p>
</div>
<div class="arch-block yellow">
<h3>PostgreSQL</h3>
<p>users · tasks · plans · events · patterns</p>
</div>
<div class="arch-block yellow">
<h3>Scheduler</h3>
<p>APScheduler · утренний план · вечернее ретро</p>
</div>
<div class="arch-block">
<h3>Docker Compose</h3>
<p>backend + bot + db · env-конфиг · healthcheck</p>
</div>
</div>

`Telegram → FastAPI → Agent → LLM (JSON) → FastAPI → Telegram`

---

## Ключевая техническая идея

**Агент = конечный автомат + LLM**

<div class="states">
  <div class="state-node">ONBOARDING</div>
  <div class="state-arrow">→</div>
  <div class="state-node">COLLECT_TASKS</div>
  <div class="state-arrow">→</div>
  <div class="state-node">PLAN_DAY</div>
  <div class="state-arrow">→</div>
  <div class="state-node">EXECUTION</div>
  <div class="state-arrow">→</div>
  <div class="state-node">RETRO</div>
</div>

**LLM не «думает свободно»** — решает узкие задачи со строгим JSON-ответом:

<div class="highlight-box">

`PlanResponse` → blocks · rationale · risks · fallback_plan · confidence

`RetroResponse` → wins · fails · adjustments_for_tomorrow · one_small_rule

</div>

Backend **независимо валидирует**: task_ids принадлежат пользователю, блоки не пересекаются, суммарное время не превышает ёмкость. При невалидном ответе — детерминированный **fallback кодом**.

---

## Алгоритм ёмкости дня

Система вычисляет реальные свободные слоты **до** вызова LLM:

```
free_slots = (wake_time → sleep_time) − busy_windows
capacity   = min(user_focus_limit, free_daily_min) × (1 − 0.30 buffer)
```

LLM получает готовые `free_slots` — не может поставить задачу в занятое время.  
**Планировщик контролируем и предсказуем.**

---

## Метрики MVP

<div class="metrics">
  <div class="metric-card">
    <div class="num">4</div>
    <div class="label">горизонта планирования<br>день / неделя / месяц / год</div>
  </div>
  <div class="metric-card">
    <div class="num">$0.02–0.05</div>
    <div class="label">стоимость LLM<br>на пользователя в день</div>
  </div>
  <div class="metric-card">
    <div class="num">~500</div>
    <div class="label">пользователей до breakeven<br>при подписке $7/мес</div>
  </div>
</div>

<br>

**Монетизация:** freemium — базовый план бесплатно, ретро/адаптация/история — платно.  
**Опция:** self-hosted vLLM (~$200/мес фиксированно) — маржа в разы выше при росте.

---

## Потенциал масштабирования

<div class="funnel">
  <div class="funnel-row">
    <div class="funnel-bar">
      <span class="ftitle">TAM — Task-менеджеры глобально</span>
      <span class="fnum">$58 млрд</span>
    </div>
  </div>
  <div class="funnel-row">
    <div class="funnel-bar sam">
      <span class="ftitle">SAM — Пользователи с проблемой срывов</span>
      <span class="fnum">500 млн чел.</span>
    </div>
  </div>
  <div class="funnel-row">
    <div class="funnel-bar som">
      <span class="ftitle">SOM — 1% конверсия × ARPU $7 × 12</span>
      <span class="fnum">$420 млн ARR</span>
    </div>
  </div>
</div>

<br>

Проблема **не привязана к стране или языку**.  
LLM легко переключается. Telegram работает глобально.  
B2B-командный модуль — unit economics улучшается в **5–10×**.

---

## Риски и барьеры копирования

<div class="cols">
<div class="card">

### Риски (PESTLE)

- **P** — Telegram заблокирован в Китае → план: мультиплатформа
- **E** — рост цен LLM API → план: A/B провайдеры, self-hosted
- **T** — конкуренты копируют фичи → барьер ниже
- **L** — GDPR по данным поведения → EU-серверы, анонимизация

</div>
<div class="card">

### Барьеры копирования

- Накопленный **поведенческий граф** пользователя сложно перенести
- Ежедневный цикл создаёт **привыкание** (habit loop)
- **Контекст** — не один ChatGPT-запрос, а месяцы истории
- Telegram-first = **нулевой порог** входа vs нативное приложение

</div>
</div>

---

<!-- _class: cover -->

## Итого

**Smart Planning** — первый адаптивный планировщик,  
который учится на срывах конкретного человека.

<br>

✅ &nbsp;Рабочий MVP · FastAPI + aiogram + PostgreSQL + LLM  
✅ &nbsp;«Контур провала» — уникальная фича, аналогов нет  
✅ &nbsp;Юнит-экономика сходится от ~500 пользователей  
✅ &nbsp;Глобальный рынок, не привязан к региону

<br>

**Следующий шаг:** 30-дневный пилот · 30–100 пользователей  
**Цель:** доказать, что ретро-контур повышает выполнение планов и возвращаемость

<br>

---

## Q&A — Шпаргалка

| Вопрос | Ответ в одной строке |
|---|---|
| Vs Motion / Reclaim? | Они двигают блоки — мы анализируем поведение |
| Почему Telegram? | Нулевой порог входа, пуши встроены в ежедневный ритм |
| Галлюцинации LLM? | Строгий JSON + независимая валидация + детерминированный fallback |
| Vs ChatGPT? | ChatGPT не помнит тебя — у нас месяцы истории и паттернов |
| Unit-экономика? | $0.02–0.05/день LLM, breakeven ≈ 500 юзеров при $7/мес |
| Личный вклад? | FSM-архитектура, алгоритм free_slots, JSON-контракты, промпты, инфра |
| PESTLE-риски? | Telegram-блокировки → мультиплатформа; LLM-цены → self-hosted |
