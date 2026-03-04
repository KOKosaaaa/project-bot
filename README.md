# Project Bot

Telegram бот для создания школьных индивидуальных проектов и презентаций с использованием Claude Code CLI.

## Функционал

- Создание индивидуальных проектов по заданной теме
- Генерация DOCX документов с правильным форматированием
- Создание презентаций PPTX для защиты
- Внесение правок в готовые проекты
- Поддержка загрузки файлов с материалами

## Требования

- Python 3.10+
- Claude Code CLI (установленный и авторизованный)
- Telegram Bot Token

## Установка

```bash
# Клонировать репозиторий
git clone https://github.com/yourusername/project-bot.git
cd project-bot

# Создать виртуальное окружение
python -m venv venv
source venv/bin/activate  # Linux/Mac
# или
venv\Scripts\activate  # Windows

# Установить зависимости
pip install -r requirements.txt

# Создать .env файл
cp .env.example .env
# Отредактировать .env и добавить BOT_TOKEN

# Создать необходимые директории
mkdir -p data output uploads gosts
```

## Запуск

```bash
python bot.py
```

## Структура проекта

```
project-bot/
├── bot.py                 # Основной бот (aiogram 3.x)
├── claude_client.py       # Клиент для Claude Code CLI
├── document_generator.py  # Генератор DOCX и PPTX
├── config.py              # Конфигурация
├── requirements.txt       # Зависимости
├── .env.example           # Пример конфигурации
├── data/                  # База данных SQLite
├── output/                # Сгенерированные документы
├── uploads/               # Загруженные файлы пользователей
└── gosts/                 # ГОСТ документы (PDF)
```

## Использование

1. Запустите бота командой `/start`
2. Нажмите "Создать проект"
3. Введите тему проекта
4. Отправьте файлы с материалами (опционально)
5. Дождитесь генерации
6. Получите DOCX файл
7. Создайте презентацию при необходимости

## Лицензия

MIT
