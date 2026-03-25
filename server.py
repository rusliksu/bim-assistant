"""BIM SQL Assistant — FastAPI backend.

Пользователь задаёт вопрос на естественном языке.
LLM генерит SQL → выполняет на SQLite → LLM формирует ответ.

API ключ передаётся клиентом (как и в текущем HTML).
"""
import os
import re
import sqlite3
import json
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
import httpx

DB_PATH = os.path.expanduser("~/bim-ifc/backend/bim.db")
PROVIDERS = {
    "proxyapi": {"url": "https://api.proxyapi.ru/openai/v1/chat/completions", "model": "gpt-4o-mini"},
    "deepseek": {"url": "https://api.deepseek.com/v1/chat/completions", "model": "deepseek-chat"},
    "openai": {"url": "https://api.openai.com/v1/chat/completions", "model": "gpt-4o-mini"},
}

def detect_provider(api_key: str) -> dict:
    """Auto-detect provider by key format."""
    if api_key.startswith("sk-proj"):
        return PROVIDERS["openai"]
    if api_key.startswith("sk-"):
        return PROVIDERS["proxyapi"]
    return PROVIDERS["deepseek"]

app = FastAPI(title="BIM SQL Assistant")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

class Question(BaseModel):
    question: str
    api_key: str

def get_schema():
    return """
## Таблицы SQLite: BIM-модель (Тула, ЖуковПарк, Дом 3, Секция 1, Revit 2019)

### elements (95 196 строк)
| Колонка | Тип | Описание |
|---------|-----|----------|
| type | TEXT | Тип: Стены, Окна, Двери, Перекрытия, Трубы/Воздуховоды, Фитинги, Прокси-элементы, Арматура, Приборы, Ограждения, Отделка, Плиты, Витражи, Мебель |
| name | TEXT | Полное имя (тип:марка:ID). Примеры: "Базовая стена:ГС_Стена НВ 400:6201345", "РАПП_КотелГазовый_Настенный_Wasten_QuaserD3:...:6269555" |
| layers | TEXT | Материалы: "Кирпич-250мм \\| Утеплитель-100мм \\| Кирпич-120мм" |
| storey | TEXT | Этаж: "1 Этаж"..."10 Этаж", "Подвал", "Кровля" |
| section | TEXT | Раздел: АР (архитектура), ОВ (отопление/вентиляция), ВК (водоснабжение), ГС (газоснабжение), АПС (пож. сигнализация) |

### spaces (807 строк) — помещения
| Колонка | Тип |
|---------|-----|
| name, long_name, storey, section | TEXT |

### storeys (43 строки) — этажи
| Колонка | Тип |
|---------|-----|
| name TEXT, elevation REAL, section TEXT |

ВАЖНО: этажи с ведущим нулём: "01 Этаж", "02 Этаж"..."10 Этаж", "01 Этаж +500", "Подвал -3.000", "Кровля". При поиске по этажу используй LIKE "%03 Этаж%" а не "3 Этаж".

## Оборудование — в type='Прокси-элементы', искать LIKE в name:
КотелГазовый=котлы, TEPLA=радиаторы, БПА=приточка, VT 500=вентиляторы, Клапан, Задвижка, Кран, Счётчик

## Подсчёты по type:
Порты:43884, Трубы:18134, Фитинги:11522, Проёмы:5875, Стены:4112, Прокси:3881, Арматура:2957, Окна:1650, Приборы:968, Двери:707
"""

def query_db(sql: str) -> list[dict]:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        cursor = conn.execute(sql)
        return [dict(r) for r in cursor.fetchall()[:100]]
    finally:
        conn.close()

def extract_sql(text: str) -> str | None:
    m = re.search(r"```sql\s*(.*?)```", text, re.DOTALL | re.IGNORECASE)
    if m: return m.group(1).strip()
    m = re.search(r"```\s*(SELECT.*?)```", text, re.DOTALL | re.IGNORECASE)
    if m: return m.group(1).strip()
    m = re.search(r"(SELECT\s+.+?)(?:;|\Z)", text, re.DOTALL | re.IGNORECASE)
    if m: return m.group(1).strip()
    return None

async def call_llm(messages: list[dict], api_key: str) -> str:
    provider = detect_provider(api_key)
    async with httpx.AsyncClient(timeout=60) as client:
        resp = await client.post(
            provider["url"],
            headers={"Authorization": f"Bearer {api_key}"},
            json={"model": provider["model"], "messages": messages, "temperature": 0}
        )
        resp.raise_for_status()
        data = resp.json()
        usage = data.get("usage", {})
        print(f"[LLM] tokens: in={usage.get("prompt_tokens","?")}, out={usage.get("completion_tokens","?")}, total={usage.get("total_tokens","?")}")
        return data["choices"][0]["message"]["content"]

