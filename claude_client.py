"""
Клиент для вызова Claude Code CLI
"""
import asyncio
import logging
import json
import os
from config import CLAUDE_PATH, CLAUDE_TIMEOUT

logger = logging.getLogger(__name__)

_claude_semaphore = None
_queue_count = 0
_queue_lock = None


def get_semaphore():
    global _claude_semaphore
    if _claude_semaphore is None:
        _claude_semaphore = asyncio.Semaphore(3)
    return _claude_semaphore


def get_queue_lock():
    global _queue_lock
    if _queue_lock is None:
        _queue_lock = asyncio.Lock()
    return _queue_lock


async def get_queue_position() -> int:
    global _queue_count
    async with get_queue_lock():
        _queue_count += 1
        return _queue_count


async def release_queue_position():
    global _queue_count
    async with get_queue_lock():
        _queue_count = max(0, _queue_count - 1)


def read_file_content(filepath: str) -> str:
    """Читает содержимое файла"""
    try:
        if filepath.lower().endswith('.pdf'):
            try:
                import pdfplumber
                with pdfplumber.open(filepath) as pdf:
                    text = ""
                    for page in pdf.pages[:10]:
                        text += page.extract_text() or ""
                    return text[:5000]
            except:
                return f"[PDF: {os.path.basename(filepath)}]"
        elif filepath.lower().endswith(('.txt', '.md', '.py', '.json', '.csv')):
            with open(filepath, 'r', encoding='utf-8', errors='ignore') as f:
                return f.read()[:5000]
        else:
            return f"[Файл: {os.path.basename(filepath)}]"
    except Exception as e:
        return f"[Ошибка: {e}]"


async def call_claude(prompt: str, files: list[str] = None, queue_callback=None) -> str:
    """Вызывает Claude Code CLI"""
    position = await get_queue_position()

    try:
        if position > 3 and queue_callback:
            await queue_callback(position - 3)

        async with get_semaphore():
            return await _call_claude_internal(prompt, files)
    finally:
        await release_queue_position()


async def _call_claude_internal(prompt: str, files: list[str] = None) -> str:
    """Внутренняя функция вызова Claude"""
    full_prompt = prompt

    if files:
        file_contents = []
        for f in files:
            if os.path.exists(f):
                content = read_file_content(f)
                if content:
                    file_contents.append(f"\n\n=== {os.path.basename(f)} ===\n{content}")
        if file_contents:
            full_prompt += "\n\n--- ФАЙЛЫ ---" + "".join(file_contents)

    cmd = [
        CLAUDE_PATH, '-p', full_prompt,
        '--output-format', 'text',
        '--disallowedTools', 'Write,Bash,Edit,NotebookEdit',
    ]

    logger.info(f'Calling Claude, prompt: {len(full_prompt)} chars')

    try:
        process = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd='/opt/project-bot'
        )

        stdout, stderr = await asyncio.wait_for(
            process.communicate(),
            timeout=CLAUDE_TIMEOUT
        )

        if process.returncode != 0:
            error = stderr.decode('utf-8', errors='replace')
            logger.error(f'Claude error: {error}')
            raise Exception(f'Claude error: {error}')

        response = stdout.decode('utf-8', errors='replace')
        logger.info(f'Claude response: {len(response)} chars')
        return response.strip()

    except asyncio.TimeoutError:
        raise Exception('Превышено время ожидания')
    except Exception as e:
        logger.error(f'Claude failed: {e}')
        raise


