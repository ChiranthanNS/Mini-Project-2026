from pathlib import Path
from modules.document_processor import DocumentProcessor
from modules.event_detector import EventDetector
from modules.event_extractor import EventExtractor
from modules.classifier import EventClassifier
from modules.keyword_manager import KeywordManager
from modules.pdf_generator import PDFNewsletterGenerator
from config import DEFAULT_REPORT_SETTINGS

temp = Path('temp/newsletter_output')
temp.mkdir(parents=True, exist_ok=True)

km = KeywordManager()
clf = EventClassifier(km)
proc = DocumentProcessor(temp)

ref_pdf = Path('Newsletter  Volume-4, Issue-1.pdf')
print('Processing reference PDF...')
doc_res = proc.process_file(ref_pdf)

segments = EventDetector.detect_events_from_document(doc_res)
print(f'Segments detected: {len(segments)}')

events = []
for seg in segments:
    ev = EventExtractor.extract_event_data(seg)
    ev = clf.classify_event(ev)
    events.append(ev)

print(f'Events extracted: {len(events)}')

out = temp / 'Newsletter_Output.pdf'
gen = PDFNewsletterGenerator(out)
gen.generate_pdf(
    events=events,
    categories=km.get_categories(),
    report_settings={
        **DEFAULT_REPORT_SETTINGS,
        'institution_name': 'Vidyavardhaka College of Engineering, Mysuru',
        'department_name': 'Department of CSE (AI & ML)',
        'report_title': 'Department Newsletter',
        'academic_year': '2025-2026',
        'reporting_period': 'July 2025 - March 2026',
    },
    temp_dir=temp,
    color_map=km.colors,
)

import pymupdf as fitz
doc = fitz.open(out)
print(f'✅ Newsletter generated: {out.name}')
print(f'   Pages: {len(doc)}')
print(f'   Images: {sum(len(p.get_images()) for p in doc)}')
print(f'   Location: {out}')
doc.close()
