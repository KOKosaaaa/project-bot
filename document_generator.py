"""
Генератор документов DOCX и PPTX
Заполняет готовый шаблон данными от Claude
"""
import os
import json
import re
import logging
from datetime import datetime
from copy import deepcopy
from docx import Document
from docx.shared import Pt, Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.oxml.ns import qn
from pptx import Presentation
from pptx.util import Inches as PptxInches

from config import OUTPUT_DIR, BASE_DIR

logger = logging.getLogger(__name__)

TEMPLATE_PATH = os.path.join(BASE_DIR, 'template.docx')


def setup_paragraph_format(paragraph, first_line_indent=True):
    """Настраивает форматирование параграфа"""
    pf = paragraph.paragraph_format
    pf.line_spacing_rule = WD_LINE_SPACING.ONE_POINT_FIVE
    if first_line_indent:
        pf.first_line_indent = Cm(1.25)
    pf.space_after = Pt(0)
    pf.space_before = Pt(0)


def add_run_with_font(paragraph, text, bold=False):
    """Добавляет текст с правильным шрифтом"""
    run = paragraph.add_run(text)
    run.font.name = 'Times New Roman'
    run.font.size = Pt(14)
    run.bold = bold
    run._element.rPr.rFonts.set(qn('w:eastAsia'), 'Times New Roman')
    return run


def create_docx(project_data: dict, topic: str, user_id: int) -> str:
    """
    Создаёт DOCX документ из структурированных данных.

    project_data должен содержать:
    - title_page: данные титульного листа
    - introduction: введение (актуальность, цель, задачи, гипотеза)
    - chapters: список глав с подпунктами
    - conclusion: заключение
    - references: список литературы
    """
    doc = Document()

    # Настраиваем стили
    style = doc.styles['Normal']
    style.font.name = 'Times New Roman'
    style.font.size = Pt(14)
    style._element.rPr.rFonts.set(qn('w:eastAsia'), 'Times New Roman')

    pf = style.paragraph_format
    pf.line_spacing_rule = WD_LINE_SPACING.ONE_POINT_FIVE
    pf.first_line_indent = Cm(1.25)

    # Заголовки
    for i in range(1, 4):
        h = doc.styles[f'Heading {i}']
        h.font.name = 'Times New Roman'
        h.font.bold = True
        h.font.color.rgb = None
        h._element.rPr.rFonts.set(qn('w:eastAsia'), 'Times New Roman')
        if i == 1:
            h.font.size = Pt(16)
            h.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
        else:
            h.font.size = Pt(14)
        h.paragraph_format.space_before = Pt(12)
        h.paragraph_format.space_after = Pt(6)

    # Поля страницы
    for section in doc.sections:
        section.top_margin = Cm(2)
        section.bottom_margin = Cm(2)
        section.left_margin = Cm(3)
        section.right_margin = Cm(1.5)

    # === ТИТУЛЬНЫЙ ЛИСТ ===
    title_data = project_data.get('title_page', {})

    # Название учреждения
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    add_run_with_font(p, title_data.get('institution', '[Название образовательного учреждения]'))

    # Пустые строки
    for _ in range(5):
        doc.add_paragraph()

    # ИНДИВИДУАЛЬНЫЙ ПРОЕКТ
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    add_run_with_font(p, 'ИНДИВИДУАЛЬНЫЙ ИТОГОВЫЙ ПРОЕКТ', bold=True)

    doc.add_paragraph()

    # Тема
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    add_run_with_font(p, topic, bold=True)

    # Предметная область
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    add_run_with_font(p, f"Предметная область: {title_data.get('subject', '[предмет]')}")

    # Пустые строки
    for _ in range(5):
        doc.add_paragraph()

    # Автор (справа)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    add_run_with_font(p, 'Автор проекта:')

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    add_run_with_font(p, title_data.get('author', '[ФИО ученика]'))

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    add_run_with_font(p, title_data.get('class', '[класс]'))

    doc.add_paragraph()

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    add_run_with_font(p, 'Руководитель проекта:')

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    add_run_with_font(p, title_data.get('supervisor', '[ФИО руководителя]'))

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    add_run_with_font(p, title_data.get('supervisor_position', '[должность]'))

    # Город и год внизу
    for _ in range(5):
        doc.add_paragraph()

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    add_run_with_font(p, title_data.get('city', '[Город]'))

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    add_run_with_font(p, title_data.get('year', '2025'))

    # Разрыв страницы
    doc.add_page_break()

    # === ОГЛАВЛЕНИЕ ===
    doc.add_heading('Оглавление', level=1)

    toc_items = ['Введение']
    for ch in project_data.get('chapters', []):
        toc_items.append(ch.get('title', 'Глава'))
        for sub in ch.get('subsections', []):
            toc_items.append(f"    {sub.get('number', '')} {sub.get('title', '')}")
    toc_items.append('Заключение')
    toc_items.append('Список литературы')

    for item in toc_items:
        p = doc.add_paragraph(item)
        setup_paragraph_format(p, first_line_indent=False)

    doc.add_page_break()

    # === ВВЕДЕНИЕ ===
    doc.add_heading('Введение', level=1)

    intro = project_data.get('introduction', {})

    # Актуальность
    doc.add_heading('Актуальность проблемы', level=2)
    for para in intro.get('relevance', ['[Актуальность темы]']):
        p = doc.add_paragraph(para)
        setup_paragraph_format(p)

    # Цель
    doc.add_heading('Цель исследования', level=2)
    p = doc.add_paragraph(intro.get('goal', '[Цель исследования]'))
    setup_paragraph_format(p)

    # Задачи
    doc.add_heading('Задачи проекта', level=2)
    for i, task in enumerate(intro.get('tasks', ['[Задача 1]']), 1):
        p = doc.add_paragraph(f'{i}. {task}')
        setup_paragraph_format(p, first_line_indent=False)

    # Гипотеза
    doc.add_heading('Гипотеза исследования', level=2)
    p = doc.add_paragraph(intro.get('hypothesis', '[Гипотеза]'))
    setup_paragraph_format(p)

    doc.add_page_break()

    # === ГЛАВЫ ===
    for chapter in project_data.get('chapters', []):
        doc.add_heading(chapter.get('title', 'Глава'), level=1)

        # Вводный текст главы
        if chapter.get('intro'):
            p = doc.add_paragraph(chapter['intro'])
            setup_paragraph_format(p)

        # Подпункты
        for sub in chapter.get('subsections', []):
            sub_title = f"{sub.get('number', '')} {sub.get('title', '')}"
            doc.add_heading(sub_title.strip(), level=2)

            for para in sub.get('content', ['[Содержание подпункта]']):
                p = doc.add_paragraph(para)
                setup_paragraph_format(p)

        doc.add_page_break()

    # === ЗАКЛЮЧЕНИЕ ===
    doc.add_heading('Заключение', level=1)
    for para in project_data.get('conclusion', ['[Заключение]']):
        p = doc.add_paragraph(para)
        setup_paragraph_format(p)

    doc.add_page_break()

    # === СПИСОК ЛИТЕРАТУРЫ ===
    doc.add_heading('Список литературы', level=1)
    for i, ref in enumerate(project_data.get('references', ['[Источник]']), 1):
        p = doc.add_paragraph(f'{i}. {ref}')
        setup_paragraph_format(p, first_line_indent=False)

    # Сохраняем
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    safe_topic = re.sub(r'[^\w\s-]', '', topic)[:30]
    filename = f'project_{user_id}_{safe_topic}_{timestamp}.docx'
    filepath = os.path.join(OUTPUT_DIR, filename)

    doc.save(filepath)
    logger.info(f'Created DOCX: {filepath}')

    return filepath