def build_project_prompt(topic: str, user_files: list[str] = None) -> str:
    """Промпт для генерации проекта в формате JSON"""
    prompt = f'''Создай индивидуальный итоговый проект на тему: "{topic}"

Выдай ответ СТРОГО в формате JSON (и НИЧЕГО кроме JSON):

{{
  "title_page": {{
    "institution": "Государственное бюджетное общеобразовательное учреждение",
    "subject": "предметная область",
    "author": "[ФИО ученика]",
    "class": "[класс]",
    "supervisor": "[ФИО руководителя]",
    "supervisor_position": "учитель",
    "city": "Санкт-Петербург",
    "year": "2025"
  }},
  "introduction": {{
    "relevance": [
      "Первый абзац об актуальности темы. 3-4 предложения.",
      "Второй абзац об актуальности. 3-4 предложения."
    ],
    "goal": "Цель исследования одним предложением.",
    "tasks": [
      "Изучить теоретические основы...",
      "Проанализировать...",
      "Провести исследование...",
      "Сравнить результаты...",
      "Сформулировать выводы..."
    ],
    "hypothesis": "Гипотеза исследования одним предложением."
  }},
  "chapters": [
    {{
      "title": "Глава 1. Теоретические основы темы",
      "intro": "Вводный абзац к главе.",
      "subsections": [
        {{
          "number": "1.1.",
          "title": "Название первого подпункта",
          "content": [
            "Первый абзац подпункта. 4-5 предложений.",
            "Второй абзац. 4-5 предложений.",
            "Третий абзац. 4-5 предложений."
          ]
        }},
        {{
          "number": "1.2.",
          "title": "Название второго подпункта",
          "content": ["Абзац 1", "Абзац 2", "Абзац 3"]
        }},
        {{
          "number": "1.3.",
          "title": "Название третьего подпункта",
          "content": ["Абзац 1", "Абзац 2"]
        }},
        {{
          "number": "1.4.",
          "title": "Выводы по главе 1",
          "content": ["Краткие выводы по теоретической части."]
        }}
      ]
    }},
    {{
      "title": "Глава 2. Практическое исследование",
      "intro": "Вводный абзац ко второй главе.",
      "subsections": [
        {{
          "number": "2.1.",
          "title": "Методика исследования",
          "content": ["Описание методов...", "Описание процесса..."]
        }},
        {{
          "number": "2.2.",
          "title": "Результаты исследования",
          "content": ["Результаты...", "Анализ..."]
        }},
        {{
          "number": "2.3.",
          "title": "Анализ результатов",
          "content": ["Сравнение...", "Интерпретация..."]
        }},
        {{
          "number": "2.4.",
          "title": "Выводы по главе 2",
          "content": ["Краткие выводы по практической части."]
        }}
      ]
    }}
  ],
  "conclusion": [
    "Первый абзац заключения. Достигнута ли цель, подтвердилась ли гипотеза.",
    "Второй абзац. Практическая значимость работы."
  ],
  "references": [
    "Автор А.А. Название книги. — М.: Издательство, 2020. — 200 с.",
    "Автор Б.Б. Название статьи // Журнал. — 2021. — № 5. — С. 10-15.",
    "и так далее 10-15 источников"
  ]
}}

ВАЖНО:
- Выдай ТОЛЬКО JSON без дополнительного текста
- Каждый абзац должен быть 3-5 полноценных предложений
- Всего должно быть 15-20 страниц контента
- Пиши научным но понятным языком
'''

    if user_files:
        files_list = ', '.join(os.path.basename(f) for f in user_files)
        prompt += f"\n\nИспользуй информацию из файлов: {files_list}"

    return prompt


def build_presentation_prompt(topic: str, project_text: str) -> str:
    """Промпт для презентации"""
    # Пробуем извлечь структуру из JSON проекта
    try:
        project_data = json.loads(project_text) if '{' in project_text else {}
    except:
        project_data = {}

    return f'''Создай презентацию для защиты проекта: "{topic}"

Выдай ТОЛЬКО JSON массив слайдов:

[
  {{"title": "{topic}", "bullets": ["Индивидуальный проект", "Автор: [ФИО]", "Руководитель: [ФИО]"], "notes": "Здравствуйте, представляю вашему вниманию проект..."}},
  {{"title": "Актуальность", "bullets": ["Пункт 1", "Пункт 2", "Пункт 3"], "notes": "Актуальность темы обусловлена..."}},
  {{"title": "Цель и задачи", "bullets": ["Цель: ...", "Задача 1", "Задача 2", "Задача 3"], "notes": "Целью работы является..."}},
  {{"title": "Гипотеза", "bullets": ["Формулировка гипотезы"], "notes": "Мы предположили, что..."}},
  {{"title": "Методы исследования", "bullets": ["Метод 1", "Метод 2", "Метод 3"], "notes": "В работе использовались..."}},
  {{"title": "Теоретическая часть", "bullets": ["Основные понятия", "Ключевые факты"], "notes": "В теоретической части..."}},
  {{"title": "Практическая часть", "bullets": ["Что делали", "Как исследовали"], "notes": "Практическая часть включала..."}},
  {{"title": "Результаты", "bullets": ["Результат 1", "Результат 2", "Результат 3"], "notes": "В ходе работы получены..."}},
  {{"title": "Выводы", "bullets": ["Вывод 1", "Вывод 2", "Гипотеза подтверждена/опровергнута"], "notes": "Таким образом..."}},
  {{"title": "Спасибо за внимание!", "bullets": ["Готов ответить на вопросы"], "notes": "Спасибо за внимание, готов ответить на ваши вопросы."}}
]

Сделай 10-12 слайдов. Выдай ТОЛЬКО JSON массив.
'''
