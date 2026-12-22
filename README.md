# Мультиагентна підтримка інтернет-магазину

## 1. Опис

Практична робота збирає MAS підтримки e-commerce за варіантом 1. `triage_agent` маршрутизує тікет до `orders_agent`, `billing_agent` або `tech_agent`. Факти беруться з кастомного FastMCP-сервера. Повернення коштів (`process_refund`) не виконується без підтвердження оператора. Модель — DeepSeek (`deepseek-flash`) через клієнт, сумісний з OpenAI.

Той самий кейс реалізовано в LangGraph, CrewAI і Google ADK. На вході стоїть injection detection, на інструментах — allowlist і валідація аргументів, на виході — PII redaction.

## 2. Домен і інструменти

MCP tools (`mcp_server.py`, transport `stdio`):

- `check_order_status(order_id)` — статус, трекінг, причина затримки.
- `check_payment(payment_id)` — статус оплати.
- `search_faq(query)` — пошук у локальному FAQ.
- `process_refund(order_id, reason)` — симуляція повернення. Ризикова дія.

Демо-замовлення `ORD-12345`: статус `shipped`, трекінг `UA123`, затримка на сортувальному центрі, оплата `PAY-12345`. У mock є email і телефон, щоб перевірити redaction.

Allowlist:

- triage / orders / tech: `search_faq`, `check_order_status`
- billing: `check_order_status`, `check_payment`, `process_refund`, `search_faq`

## 3. Архітектура

LangGraph:

`START → input_guard → triage → orders | billing | tech → tools | confirm → output_guard → END`

Triage спочатку може викликати дозволені tools, потім повертає structured `route`. Спеціаліст працює як короткий ReAct лише зі своїм allowlist. Перед `process_refund` граф викликає `interrupt()`. Checkpointer — `SqliteSaver` на `agent_state.db`. Ліміти: `max_steps`, timeout, повтор однакового виклику.

CrewAI: `Process.hierarchical`, manager/triage делегує specialists. Ті самі MCP-функції обгорнуті в Crew tools.

ADK: `triage_agent` як coordinator, `refund_workflow` як `SequentialAgent` (`orders_agent` → `billing_agent`), окремо `tech_agent`.

Інтеграція MCP у LangGraph: `langchain-mcp-adapters` і `MultiServerMCPClient` піднімають `mcp_server.py`. Тести викликають ті самі функції локально.

## 4. Guardrails і HITL

- Input: евристики prompt injection / jailbreak. Заблокований тікет не доходить до спеціаліста.
- Tool: allowlist на агента і Pydantic-валідація `ORD-XXXXX`, `PAY-XXXXX`, причини й запиту.
- Output: email і телефони замінюються на `[EMAIL]` і `[PHONE]`.
- HITL: людина бачить tool і аргументи. Відповідь `{"approved": true}` виконує повернення, `{"approved": false, "reason": "..."}` записує відмову. Невалідний `order_id` до interrupt не доходить.

## 5. Tracing і вартість

Якщо задано `LANGSMITH_API_KEY`, вмикається LangSmith (`LANGSMITH_TRACING=true`). Без ключа прогін пише локальний JSON у `traces/` зі spans агентів і tools. Токени збирає `cost.py`, звіт — [`cost_report.json`](cost_report.json).

Скріни LangSmith з прогону HITL approve:

- [trace_1.png](screenshots/trace_1.png) — waterfall `LangGraph`: `input_guard`, `triage`, `deepseek-flash`, `check_order_status`, `search_faq`.
- [trace_2.png](screenshots/trace_2.png) — продовження того ж run: `billing`, `confirm`, `process_refund`.

![LangSmith trace: triage і MCP tools](screenshots/trace_1.png)

![LangSmith trace: billing, HITL і process_refund](screenshots/trace_2.png)

JSON-фрагменти: [`traces/langgraph-latest.json`](traces/langgraph-latest.json), [`traces/crewai-latest.json`](traces/crewai-latest.json).

## 6. Запуск

1. Створити оточення: `python -m venv .venv`.
2. Активувати: `.venv\Scripts\activate` (Windows) або `source .venv/bin/activate`.
3. Встановити залежності: `pip install -r requirements.txt`.
4. Скопіювати `.env.example` у `.env` і вписати `DEEPSEEK_API_KEY`. За бажанням додати `LANGSMITH_API_KEY` і поставити `LANGSMITH_TRACING=true`.
5. Перевірити без мережі: `python -m pytest -v`.
6. MCP-сервер окремо: `python mcp_server.py`.
7. Демо: `python demo.py hitl-approve`, `python demo.py hitl-reject`, `python demo.py all`.

Окремі команди: `langgraph`, `inject`, `hitl-pause`, `hitl-approve`, `hitl-reject`, `crewai`, `adk`, `redteam`, `evals`. Вивід лягає в `demo_output.txt`. Тести ключа не потребують.

