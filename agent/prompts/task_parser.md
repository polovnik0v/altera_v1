# Task Parser Prompt

**Вход:** список сырых текстовых задач пользователя.  
**Выход:** JSON-массив задач с полями `text`, `category` (work/personal/health), `estimate_min`, `priority (0-3)`, `deadline (YYYY-MM-DD|nullable)`, `source="manual"`.

Правила:
- Пиши только JSON.
- Не придумывай лишних задач.
- Если нет данных — ставь null.
