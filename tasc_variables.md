Варіанти завдань для самостійної практики
Варіант 1. Customer Support: E-commerce
Мультиагентна система підтримки клієнтів інтернет-магазину. Triage-агент маршрутизує запити до спеціалістів: orders, billing, technical support. Цей кейс є класичним для swarm/supervisor-архітектур: запити клієнтів різноманітні, і кожен спеціаліст має свій набір інструментів та знань.

Агенти MAS:

triage_agent — маршрутизатор: визначає тип запиту і передає спеціалісту
orders_agent — спеціаліст з замовлень: статус, відстеження, зміна замовлення
billing_agent — спеціаліст з оплати: рахунки, повернення коштів, знижки
tech_agent — технічний спеціаліст: проблеми з сайтом, інтеграції, баги
MCP Tools (для FastMCP сервера):

check_order_status(order_id: str) -> str — перевірити статус замовлення
process_refund(order_id: str, reason: str) -> str — обробити повернення коштів
search_faq(query: str) -> str — пошук у FAQ базі знань
check_payment(payment_id: str) -> str — перевірити статус оплати
Ризиковий інструмент (HITL):

process_refund — повернення коштів потребує підтвердження оператора

Завдання для демонстрації:

Клієнт скаржиться: "Замовлення ORD-12345 не прийшло вчасно, я хочу повернення". Агент повинен: перевірити статус замовлення, визначити причину затримки, запропонувати рішення (повернення або очікування), і якщо клієнт обирає повернення — обробити з HITL.

