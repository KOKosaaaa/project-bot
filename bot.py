"""
Project Bot - бот для создания проектов и презентаций
"""
import asyncio
import logging
import sys
import os
import json
import aiosqlite
from datetime import datetime

from aiogram import Bot, Dispatcher, Router, F
from aiogram.types import Message, CallbackQuery, FSInputFile, ContentType
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.types import (
    InlineKeyboardMarkup,
    InlineKeyboardButton,
    BotCommand,
)

from config import (
    BOT_TOKEN,
    GOSTS_DIR,
    UPLOADS_DIR,
    OUTPUT_DIR,
    DB_PATH,
    GOST_FILES,
)
from claude_client import call_claude, build_project_prompt, build_presentation_prompt
from document_generator import create_docx, create_pptx, parse_claude_response

# Logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(name)s: %(message)s',
    stream=sys.stdout,
)
logger = logging.getLogger(__name__)

router = Router()


# ===================== FSM States =====================

class ProjectStates(StatesGroup):
    waiting_topic = State()
    waiting_files = State()
    generating = State()
    ready_for_edits = State()
    waiting_edit = State()


# ===================== Database =====================

async def init_db():
    """Инициализация базы данных"""
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute('''
            CREATE TABLE IF NOT EXISTS projects (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                topic TEXT NOT NULL,
                files TEXT DEFAULT '[]',
                project_text TEXT,
                docx_path TEXT,
                pptx_path TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        await db.execute('''
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                first_name TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        await db.commit()
    logger.info('Database initialized')


async def save_user(user_id: int, username: str, first_name: str):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute('''
            INSERT OR REPLACE INTO users (user_id, username, first_name)
            VALUES (?, ?, ?)
        ''', (user_id, username, first_name))
        await db.commit()


async def create_project(user_id: int, topic: str) -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute('''
            INSERT INTO projects (user_id, topic)
            VALUES (?, ?)
        ''', (user_id, topic))
        await db.commit()
        return cursor.lastrowid


async def update_project(project_id: int, **kwargs):
    async with aiosqlite.connect(DB_PATH) as db:
        for key, value in kwargs.items():
            await db.execute(f'''
                UPDATE projects SET {key} = ?, updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
            ''', (value, project_id))
        await db.commit()


async def get_project(project_id: int) -> dict:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute('SELECT * FROM projects WHERE id = ?', (project_id,)) as cursor:
            row = await cursor.fetchone()
            return dict(row) if row else None




async def get_last_project_for_user(user_id: int) -> dict:
    """Получает последний проект пользователя"""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            'SELECT * FROM projects WHERE user_id = ? AND project_text IS NOT NULL ORDER BY id DESC LIMIT 1',
            (user_id,)
        ) as cursor:
            row = await cursor.fetchone()
            return dict(row) if row else None

# ===================== Keyboards =====================

def main_menu_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text='📝 Создать проект', callback_data='new_project')],
    ])


def files_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text='✅ Все файлы отправлены', callback_data='files_done')],
        [InlineKeyboardButton(text='⏭️ Пропустить (без файлов)', callback_data='files_skip')],
    ])


def project_ready_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text='📊 Сделать презентацию', callback_data='make_presentation')],
        [InlineKeyboardButton(text='✏️ Внести правки', callback_data='edit_project')],
        [InlineKeyboardButton(text='🔄 Начать заново', callback_data='new_project')],
    ])


def after_presentation_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text='✏️ Внести правки в проект', callback_data='edit_project')],
        [InlineKeyboardButton(text='🔄 Начать заново', callback_data='new_project')],
    ])


def cancel_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text='❌ Отмена', callback_data='cancel')],
    ])


# ===================== Handlers =====================

@router.message(Command('start'))
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()
    await save_user(
        message.from_user.id,
        message.from_user.username,
        message.from_user.first_name,
    )

    await message.answer(
        'Шалом! 👋\n\n'
        'В этом боте ты можешь сделать <b>проект</b> и <b>презентацию</b> к нему.\n\n'
        'Проект будет оформлен по ГОСТам и стандартам индивидуальных проектов.',
        reply_markup=main_menu_kb(),
    )