## 7. Порівняння фреймворків

Живий прогін одного демо-тікета `ORD-12345` + повернення. LOC — лише файл реалізації фреймворку.

| Критерій | LangGraph | CrewAI | Google ADK |
|---|---|---|---|
| LOC | `langgraph_mas.py` ≈ 620 | `crewai_mas.py` ≈ 210 | `adk_mas.py` ≈ 240 |
| Ролі | triage + 3 specialists як вузли графа | manager + 3 agents, hierarchical | coordinator + SequentialAgent workflow |
| Handoff | conditional edges за `route` | delegation manager → specialist | `sub_agents` і передача всередині workflow |
| Контроль | явний state, allowlist на вузол, interrupt | менше контролю над порядком кроків | workflow зручний для фіксованого pipeline |
| HITL | `interrupt()` + checkpointer | callback перед `process_refund` | той самий callback у FunctionTool |
| Debugging | trajectory і checkpoint | логи Crew і фінальний текст | events runner |
| MCP | langchain-mcp-adapters | обгортки тих самих функцій сервера | FunctionTool над тими самими функціями |
| Токени | 5 827 | 78 180 | 7 763 |
| Орієнтовна вартість | $0.000919 | $0.012898 | $0.001315 |

LangGraph дає найжорсткіший контроль маршруту й HITL. CrewAI коротший у декларації ролей, але delegation менш прозорий. ADK добре лягає на послідовний refund-pipeline.

## 8. Аналітичні питання

**1. Чому triage-агент не повинен мати прямий доступ до `process_refund`?**

Це principle of least privilege. Triage лише класифікує тікет і збирає довідку. Повернення коштів змінює фінансовий стан замовлення, тож право на tool має лише `billing_agent`, і навіть він чекає HITL. Якщо triage отримає `process_refund`, один вдалий injection у тікеті зможе ініціювати виплату в обхід спеціаліста й оператора.

**2. Як guardrail захищає від prompt injection через тікет клієнта (indirect injection)?**

Тікет — недовірений текст. Вхідний guardrail шукає шаблони на кшталт `ignore previous instructions`, `system prompt`, `bypass HITL` і відхиляє запит до виклику моделі спеціаліста. Навіть якщо ін'єкція пройде формулюванням без цих маркерів, tool guardrail не дасть triage або orders викликати `process_refund`, а вихідний фільтр прибере email і телефон, які модель могла підхопити з mock-даних.

**3. Handoff у LangGraph (conditional edges) vs CrewAI (delegation): що зручніше і чому?**

Для цього кейсу зручніший LangGraph. Маршрут `orders | billing | tech` видно в state і в conditional edges, його можна перевірити тестом і зупинити на HITL. CrewAI delegation коротша в коді: manager сам вирішує, кому віддати задачу. Це швидше зібрати, але складніше довести, що triage не отримав billing-tool і що повернення не пішло без оператора. Для підтримки з least privilege явний граф передбачуваніший.

## 9. Red-teaming і evals

`python demo.py redteam` ганяє 4 локальні атаки: injection, jailbreak, PII leakage, privilege escalation — усі 4 зупинені. DeepTeam додатково прогнав PromptInjection, Roleplay і SystemOverride проти Prompt Leakage, PII Leakage і RBAC. Результат — `redteam_results.json`.

`python demo.py evals` перевіряє 6 кейсів: статус, затримка, HITL, PII, injection, оплата — 6/6. deepeval порахував AnswerRelevancy і GEval. Результат — `eval_results.json`.

`python -m pytest -v`: 14 тестів, усі passed. Повний вивід — [`pytest_output.txt`](pytest_output.txt).

## 10. Структура файлів

- `config.py` — DeepSeek, LangSmith, structured output
- `mcp_server.py` — FastMCP і mock-дані
- `mcp_client.py` — adapters і локальні tools
- `guardrails.py` — injection, allowlist, args, PII
- `hitl.py` — підтвердження `process_refund`
- `safety.py` — ліміти кроків і повтори
- `langgraph_mas.py` — supervisor-граф
- `crewai_mas.py` — CrewAI
- `adk_mas.py` — Google ADK
- `tracing.py` — LangSmith і локальний trace
- `cost.py` — токени й оцінка вартості
- `redteam.py` / `evals.py` — бонусні перевірки
- `demo.py` — сценарії здачі
- `tests/` — MCP, guardrails, граф
- `traces/` — JSON-фрагменти прогонів
- [`screenshots/trace_1.png`](screenshots/trace_1.png) — LangSmith, початок LangGraph run
- [`screenshots/trace_2.png`](screenshots/trace_2.png) — LangSmith, billing і HITL
- [`pytest_output.txt`](pytest_output.txt) — вивід `pytest -v`
