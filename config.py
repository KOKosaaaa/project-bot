"""
Configuration for Project Bot
"""
import os
from dotenv import load_dotenv

load_dotenv()

# Telegram Bot Token (get from @BotFather)
BOT_TOKEN = os.getenv('BOT_TOKEN', '')

# Paths
BASE_DIR = os.getenv('BASE_DIR', '/opt/project-bot')
GOSTS_DIR = f'{BASE_DIR}/gosts'
OUTPUT_DIR = f'{BASE_DIR}/output'
UPLOADS_DIR = f'{BASE_DIR}/uploads'
DATA_DIR = f'{BASE_DIR}/data'
DB_PATH = f'{DATA_DIR}/bot.db'

# Claude Code CLI
CLAUDE_PATH = os.getenv('CLAUDE_PATH', '/usr/bin/claude')
CLAUDE_TIMEOUT = int(os.getenv('CLAUDE_TIMEOUT', 600))  # 10 minutes

# GOST files (reference documents)
GOST_FILES = [
    f'{GOSTS_DIR}/gost_project.pdf',
    f'{GOSTS_DIR}/gost_research.pdf',
]