@router.callback_query(F.data == 'new_project')
async def cb_new_project(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await state.set_state(ProjectStates.waiting_topic)

    await callback.message.edit_text(
        '📝 <b>Создание проекта</b>\n\n'
        'Введите тему проекта:',
        reply_markup=cancel_kb(),
    )
    await callback.answer()


@router.message(ProjectStates.waiting_topic)
async def process_topic(message: Message, state: FSMContext):
    topic = message.text.strip()

    if len(topic) < 5:
        await message.answer('❌ Тема слишком короткая. Введите тему проекта:')
        return

    project_id = await create_project(message.from_user.id, topic)

    await state.update_data(topic=topic, project_id=project_id, files=[])
    await state.set_state(ProjectStates.waiting_files)

    await message.answer(
        f'📌 Тема: <b>{topic}</b>\n\n'
        'Теперь отправьте файлы с информацией для проекта.\n'
        'Можно отправить:\n'
        '• PDF документы\n'
        '• Текстовые файлы\n'
        '• Изображения\n\n'
        'Когда отправите все файлы - нажмите кнопку ниже.',
        reply_markup=files_kb(),
    )


@router.message(ProjectStates.waiting_files, F.content_type.in_({ContentType.DOCUMENT, ContentType.PHOTO}))
async def process_file(message: Message, state: FSMContext, bot: Bot):
    data = await state.get_data()
    files = data.get('files', [])

    user_dir = os.path.join(UPLOADS_DIR, str(message.from_user.id))
    os.makedirs(user_dir, exist_ok=True)

    if message.document:
        file_id = message.document.file_id
        file_name = message.document.file_name or f'file_{len(files)}'
    else:
        file_id = message.photo[-1].file_id
        file_name = f'photo_{len(files)}.jpg'

    file = await bot.get_file(file_id)
    file_path = os.path.join(user_dir, file_name)
    await bot.download_file(file.file_path, file_path)

    files.append(file_path)
    await state.update_data(files=files)

    await message.answer(
        f'✅ Файл <b>{file_name}</b> получен!\n'
        f'Всего файлов: {len(files)}\n\n'
        'Отправьте ещё файлы или нажмите кнопку.',
        reply_markup=files_kb(),
    )


@router.callback_query(F.data.in_({'files_done', 'files_skip'}))
async def cb_files_done(callback: CallbackQuery, state: FSMContext, bot: Bot):
    await state.set_state(ProjectStates.generating)

    data = await state.get_data()
    topic = data['topic']
    project_id = data['project_id']
    files = data.get('files', [])

    status_message = await callback.message.edit_text(
        f'🔄 <b>Генерация проекта...</b>\n\n'
        f'Тема: {topic}\n'
        f'Файлов: {len(files)}\n\n'
        'Это может занять несколько минут. Пожалуйста, подождите.',
    )
    await callback.answer()

    # Callback для уведомления об очереди
    async def queue_callback(position: int):
        try:
            await status_message.edit_text(
                f'⏳ <b>Вы в очереди</b>\n\n'
                f'Позиция: {position}\n'
                f'Тема: {topic}\n\n'
                'Пожалуйста, подождите...',
            )
        except Exception:
            pass

    try:
        prompt = build_project_prompt(topic, files)

        all_files = []
        for gost in GOST_FILES:
            if os.path.exists(gost):
                all_files.append(gost)
        all_files.extend(files)

        # Вызываем Claude с callback для очереди
        project_text = await call_claude(prompt, all_files, queue_callback)

        # Парсим JSON и создаём DOCX
        project_data = parse_claude_response(project_text)
        if not project_data:
            # Если JSON не распарсился, сохраняем как есть
            project_data = {'raw_text': project_text}
        docx_path = create_docx(project_data, topic, callback.from_user.id)

        # Сохраняем в БД
        await update_project(
            project_id,
            project_text=project_text,
            docx_path=docx_path,
        )

        # ВАЖНО: Сохраняем project_text в state для презентации
        await state.update_data(project_text=project_text, docx_path=docx_path)
        await state.set_state(ProjectStates.ready_for_edits)

        await callback.message.answer(
            f'✅ <b>Проект готов!</b>\n\n'
            f'Тема: {topic}',
        )

        await callback.message.answer_document(
            FSInputFile(docx_path),
            caption='📄 Ваш проект в формате DOCX',
            reply_markup=project_ready_kb(),
        )

    except Exception as e:
        logger.error(f'Project generation failed: {e}')
        await callback.message.answer(
            f'❌ <b>Ошибка генерации</b>\n\n'
            f'{str(e)}\n\n'
            'Попробуйте ещё раз.',
            reply_markup=main_menu_kb(),
        )
        await state.clear()


@router.callback_query(F.data == 'make_presentation')
async def cb_make_presentation(callback: CallbackQuery, state: FSMContext, bot: Bot):
    data = await state.get_data()
    topic = data.get('topic')
    project_text = data.get('project_text')
    project_id = data.get('project_id')

    # Если нет project_text в state, пробуем загрузить из БД
    if not project_text:
        # Сначала по project_id
        if project_id:
            project = await get_project(project_id)
        else:
            # Иначе последний проект пользователя
            project = await get_last_project_for_user(callback.from_user.id)
        
        if project:
            project_text = project.get('project_text')
            topic = project.get('topic') or topic
            project_id = project.get('id')
            await state.update_data(project_text=project_text, topic=topic, project_id=project_id)

    if not project_text:
        await callback.answer('❌ Сначала создайте проект', show_alert=True)
        return

    status_message = await callback.message.edit_text(
        '🔄 <b>Генерация презентации...</b>\n\n'
        'Это может занять пару минут.',
    )
    await callback.answer()

    async def queue_callback(position: int):
        try:
            await status_message.edit_text(
                f'⏳ <b>Вы в очереди</b>\n\n'
                f'Позиция: {position}\n\n'
                'Генерация презентации...',
            )
        except Exception:
            pass

    try:
        prompt = build_presentation_prompt(topic, project_text)
        slides_json = await call_claude(prompt, [], queue_callback)
        pptx_path = create_pptx(slides_json, topic, callback.from_user.id)

        if project_id:
            await update_project(project_id, pptx_path=pptx_path)
        await state.update_data(pptx_path=pptx_path)

        await callback.message.answer(
            '✅ <b>Презентация готова!</b>',
        )

        await callback.message.answer_document(
            FSInputFile(pptx_path),
            caption='📊 Ваша презентация в формате PPTX',
            reply_markup=after_presentation_kb(),
        )

    except Exception as e:
        logger.error(f'Presentation generation failed: {e}')
        await callback.message.answer(
            f'❌ <b>Ошибка генерации презентации</b>\n\n'
            f'{str(e)}',
            reply_markup=project_ready_kb(),
        )


@router.callback_query(F.data == 'edit_project')
async def cb_edit_project(callback: CallbackQuery, state: FSMContext):
    await state.set_state(ProjectStates.waiting_edit)

    await callback.message.edit_text(
        '✏️ <b>Правки к проекту</b>\n\n'
        'Опишите, что нужно изменить в проекте:',
        reply_markup=cancel_kb(),
    )
    await callback.answer()


@router.message(ProjectStates.waiting_edit)
async def process_edit(message: Message, state: FSMContext, bot: Bot):
    edit_request = message.text.strip()
    data = await state.get_data()
    topic = data.get('topic')
    project_text = data.get('project_text')
    project_id = data.get('project_id')

    # Загружаем из БД если нет в state
    if not project_text and project_id:
        project = await get_project(project_id)
        if project:
            project_text = project.get('project_text')
            topic = project.get('topic') or topic

    if not project_text:
        await message.answer(
            '❌ Проект не найден. Создайте новый.',
            reply_markup=main_menu_kb(),
        )
        await state.clear()
        return

    await message.answer('🔄 <b>Применяю правки...</b>')

    try:
        prompt = f'''
Вот текст проекта по теме "{topic}":

{project_text}

ПРАВКИ ОТ ПОЛЬЗОВАТЕЛЯ:
{edit_request}

Внеси указанные правки и выдай ПОЛНЫЙ исправленный текст проекта.
НЕ используй **звёздочки** для выделения.
'''

        updated_text = await call_claude(prompt, [])
        docx_path = create_docx(updated_text, topic, message.from_user.id)

        if project_id:
            await update_project(
                project_id,
                project_text=updated_text,
                docx_path=docx_path,
            )

        await state.update_data(project_text=updated_text, docx_path=docx_path)
        await state.set_state(ProjectStates.ready_for_edits)

        await message.answer('✅ <b>Правки внесены!</b>')

        await message.answer_document(
            FSInputFile(docx_path),
            caption='📄 Обновлённый проект',
            reply_markup=project_ready_kb(),
        )

    except Exception as e:
        logger.error(f'Edit failed: {e}')
        await message.answer(
            f'❌ <b>Ошибка при внесении правок</b>\n\n{str(e)}',
            reply_markup=project_ready_kb(),
        )
        await state.set_state(ProjectStates.ready_for_edits)


@router.callback_query(F.data == 'cancel')
async def cb_cancel(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.edit_text(
        'Действие отменено.\n\n'
        'Выберите действие:',
        reply_markup=main_menu_kb(),
    )
    await callback.answer()


# ===================== Main =====================

async def on_startup():
    await init_db()
    logger.info('✅ Bot started')


async def on_shutdown():
    logger.info('🔴 Bot stopped')


async def main():
    bot = Bot(
        token=BOT_TOKEN,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher()

    dp.include_router(router)
    dp.startup.register(on_startup)
    dp.shutdown.register(on_shutdown)

    await bot.set_my_commands([
        BotCommand(command='start', description='Главное меню'),
    ])

    logger.info('Starting bot polling...')
    await dp.start_polling(bot)


if __name__ == '__main__':
    asyncio.run(main())