SQL_SYSTEM = """Ты — SQL-генератор для BIM-модели. Генерируй ТОЛЬКО один SELECT.
Используй LIKE '%...%' для поиска (данные на русском).

Примеры:
- "из чего стены" → SELECT layers FROM elements WHERE type='Стены'
- "сколько окон на 3 этаже" → SELECT COUNT(*) FROM elements WHERE type='Окна' AND storey LIKE '%03 Этаж%'
- "какие трубы в отоплении" → SELECT DISTINCT name FROM elements WHERE type='Трубы/Воздуховоды' AND section='ОВ'
- "из чего перекрытия" → SELECT layers FROM elements WHERE type='Перекрытия'
- "сколько котлов" → SELECT COUNT(*) FROM elements WHERE type='Прокси-элементы' AND name LIKE '%КотелГазовый%'
- "оборудование вентиляции" → SELECT name FROM elements WHERE type='Прокси-элементы' AND (name LIKE '%БПА%' OR name LIKE '%VT 500%')
- "пожарные датчики/оповещатели" → SELECT name FROM elements WHERE section='АПС'

Помещения (spaces): поле storey содержит "?" — фильтр по этажу НЕ работает, используй COUNT(*) без фильтра по этажу.
АПС словарь: Оповещатель, Молния, ОПОП = пожарные оповещатели/датчики.
Материалы/толщины: поле layers.
СТРОГИЕ ПРАВИЛА МАППИНГА ТИПОВ:
- Стены, материалы стен, толщина стен → type="Стены", смотри поле layers
- Окна → type="Окна"
- Двери → type="Двери"
- Перекрытия, полы, стяжка, потолки → type="Перекрытия", смотри поле layers
- Трубы, трубопроводы, воздуховоды → type="Трубы/Воздуховоды"
- Фитинги, тройники, отводы → type="Фитинги"
- Арматура, краны, клапаны, задвижки → type="Арматура"
- Приборы сантехнические → type="Приборы"
- Ограждения, перила → type="Ограждения"
- Отделка → type="Отделка"
- Мебель → type="Мебель"
- Витражи → type="Витражи"
- ОБОРУДОВАНИЕ (котлы, радиаторы, вентиляторы, приточки, насосы) → type="Прокси-элементы", искать LIKE в name

НИКОГДА не ищи стены/окна/двери/перекрытия/трубы в Прокси-элементах!
Прокси-элементы = ТОЛЬКО оборудование!

Для вентиляции ищи: name LIKE "%БПА%" OR name LIKE "%VT 500%" OR name LIKE "%вентилятор%"
Для отопления: name LIKE "%TEPLA%" OR name LIKE "%КотелГазовый%" OR name LIKE "%радиатор%"

Отвечай ТОЛЬКО ```sql ... ```"""

ANSWER_SYSTEM = """Ты — BIM-ассистент. Кратко, точно, по-русски.
НИКОГДА не отвечай "нет данных" если можно вычислить.
Указывай раздел (АР/ОВ/ВК/ГС/АПС) если уместно."""