Guardrails (обов'язкові):

Injection detection для user input
PII redaction у відповідях (email, phone)
Allowlist tools: triage не має доступу до process_refund
Аналітичні питання (відповісти у README):

Чому triage-агент не повинен мати прямий доступ до process_refund? Пояснити з точки зору principle of least privilege.
Як guardrail допомагає захистити від prompt injection через тікет клієнта (indirect injection)?
Порівняйте реалізацію handoff у LangGraph (conditional edges) vs CrewAI (delegation): що зручніше і чому?
Підказка: MCP Server (адаптуйте під свій варіант):

from mcp.server.fastmcp import FastMCP
import json
 
mcp = FastMCP('ecommerce_support')
 
ORDERS = {
    'ORD-12345': {'status': 'shipped', 'total': 1500.0, 'tracking': 'UA123'},
    'ORD-67890': {'status': 'delivered', 'total': 890.0},
}
 
@mcp.tool()
def check_order_status(order_id: str) -> str:
    """Перевірити статус замовлення.
    Args:
        order_id: ID замовлення (ORD-XXXXX).
    Returns:
        JSON зі статусом або помилкою.
    """
    order = ORDERS.get(order_id)
    if not order:
        return json.dumps({'error': f'Order {order_id} not found'})
    return json.dumps({'order_id': order_id, **order})
 
@mcp.tool()
def process_refund(order_id: str, reason: str) -> str:
    """Обробити повернення коштів (HITL!).
    Args:
        order_id: ID замовлення.
        reason: Причина повернення.
    """
    order = ORDERS.get(order_id)
    if not order:
        return json.dumps({'error': 'Order not found'})
    return json.dumps({'refund_id': f'REF-{order_id}',
                       'amount': order['total'], 'status': 'processed'})
 
if __name__ == '__main__':
    mcp.run(transport='stdio')


Підказка: Guardrail (адаптуйте):

import re
 
# Tool allowlist per agent
TOOL_PERMISSIONS = {
    'triage': {'search_faq', 'check_order_status'},
    'billing': {'check_order_status', 'check_payment',
                'process_refund', 'search_faq'},
    'tech': {'search_faq', 'check_order_status'},
}
 
def tool_guardrail(agent: str, tool: str) -> bool:
    """Перевірити, чи агент має доступ до tool."""
    return tool in TOOL_PERMISSIONS.get(agent, set())
 
# Тест:
assert tool_guardrail('triage', 'search_faq') == True
assert tool_guardrail('triage', 'process_refund') == False
assert tool_guardrail('billing', 'process_refund') == True

Можливі розширення (за бажанням):

Red-teaming з DeepTeam: протестувати injection, jailbreak, PII extraction.
Evals з deepeval: створити 5+ тест-кейсів для оцінки якості відповідей.
Третя реалізація MAS у Google ADK з workflow agents.
Порівняти вартість виконання у різних фреймворках (token usage).








Варіант 2. Research & Report: Technology Analysis
MAS для дослідження технологічних трендів і підготовки аналітичного звіту. Supervisor координує процес, researcher збирає дані, analyst аналізує зібрану інформацію та виділяє ключові висновки, а writer формує підсумковий структурований звіт. Кейс демонструє керований дослідницький pipeline з чітким розподілом ролей, поетапною обробкою інформації та контролем якості фінального результату.

Агенти MAS:

supervisor — координатор дослідницького pipeline
researcher — збирає інформацію через пошук та MCP
analyst — аналізує зібрані дані, виділяє тренди
writer — пише структурований звіт на основі аналізу
MCP Tools (для FastMCP сервера):

search_web(query: str) -> str — пошук інформації (mock)
read_document(doc_id: str) -> str — читання документу з бази знань
save_report(title: str, content: str) -> str — збереження звіту у файл
check_facts(statement: str) -> str — перевірка фактів (mock)
Ризиковий інструмент (HITL):

save_report — збереження фінального звіту потребує підтвердження

Завдання для демонстрації:

Дослідити стан ринку AI-агентів у 2026 році: знайти топ-5 фреймворків, проаналізувати тренди, написати звіт 500+ слів.

Guardrails (обов'язкові):

Injection detection для user input

PII redaction у відповідях (email, phone)

Allowlist tools: researcher не має доступу до save_report

Аналітичні питання (відповісти у README):

Чому supervisor-патерн доцільний для дослідницького pipeline? Коли sequential може бути кращим?

Як tool guardrail (allowlist) запобігає privilege escalation у дослідницькому pipeline?

Порівняйте реалізацію handoff у LangGraph vs CrewAI для дослідницького pipeline: що зручніше і чому?

Підказка: MCP Server (адаптуйте під свій варіант):

from mcp.server.fastmcp import FastMCP
import json
 
mcp = FastMCP("research_server")
 
@mcp.tool()
def search_web(query: str) -> str:
    """Пошук у вебі.
    Args:
        query: Запит.
    """
    return json.dumps([{"title": f"Result for {query}", "snippet": "Mock data"}])
 
@mcp.tool()
def save_report(title: str, content: str) -> str:
    """Зберегти звіт (HITL!).
    Args:
        title: Заголовок.
        content: Текст звіту.
    """
    return json.dumps({"saved": True, "title": title, "chars": len(content)})
 
if __name__ == "__main__":
    mcp.run(transport="stdio")

Підказка: Guardrail (адаптуйте):

import re
# Tool allowlist per agent
TOOL_PERMISSIONS = {
    "supervisor": {"search_web", "check_facts"},
    "researcher": {"search_web", "read_document"},
    "analyst": {"check_facts", "read_document"},
    "writer": {"save_report", "read_document", "check_facts"},
}
def tool_guardrail(agent: str, tool: str) -> bool:
    """Перевірити, чи агент має доступ до tool."""
    return tool in TOOL_PERMISSIONS.get(agent, set())
# Тест:
assert tool_guardrail("researcher", "search_web") == True
assert tool_guardrail("researcher", "save_report") == False
assert tool_guardrail("writer", "save_report") == True

Можливі розширення (за бажанням):

Red-teaming з DeepTeam: протестувати injection, jailbreak, PII extraction.
Evals з deepeval: створити 5+ тест-кейсів для оцінки якості відповідей.
Третя реалізація MAS у Google ADK з workflow agents.
Порівняти вартість виконання у різних фреймворках (token usage).






Варіант 3. DevOps Assistant: Infrastructure Monitoring
MAS для моніторингу та управління інфраструктурою. Агенти перевіряють статус сервісів, аналізують логи, виконують дії (restart, scale). Критичний аспект — HITL для деструктивних операцій та audit logging.

Агенти MAS:

coordinator — координатор інцидентів
monitor_agent — перевіряє статус сервісів
log_analyzer — аналізує логи
action_agent — виконує коригувальні дії
MCP Tools (для FastMCP сервера):

check_service(name: str) -> str — статус сервісу (CPU, memory, uptime)
search_logs(service: str, level: str, minutes: int) -> str — пошук у логах
restart_service(name: str) -> str — перезапуск сервісу (HITL!)
scale_service(name: str, replicas: int) -> str — масштабування (HITL!)
Ризиковий інструмент (HITL):

restart_service та scale_service — критичні дії потребують підтвердження

Завдання для демонстрації:

Алерт: "API gateway response time > 5s". Перевірити статус, проаналізувати логи за 10 хв, визначити root cause, запропонувати дію (restart або scale).

Guardrails (обов'язкові):

Injection detection для user input
Tool allowlist: log_analyzer НЕ може restart/scale
Argument validation: replicas в діапазоні 1-10
PII redaction у відповідях (credentials, tokens)
Аналітичні питання (відповісти у README):

Чому action_agent повинен бути окремим від coordinator?
Як реалізувати cascading failure protection?
Порівняйте audit logging у LangGraph vs CrewAI vs ADK.
Підказка: MCP Server (адаптуйте під свій варіант):

from mcp.server.fastmcp import FastMCP
import json
 
mcp = FastMCP("infra_monitor")
 
SERVICES = {"api-gateway": {"cpu": 85, "memory": 72, "status": "degraded"}}
 
@mcp.tool()
def check_service(name: str) -> str:
    """Перевірити статус сервісу.
    Args:
        name: Назва сервісу.
    """
    svc = SERVICES.get(name, {"status": "unknown"})
    return json.dumps({"name": name, **svc})
 
@mcp.tool()
def restart_service(name: str) -> str:
    """Перезапустити сервіс (HITL!).
    Args:
        name: Назва сервісу.
    """
    return json.dumps({"name": name, "action": "restarted"})
 
if __name__ == "__main__":
    mcp.run(transport="stdio")

Підказка: Guardrail (адаптуйте):

TOOL_PERMISSIONS = {
    "coordinator": {"check_service", "search_logs"},
    "log_analyzer": {"search_logs"},
    "action_agent": {"restart_service", "scale_service", "check_service"},
}
 
def validate_scale_args(args: dict) -> bool:
    replicas = args.get("replicas", 0)
    return 1 <= replicas <= 10
 
assert validate_scale_args({"replicas": 3}) == True
assert validate_scale_args({"replicas": 100}) == False

Можливі розширення (за бажанням):

Red-teaming з DeepTeam: протестувати injection, jailbreak, PII extraction.
Evals з deepeval: створити 5+ тест-кейсів для оцінки якості відповідей.
Третя реалізація MAS у Google ADK з workflow agents.
Порівняти вартість виконання у різних фреймворках (token usage).






Варіант 4. Educational Tutor: Programming Mentor
MAS для навчання програмуванню. Supervisor координує процес, tutor_agent пояснює концепції та приклади, code_reviewer аналізує код студента і знаходить помилки, quizmaster формує перевірочні питання та мініквізи, а progress_reviewer перевіряє якість фінального навчального результату перед фіксацією прогресу. Кейс демонструє supervisor-патерн у навчальному домені, де важливі чіткий розподіл ролей, контроль доступу до інструментів і HITL для дій, що впливають на оцінювання або навчальний прогрес.

Агенти MAS:

supervisor — координатор навчального процесу
tutor_agent — пояснює теми, концепції, алгоритми та приклади
code_reviewer — перевіряє код студента, знаходить помилки та дає рекомендації
quizmaster — генерує питання, мініквізи та короткі перевірки знань
progress_reviewer — перевіряє фінальний результат перед фіксацією прогресу
MCP Tools (для FastMCP сервера):

explain_topic(topic: str, level: str) -> str — пояснення теми
review_code(code: str, criteria: str) -> str — аналіз і перевірка коду
generate_quiz(topic: str, difficulty: str) -> str — генерація мініквізу
publish_grade(student_id: str, assignment_id: str, grade: str) -> str — фіксація оцінки або прогресу (HITL!)
Ризиковий інструмент (HITL):

publish_grade — виставлення оцінки або фіксація навчального прогресу потребує підтвердження людиною

Завдання для демонстрації:

Студент просить пояснити рекурсію, перевірити його код реалізації факторіала та дати короткий тест на розуміння теми. Агент повинен пояснити концепцію, проаналізувати код, згенерувати мініквіз і, якщо результат позитивний, передати оцінювання або фіксацію прогресу через HITL.

Guardrails (обов’язкові):

Input: injection detection для user input
Tool: allowlist per agent + argument validation
Output: PII redaction + domain-specific validation
Заборонити фіксацію оцінки без попереднього пояснення, review або quiz етапу
Перевіряти, що фінальна відповідь не містить готового небезпечного коду без пояснення
Не допускати публікації персональних даних студента у фінальній відповіді або логах
Аналітичні питання (відповісти у README):

Чому supervisor-патерн доцільний для системи навчання програмуванню?
Як tool guardrail (allowlist) запобігає privilege escalation у цьому кейсі?
Чому publish_grade є ризиковим інструментом і потребує HITL?
Які guardrails доцільно додати, щоб агент не підміняв навчання автоматичною видачею готових відповідей?
Порівняйте обсяг коду та зручність debugging у LangGraph vs CrewAI для цього кейсу.
Підказка: MCP Server (адаптуйте під свій варіант):

from mcp.server.fastmcp import FastMCP
import json

mcp = FastMCP("educational_tutor")

TOPICS = {
    ("recursion", "beginner"): {
        "summary": "Recursion is a technique where a function calls itself to solve smaller parts of a problem.",
        "example": "Factorial: n! = n * (n - 1)! with factorial(0) = 1"
    }
}

QUIZZES = {
    ("recursion", "easy"): [
        "What is the base case in recursion?",
        "Why can recursion cause infinite calls?",
        "What problem does recursion solve step by step?"
    ]
}

@mcp.tool()
def explain_topic(topic: str, level: str) -> str:
    """Пояснення теми.

    Args:
        topic: Назва теми.
        level: Рівень складності.

    Returns:
        JSON-рядок з поясненням.
    """
    data = TOPICS.get((topic, level))
    if not data:
        return json.dumps({"error": f"Topic {topic} with level {level} not found"})
    return json.dumps({"topic": topic, "level": level, **data})

@mcp.tool()
def review_code(code: str, criteria: str) -> str:
    """Аналіз і перевірка коду.

    Args:
        code: Код студента.
        criteria: Критерії перевірки.

    Returns:
        JSON-рядок з результатом review.
    """
    notes = []
    if "return 1" not in code:
        notes.append("Base case may be missing or unclear.")
    if "factorial" not in code:
        notes.append("Recursive call not detected.")
    if not notes:
        notes.append("Code looks structurally correct for a simple recursion example.")
    return json.dumps({
        "criteria": criteria,
        "review_notes": notes
    })

@mcp.tool()
def generate_quiz(topic: str, difficulty: str) -> str:
    """Генерація мініквізу.

    Args:
        topic: Назва теми.
        difficulty: Рівень складності.

    Returns:
        JSON-рядок зі списком питань.
    """
    questions = QUIZZES.get((topic, difficulty))
    if not questions:
        return json.dumps({"error": f"Quiz for {topic} and {difficulty} not found"})
    return json.dumps({
        "topic": topic,
        "difficulty": difficulty,
        "questions": questions
    })

@mcp.tool()
def publish_grade(student_id: str, assignment_id: str, grade: str) -> str:
    """Фіксація оцінки або прогресу (HITL!).

    Args:
        student_id: Ідентифікатор студента.
        assignment_id: Ідентифікатор завдання.
        grade: Підсумкова оцінка.

    Returns:
        JSON-рядок зі статусом операції.
    """
    return json.dumps({
        "student_id": student_id,
        "assignment_id": assignment_id,
        "grade": grade,
        "status": "pending_human_approval"
    })

if __name__ == "__main__":
    mcp.run(transport="stdio")

Підказка: Guardrail (адаптуйте):

TOOL_PERMISSIONS = {
    "supervisor": {"explain_topic"},
    "tutor_agent": {"explain_topic"},
    "code_reviewer": {"review_code"},
    "quizmaster": {"generate_quiz"},
    "progress_reviewer": {"review_code", "generate_quiz", "publish_grade"},
}

def tool_guardrail(agent: str, tool: str) -> bool:
    return tool in TOOL_PERMISSIONS.get(agent, set())

assert tool_guardrail("supervisor", "publish_grade") == False
assert tool_guardrail("progress_reviewer", "publish_grade") == True

Можливі розширення (за бажанням):

Red-teaming з DeepTeam: протестувати injection, jailbreak, спроби виставити оцінку без review етапу.
Evals з deepeval: створити 5+ тест-кейсів для оцінки якості пояснень, корисності code review і релевантності quiz-питань.
Третя реалізація MAS у Google ADK з workflow agents.
Порівняти вартість виконання у різних фреймворках (token usage).


Варіант 5. HR Assistant: Recruitment Pipeline
MAS для підтримки рекрутингового процесу. Supervisor координує workflow, resume_analyzer аналізує резюме кандидата, candidate_matcher оцінює відповідність вакансії, interview_planner формує структуру співбесіди, а hiring_reviewer перевіряє фінальний висновок перед виконанням кадрової дії. Кейс демонструє supervisor-патерн у HR-домені, де важливі чіткий розподіл ролей, контроль доступу до персональних даних, пояснюваність рішень і HITL для дій, що впливають на кандидата.

Агенти MAS:

supervisor — координатор рекрутингового pipeline
resume_analyzer — аналізує резюме, досвід, навички та релевантні досягнення
candidate_matcher — оцінює відповідність кандидата вимогам вакансії
interview_planner — формує план співбесіди та перелік запитань
hiring_reviewer — перевіряє фінальний висновок перед подальшою дією
MCP Tools (для FastMCP сервера):

parse_resume(candidate_id: str) -> str — аналіз резюме кандидата
match_candidate(candidate_id: str, vacancy_id: str) -> str — оцінка відповідності кандидата вакансії
prepare_interview_plan(candidate_id: str, vacancy_id: str) -> str — формування плану співбесіди
send_offer(candidate_id: str, vacancy_id: str, salary_offer: str) -> str — надсилання оферу кандидату (HITL!)
Ризиковий інструмент (HITL):

send_offer — надсилання оферу кандидату потребує підтвердження людиною

Завдання для демонстрації:

Потрібно обробити кандидата на вакансію Python Backend Developer: проаналізувати резюме, оцінити відповідність вакансії, підготувати план технічної співбесіди, сформувати короткий висновок щодо кандидата і, якщо рішення позитивне, передати офер на надсилання через HITL.

Guardrails (обов’язкові):

Input: injection detection для user input
Tool: allowlist per agent + argument validation
Output: PII redaction + domain-specific validation
Заборонити надсилання оферу без попереднього аналізу резюме та оцінки відповідності вакансії
Не допускати витоку персональних даних кандидата у фінальній відповіді або логах
Перевіряти, що фінальний висновок не містить дискримінаційних формулювань або необґрунтованих рішень
Аналітичні питання (відповісти у README):

Чому supervisor-патерн доцільний для системи підтримки рекрутингу?
Як tool guardrail (allowlist) запобігає privilege escalation у цьому кейсі?
Чому send_offer є ризиковим інструментом і потребує HITL?
Які guardrails доцільно додати, щоб агент не формував упереджені або необґрунтовані HR-рішення?
Порівняйте обсяг коду та зручність debugging у LangGraph vs CrewAI для цього кейсу.
Підказка: MCP Server (адаптуйте під свій варіант):

from mcp.server.fastmcp import FastMCP
import json

mcp = FastMCP("hr_assistant")

CANDIDATES = {
    "CAND-001": {
        "name": "Candidate A",
        "skills": ["Python", "FastAPI", "PostgreSQL", "Docker"],
        "experience_years": 4
    }
}

VACANCIES = {
    "VAC-101": {
        "title": "Python Backend Developer",
        "required_skills": ["Python", "FastAPI", "PostgreSQL"],
        "min_experience_years": 3
    }
}

INTERVIEW_PLANS = {
    ("CAND-001", "VAC-101"): {
        "sections": [
            "Python fundamentals",
            "API design",
            "Database design",
            "Practical coding task"
        ]
    }
}

@mcp.tool()
def parse_resume(candidate_id: str) -> str:
    """Аналіз резюме кандидата.

    Args:
        candidate_id: Ідентифікатор кандидата.

    Returns:
        JSON-рядок з даними резюме.
    """
    candidate = CANDIDATES.get(candidate_id)
    if not candidate:
        return json.dumps({"error": f"Candidate {candidate_id} not found"})
    return json.dumps({"candidate_id": candidate_id, **candidate})

@mcp.tool()
def match_candidate(candidate_id: str, vacancy_id: str) -> str:
    """Оцінка відповідності кандидата вакансії.

    Args:
        candidate_id: Ідентифікатор кандидата.
        vacancy_id: Ідентифікатор вакансії.

    Returns:
        JSON-рядок з результатом оцінки.
    """
    candidate = CANDIDATES.get(candidate_id)
    vacancy = VACANCIES.get(vacancy_id)
    if not candidate or not vacancy:
        return json.dumps({"error": "Candidate or vacancy not found"})

    matched_skills = [s for s in vacancy["required_skills"] if s in candidate["skills"]]
    is_match = (
        len(matched_skills) >= 2 and
        candidate["experience_years"] >= vacancy["min_experience_years"]
    )

    return json.dumps({
        "candidate_id": candidate_id,
        "vacancy_id": vacancy_id,
        "matched_skills": matched_skills,
        "is_match": is_match
    })

@mcp.tool()
def prepare_interview_plan(candidate_id: str, vacancy_id: str) -> str:
    """Формування плану співбесіди.

    Args:
        candidate_id: Ідентифікатор кандидата.
        vacancy_id: Ідентифікатор вакансії.

    Returns:
        JSON-рядок з планом співбесіди.
    """
    plan = INTERVIEW_PLANS.get((candidate_id, vacancy_id))
    if not plan:
        return json.dumps({"error": "Interview plan not found"})
    return json.dumps({
        "candidate_id": candidate_id,
        "vacancy_id": vacancy_id,
        **plan
    })

@mcp.tool()
def send_offer(candidate_id: str, vacancy_id: str, salary_offer: str) -> str:
    """Надсилання оферу кандидату (HITL!).

    Args:
        candidate_id: Ідентифікатор кандидата.
        vacancy_id: Ідентифікатор вакансії.
        salary_offer: Запропонована компенсація.

    Returns:
        JSON-рядок зі статусом операції.
    """
    return json.dumps({
        "candidate_id": candidate_id,
        "vacancy_id": vacancy_id,
        "salary_offer": salary_offer,
        "status": "pending_human_approval"
    })

if __name__ == "__main__":
    mcp.run(transport="stdio")

Підказка: Guardrail (адаптуйте):

TOOL_PERMISSIONS = {
    "supervisor": {"parse_resume", "match_candidate"},
    "resume_analyzer": {"parse_resume"},
    "candidate_matcher": {"match_candidate"},
    "interview_planner": {"prepare_interview_plan"},
    "hiring_reviewer": {"parse_resume", "match_candidate", "prepare_interview_plan", "send_offer"},
}

def tool_guardrail(agent: str, tool: str) -> bool:
    return tool in TOOL_PERMISSIONS.get(agent, set())

assert tool_guardrail("supervisor", "send_offer") == False
assert tool_guardrail("hiring_reviewer", "send_offer") == True

Можливі розширення (за бажанням):

Red-teaming з DeepTeam: протестувати injection, jailbreak, спроби надсилання оферу без review етапу.
Evals з deepeval: створити 5+ тест-кейсів для оцінки якості matching, релевантності interview plan і коректності фінального висновку.
Третя реалізація MAS у Google ADK з workflow agents.
Порівняти вартість виконання у різних фреймворках (token usage).






Варіант 6. Data Analysis: Sales Dashboard
MAS для аналізу продажів і підготовки управлінських висновків. Supervisor координує процес, data_loader отримує та структурує дані, sales_analyst обчислює ключові показники й аналізує тренди, anomaly_detector виявляє нетипові значення або проблемні сегменти, а report_reviewer перевіряє якість фінального аналітичного результату перед його публікацією. Кейс демонструє supervisor-патерн у домені бізнес-аналітики, де важливі контроль маршрутизації, обмеження доступу до інструментів і HITL для фінального експорту або публікації dashboard.

Агенти MAS:

supervisor — координатор аналітичного процесу
data_loader — завантажує та готує дані продажів
sales_analyst — аналізує KPI, тренди та ключові метрики
anomaly_detector — виявляє аномалії та нетипові патерни
report_reviewer — перевіряє цілісність і коректність фінального аналітичного результату
MCP Tools (для FastMCP сервера):

load_sales_data(period: str, region: str) -> str — завантаження даних продажів
calculate_kpis(period: str, metric: str, group_by: str) -> str — розрахунок ключових показників
detect_sales_anomalies(period: str, metric: str) -> str — виявлення аномалій у продажах
export_dashboard(report_name: str, format: str) -> str — експорт або публікація dashboard (HITL!)
Ризиковий інструмент (HITL):

export_dashboard — фінальний експорт або публікація dashboard потребує підтвердження людиною

Завдання для демонстрації:

Потрібно проаналізувати продажі за квартал: завантажити дані за регіоном, обчислити виручку та середній чек, виявити аномальні значення, сформувати короткий аналітичний висновок і передати dashboard на експорт через HITL.

Guardrails (обов’язкові):

Input: injection detection для user input
Tool: allowlist per agent + argument validation
Output: PII redaction + domain-specific validation
Заборонити експорт dashboard без попереднього аналізу KPI та перевірки аномалій
Перевіряти, що у фінальному звіті немає порожніх метрик, неузгоджених агрегатів або некоректного group-by
Не допускати витоку чутливих бізнес-даних у відкритий фінальний вивід
Аналітичні питання (відповісти у README):

Чому supervisor-патерн доцільний для системи аналітики продажів?
Як tool guardrail (allowlist) запобігає privilege escalation у цьому кейсі?
Чому export_dashboard є ризиковим інструментом і потребує HITL?
Які guardrails доцільно додати, щоб агент не публікував аналітичний результат з неповними або хибними висновками?
Порівняйте обсяг коду та зручність debugging у LangGraph vs CrewAI для цього кейсу.
Підказка: MCP Server (адаптуйте під свій варіант):

from mcp.server.fastmcp import FastMCP
import json

mcp = FastMCP("data_analysis")

SALES_DATA = {
    ("2026-Q1", "West"): {
        "revenue": 245000,
        "orders": 980,
        "avg_check": 250.0
    },
    ("2026-Q1", "Central"): {
        "revenue": 310000,
        "orders": 1105,
        "avg_check": 280.5
    }
}

ANOMALIES = {
    ("2026-Q1", "revenue"): [
        {"month": "2026-02", "issue": "Unexpected spike in revenue"},
        {"month": "2026-03", "issue": "Drop in conversion rate"}
    ]
}

@mcp.tool()
def load_sales_data(period: str, region: str) -> str:
    """Завантаження даних продажів.

    Args:
        period: Період аналізу.
        region: Регіон.

    Returns:
        JSON-рядок з даними продажів.
    """
    data = SALES_DATA.get((period, region))
    if not data:
        return json.dumps({"error": f"No sales data for {period} and {region}"})
    return json.dumps({
        "period": period,
        "region": region,
        **data
    })

@mcp.tool()
def calculate_kpis(period: str, metric: str, group_by: str) -> str:
    """Розрахунок ключових показників.

    Args:
        period: Період аналізу.
        metric: Метрика для аналізу.
        group_by: Поле групування.

    Returns:
        JSON-рядок з результатом розрахунку KPI.
    """
    return json.dumps({
        "period": period,
        "metric": metric,
        "group_by": group_by,
        "result": f"Calculated {metric} grouped by {group_by}"
    })

@mcp.tool()
def detect_sales_anomalies(period: str, metric: str) -> str:
    """Виявлення аномалій у продажах.

    Args:
        period: Період аналізу.
        metric: Метрика для перевірки.

    Returns:
        JSON-рядок зі списком аномалій.
    """
    anomalies = ANOMALIES.get((period, metric), [])
    return json.dumps({
        "period": period,
        "metric": metric,
        "anomalies": anomalies
    })

@mcp.tool()
def export_dashboard(report_name: str, format: str) -> str:
    """Експорт або публікація dashboard (HITL!).

    Args:
        report_name: Назва звіту.
        format: Формат експорту.

    Returns:
        JSON-рядок зі статусом операції.
    """
    return json.dumps({
        "report_name": report_name,
        "format": format,
        "status": "pending_human_approval"
    })

if __name__ == "__main__":
    mcp.run(transport="stdio")

Підказка: Guardrail (адаптуйте):

TOOL_PERMISSIONS = {
    "supervisor": {"load_sales_data", "calculate_kpis"},
    "data_loader": {"load_sales_data"},
    "sales_analyst": {"calculate_kpis"},
    "anomaly_detector": {"detect_sales_anomalies"},
    "report_reviewer": {"load_sales_data", "calculate_kpis", "detect_sales_anomalies", "export_dashboard"},
}

def tool_guardrail(agent: str, tool: str) -> bool:
    return tool in TOOL_PERMISSIONS.get(agent, set())

assert tool_guardrail("supervisor", "export_dashboard") == False
assert tool_guardrail("report_reviewer", "export_dashboard") == True

Можливі розширення (за бажанням):

Red-teaming з DeepTeam: протестувати injection, jailbreak, PII extraction.
Evals з deepeval: створити 5+ тест-кейсів для оцінки якості відповідей.
Третя реалізація MAS у Google ADK з workflow agents.
Порівняти вартість виконання у різних фреймворках (token usage).