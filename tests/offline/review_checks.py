"""Dependency-light checks: run from source using python tests/offline/review_checks.py."""
import sys
from pathlib import Path
from types import SimpleNamespace
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from mks.language import detect, resolve_language, answer_language_ok
SAMPLES = {"he": "איך נרשמים לקופת חולים?", "en": "How do I register for health insurance?",
           "fr": "Comment je m'inscris à la caisse de santé ?", "es": "¿Cómo me inscribo en la caja de salud?",
           "ru": "Как зарегистрироваться в больничной кассе?", "am": "በጤና ፈንድ እንዴት እመዘገባለሁ?"}
for lang, text in SAMPLES.items():
    assert detect(text) == lang, (lang, detect(text))
assert resolve_language('Bonjour, quels sont mes droits?', 'he') == 'fr'
assert resolve_language('Bonjour, quels sont mes droits?', 'he', locked=True) == 'he'
assert not answer_language_ok('Where can I get help with housing?', 'he')
print('Offline regression checks passed.')
