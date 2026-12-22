Практичне завдання №2



Практичне завдання не передбачає оцінки. За його виконання ви можете отримати Залік або Незалік.

Ця практична робота свідомо побудована як залік/незалік не тому, що менш важлива за оцінювані домашні завдання — а тому, що має іншу функцію. Це ваш безпечний полігон для здобуття інженерної компетенції, на яку спиратиметься вся подальша робота в курсі і — практично — ваш наступний робочий проєкт з агентами.




Вступ



Це практичне завдання присвячене закріпленню навичок побудови мультиагентних систем (MAS), інтеграції з зовнішніми ресурсами через MCP (Model Context Protocol) та впровадження security hardening. Робота поєднує матеріали тем 6–9: архітектури MAS (supervisor, swarm), фреймворки (LangGraph, CrewAI, AutoGen, ADK), протоколи інтеграції (MCP), безпеку (OWASP, guardrails) та observability (tracing).



Кожен варіант містить: опис домену, ролі агентів, MCP tools, ризиковий інструмент для HITL, демонстраційне завдання, guardrails та аналітичні питання. Код-підказки допоможуть почати роботу — адаптуйте їх під свій варіант.



Що потрібно зробити



Спроєктувати MAS з 3+ агентами та supervisor/coordinator у LangGraph. Визначити ролі, інструменти та handoff-правила.
Реалізувати той самий кейс у CrewAI або AutoGen/AG2. Порівняти LOC, контроль, debugging, споживання токенів.
Створити кастомний MCP-сервер (FastMCP) з 3-4 tools та інтегрувати MCP tools в агента (McpToolset, mcps або langchain-mcp-adapters).
Налаштувати tracing (LangSmith або Langfuse) для обох реалізацій.
Реалізувати guardrails: input (injection detection), tool (allowlist + argument validation), output (PII redaction). Провести базовий red-teaming.
Реалізувати Human-in-the-Loop для ризикового інструмента з варіанту.
Написати тести pytest: MCP tools (≥3 тести) + guardrails (≥3 тести). Оформити README з архітектурою, інструкцією та порівняльною таблицею.




Вимоги до роботи



Обов’язкові вимоги

Код структурований, з коментарями українською мовою
MAS у LangGraph з supervisor/coordinator та 3+ агентами
MAS у CrewAI або AutoGen — той самий кейс, порівняльна таблиця
Кастомний MCP-сервер (FastMCP) з 3-4 tools
MCP tools інтегровано в агента (McpToolset / mcps / langchain-mcp-adapters)
Tracing (LangSmith або Langfuse) увімкнено, trace показано
Input guardrail: injection detection
Tool guardrail: allowlist per agent + argument validation
Output guardrail: PII redaction
Human-in-the-Loop для ризикового tool (вказано у варіанті)
Тести pytest: MCP tools (≥3) + guardrails (≥3)
README з архітектурою, інструкцією, порівняльною таблицею


Додаткові вимоги (за бажанням)

Red-teaming з DeepTeam: 3+ типи атак, результати документовані
Evals з deepeval: 5+ тест-кейсів з AnswerRelevancy та/або GEval
Третя реалізація MAS у Google ADK з workflow agents
Cost tracking: вимірювання вартості виконання у різних фреймворках




Критерії оцінювання (Залік/Незалік)



Розділ	Критерій	Макс.	Як зараховується
Обов’язкові	MAS у LangGraph (supervisor + 3 агенти)	1.5	Працюючий граф, handoffs, routing
Обов’язкові	MAS у CrewAI/AutoGen + порівняння	1.0	Той самий кейс, порівняльна таблиця
Обов’язкові	MCP Server (FastMCP) + інтеграція	1.5	3+ tools, підключено до агента
Обов’язкові	Tracing (LangSmith/Langfuse)	0.5	Trace видно, spans коректні
Обов’язкові	Guardrails (input + tool + output)	1.5	Injection, allowlist, PII — працюють
Обов’язкові	HITL для ризикового tool	0.5	interrupt/approval працює
Обов’язкові	Тести pytest + README	1.0	≥6 тестів + README з архітектурою
Обов’язкові	Код структурований	0.5	Зрозуміла структура, коментарі
Додаткові	Red-teaming (DeepTeam)	0.5	3+ атаки, результати
Додаткові	Evals (deepeval)	0.5	5+ тест-кейсів, scores
Додаткові	Третя реалізація (ADK)	0.5	Працюючий агент + порівняння
Додаткові	Cost tracking	0.5	Витрати, порівняння
Разом		10.0	8.0 обов’язкові + 2.0 бонусні




Формат здачі



Jupyter Notebook (.ipynb) або Python-файли (.py) з повним кодом рішення.
MCP Server як окремий файл (mcp_server.py).
Скріншот або JSON-фрагмент trace з LangSmith/Langfuse.
README.md з описом архітектури, інструкцією запуску, порівняльною таблицею та відповідями на аналітичні питання.
Результати тестів (вивід pytest -v).