@app.post("/api/ask")
async def ask(q: Question):
    question = q.question.strip()
    if not question:
        raise HTTPException(400, "Empty question")
    if not q.api_key.strip():
        raise HTTPException(400, "API key required")

    schema = get_schema()

    # Step 1: question → SQL
    sql_messages = [
        {"role": "system", "content": SQL_SYSTEM + "\n" + schema},
        {"role": "user", "content": question}
    ]
    try:
        sql_response = await call_llm(sql_messages, q.api_key)
    except httpx.HTTPStatusError as e:
        code = e.response.status_code
        if code == 401:
            raise HTTPException(401, "Неверный API ключ")
        if code == 402:
            raise HTTPException(402, "Баланс API исчерпан")
        raise HTTPException(502, f"LLM error: {code}")

    sql = extract_sql(sql_response)
    if not sql:
        raise HTTPException(500, f"LLM не сгенерировал SQL")

    if not sql.strip().upper().startswith("SELECT"):
        raise HTTPException(400, "Only SELECT allowed")

    # Step 2: execute SQL
    try:
        rows = query_db(sql)
    except Exception as e:
        # Retry with error context
        fix_messages = sql_messages + [
            {"role": "assistant", "content": sql_response},
            {"role": "user", "content": f"Ошибка: {e}. Исправь SQL."}
        ]
        try:
            fix_resp = await call_llm(fix_messages, q.api_key)
            sql = extract_sql(fix_resp)
            if sql:
                rows = query_db(sql)
            else:
                raise HTTPException(500, str(e))
        except HTTPException:
            raise
        except Exception:
            raise HTTPException(500, f"SQL error: {e}")

    # Step 3: answer from data
    result_text = json.dumps(rows, ensure_ascii=False, indent=2) if rows else "Пусто"
    if len(result_text) > 4000:
        result_text = result_text[:4000] + "\n..."

    answer_messages = [
        {"role": "system", "content": ANSWER_SYSTEM},
        {"role": "user", "content": f"Вопрос: {question}\n\nSQL:\n{sql}\n\nРезультат ({len(rows)} строк):\n{result_text}"}
    ]
    try:
        answer = await call_llm(answer_messages, q.api_key)
    except httpx.HTTPStatusError as e:
        raise HTTPException(502, f"LLM error: {e.response.status_code}")

    return {"answer": answer, "sql": sql, "rows_count": len(rows), "note": "usage logged to server stdout"}

@app.get("/api/stats")
async def stats():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT type, COUNT(*) FROM elements GROUP BY type ORDER BY COUNT(*) DESC")
    types = [{"type": r[0], "count": r[1]} for r in c.fetchall()]
    c.execute("SELECT COUNT(*) FROM elements")
    total = c.fetchone()[0]
    c.execute("SELECT COUNT(DISTINCT storey) FROM elements")
    storeys = c.fetchone()[0]
    c.execute("SELECT COUNT(*) FROM spaces")
    spaces = c.fetchone()[0]
    conn.close()
    return {"total_elements": total, "storeys": storeys, "spaces": spaces, "types": types}