def parse_claude_response(response: str) -> dict:
    """Парсит ответ Claude и извлекает JSON"""
    try:
        # Ищем JSON в ответе
        match = re.search(r'\{[\s\S]*\}', response)
        if match:
            return json.loads(match.group())
    except json.JSONDecodeError:
        pass

    # Если JSON не найден, возвращаем пустую структуру
    logger.warning('Could not parse JSON from Claude response')
    return {}


def create_pptx(slides_data, topic: str, user_id: int) -> str:
    """Создаёт PPTX презентацию"""
    if isinstance(slides_data, str):
        try:
            match = re.search(r'\[.*\]', slides_data, re.DOTALL)
            if match:
                slides = json.loads(match.group())
            else:
                slides = []
        except:
            slides = []
    else:
        slides = slides_data if isinstance(slides_data, list) else []

    if not slides:
        slides = [
            {'title': topic, 'bullets': ['Индивидуальный проект'], 'notes': ''},
            {'title': 'Ошибка', 'bullets': ['Не удалось создать презентацию'], 'notes': ''}
        ]

    prs = Presentation()
    prs.slide_width = PptxInches(13.333)
    prs.slide_height = PptxInches(7.5)

    for i, slide_data in enumerate(slides):
        if i == 0:
            slide = prs.slides.add_slide(prs.slide_layouts[0])
            slide.shapes.title.text = slide_data.get('title', topic)
            if len(slide.placeholders) > 1:
                slide.placeholders[1].text = 'Индивидуальный проект'
        else:
            slide = prs.slides.add_slide(prs.slide_layouts[1])
            slide.shapes.title.text = slide_data.get('title', f'Слайд {i+1}')

            bullets = slide_data.get('bullets', [])
            if bullets and len(slide.placeholders) > 1:
                tf = slide.placeholders[1].text_frame
                tf.clear()
                for j, b in enumerate(bullets):
                    if j == 0:
                        tf.paragraphs[0].text = str(b)
                    else:
                        p = tf.add_paragraph()
                        p.text = str(b)

        if slide_data.get('notes'):
            slide.notes_slide.notes_text_frame.text = str(slide_data['notes'])

    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    safe_topic = re.sub(r'[^\w\s-]', '', topic)[:30]
    filename = f'presentation_{user_id}_{safe_topic}_{timestamp}.pptx'
    filepath = os.path.join(OUTPUT_DIR, filename)

    prs.save(filepath)
    logger.info(f'Created PPTX: {filepath}')

    return filepath