# --- Frontend ---
@app.get("/", response_class=HTMLResponse)
async def index():
    return """<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>BIM Ассистент (SQL)</title>
<style>
* { margin: 0; padding: 0; box-sizing: border-box; }
body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; background: #0f172a; color: #e2e8f0; min-height: 100vh; }
.container { max-width: 800px; margin: 0 auto; padding: 20px; }
h1 { text-align: center; margin: 20px 0; font-size: 1.5em; color: #38bdf8; }
.subtitle { text-align: center; color: #64748b; font-size: 0.85em; margin-bottom: 24px; }
.key-row { display: flex; gap: 8px; margin-bottom: 16px; }
.key-row input { flex: 1; padding: 10px 14px; border: 1px solid #334155; border-radius: 8px; background: #1e293b; color: #e2e8f0; font-size: 14px; }
.key-row button { padding: 10px 18px; border: none; border-radius: 8px; background: #334155; color: #94a3b8; cursor: pointer; font-size: 13px; }
.key-row button:hover { background: #475569; }
.input-row { display: flex; gap: 8px; margin-bottom: 16px; }
.input-row input { flex: 1; padding: 12px 16px; border: 1px solid #334155; border-radius: 12px; background: #1e293b; color: #e2e8f0; font-size: 15px; }
.input-row input:focus { outline: none; border-color: #38bdf8; }
.input-row button { padding: 12px 24px; border: none; border-radius: 12px; background: #0ea5e9; color: white; font-weight: 600; cursor: pointer; font-size: 15px; }
.input-row button:hover { background: #0284c7; }
.input-row button:disabled { background: #334155; color: #64748b; cursor: not-allowed; }
.chat { display: flex; flex-direction: column; gap: 12px; }
.msg { padding: 14px 18px; border-radius: 12px; line-height: 1.6; white-space: pre-wrap; word-break: break-word; }
.msg.user { background: #1e3a5f; align-self: flex-end; max-width: 80%; border-bottom-right-radius: 4px; }
.msg.bot { background: #1e293b; border: 1px solid #334155; border-bottom-left-radius: 4px; }
.msg .sql-tag { display: inline-block; background: #334155; color: #94a3b8; font-size: 11px; padding: 2px 8px; border-radius: 4px; margin-bottom: 8px; cursor: pointer; }
.msg .sql-code { display: none; background: #0f172a; border: 1px solid #334155; border-radius: 6px; padding: 8px 12px; margin: 8px 0; font-family: monospace; font-size: 12px; color: #7dd3fc; }
.msg .sql-code.show { display: block; }
.stats { text-align: center; color: #475569; font-size: 12px; margin-top: 20px; }
.loading { display: inline-block; }
.loading::after { content: ''; animation: dots 1.5s steps(4) infinite; }
@keyframes dots { 0% { content: ''; } 25% { content: '.'; } 50% { content: '..'; } 75% { content: '...'; } }
.badge { display: inline-block; background: #065f46; color: #6ee7b7; font-size: 11px; padding: 2px 8px; border-radius: 10px; margin-left: 8px; }
.examples { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 20px; }
.examples button { padding: 6px 12px; border: 1px solid #334155; border-radius: 8px; background: transparent; color: #94a3b8; font-size: 13px; cursor: pointer; }
.examples button:hover { border-color: #38bdf8; color: #38bdf8; }
</style>
</head>
<body>
<div class="container">
  <h1>🏗️ BIM Ассистент</h1>
  <p class="subtitle">SQL-версия — быстро и дёшево. 95 196 элементов в базе данных.</p>

  <div class="key-row">
    <input type="password" id="apiKey" placeholder="API ключ ProxyAPI (sk-...)" />
    <button onclick="toggleKey()">👁</button>
  </div>

  <div class="examples">
    <button onclick="askExample(this)">Сколько котлов?</button>
    <button onclick="askExample(this)">Типы окон на 3 этаже</button>
    <button onclick="askExample(this)">Из чего сделаны стены?</button>
    <button onclick="askExample(this)">Оборудование на 1 этаже</button>
    <button onclick="askExample(this)">Сколько дверей в доме?</button>
  </div>

  <div class="input-row">
    <input type="text" id="question" placeholder="Задайте вопрос по BIM модели..." onkeydown="if(event.key==='Enter')askQ()" />
    <button id="sendBtn" onclick="askQ()">→</button>
  </div>

  <div class="chat" id="chat"></div>
  <div class="stats" id="stats"></div>
</div>

<script>
const chat = document.getElementById('chat');
const qInput = document.getElementById('question');
const keyInput = document.getElementById('apiKey');
const sendBtn = document.getElementById('sendBtn');

// Load saved key
const savedKey = localStorage.getItem('bim_api_key');
if (savedKey) keyInput.value = savedKey;

function toggleKey() {
  keyInput.type = keyInput.type === 'password' ? 'text' : 'password';
}

function askExample(btn) {
  qInput.value = btn.textContent;
  askQ();
}

async function askQ() {
  const q = qInput.value.trim();
  const key = keyInput.value.trim();
  if (!q) return;
  if (!key) { alert('Введите API ключ'); return; }

  localStorage.setItem('bim_api_key', key);

  // User message
  const userDiv = document.createElement('div');
  userDiv.className = 'msg user';
  userDiv.textContent = q;
  chat.appendChild(userDiv);

  // Bot loading
  const botDiv = document.createElement('div');
  botDiv.className = 'msg bot';
  botDiv.innerHTML = '<span class="loading">Думаю</span>';
  chat.appendChild(botDiv);

  qInput.value = '';
  sendBtn.disabled = true;
  chat.scrollTop = chat.scrollHeight;

  try {
    const t0 = Date.now();
    const resp = await fetch('/sql/api/ask', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({question: q, api_key: key})
    });

    if (!resp.ok) {
      const err = await resp.json();
      botDiv.innerHTML = '❌ ' + (err.detail || 'Ошибка');
      return;
    }

    const data = await resp.json();
    const elapsed = ((Date.now() - t0) / 1000).toFixed(1);
    const sqlId = 'sql-' + Date.now();

    botDiv.innerHTML =
      data.answer +
      '\\n\\n<span class="sql-tag" onclick="document.getElementById(\\'' + sqlId + '\\').classList.toggle(\\'show\\')">SQL ▾</span>' +
      '<span class="badge">' + elapsed + 'с · ' + data.rows_count + ' строк</span>' +
      '<div class="sql-code" id="' + sqlId + '">' + escHtml(data.sql) + '</div>';

  } catch (e) {
    botDiv.innerHTML = '❌ Ошибка сети: ' + e.message;
  } finally {
    sendBtn.disabled = false;
    chat.scrollTop = chat.scrollHeight;
  }
}

function escHtml(s) {
  return s.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
}

// Load stats
fetch('/sql/api/stats').then(r=>r.json()).then(d=>{
  document.getElementById('stats').textContent =
    'БД: ' + d.total_elements.toLocaleString() + ' элементов · ' + d.storeys + ' этажей · ' + d.spaces + ' помещений';
});
</script>
</body>
</html>"""

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8083)
