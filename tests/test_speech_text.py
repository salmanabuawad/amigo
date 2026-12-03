"""What the Hebrew voice says: dates, ranges, percentages, decimals and abbreviations in words."""
import pytest

from mks.speech.text import speakable


@pytest.mark.parametrize("text,said", [
    ("עד 31/10/2026", "עד שלושים ואחת באוקטובר אלפיים עשרים ושש"),
    ("הנחה של 81% עד 100 מ\"ר", "הנחה של שמונים ואחת אחוז עד מאה מטר רבוע"),
    ("בסך 1,500 ש״ח", "בסך אלף וחמש מאות שקלים"),
    ("זכאי ל-63%", "זכאי לשישים ושלוש אחוז"),
    ("בין 7-30 חודשים", "בין שבע עד שלושים חודשים"),
    ("שיעור של 2.5", "שיעור של שתיים נקודה חמש"),
    ("יש להביא ת״ז", "יש להביא תעודת זהות"),
    ("התקשרו ל-09-8603106", "התקשרו לאפס תשע שמונה שש אפס שלוש אחת אפס שש"),
    ("הנחה לעולה חדש", "הנחה לעוֹלֶה חדש"),
    ("כעולה חדש בנתניה", "כעוֹלֶה חדש בנתניה"),
    ("עולה חדשה זכאית", "עוֹלָה חדשה זכאית"),
    ("עולים חדשים", "עולים חדשים"),
    ("בחרתם בעיר שלנו כבית החדש שלכם.", "בחרתם בעיר שלנו כְּבַיִת החדש שלכם."),
    ("להרגיש בבית.", "להרגיש בַּבַּיִת."),
    ("רישום לבית ספר", "רישום לבית ספר"),
])
def test_hebrew_speech(text, said):
    assert speakable(text, "he") == said


def test_hebrew_rules_only_for_hebrew():
    said = speakable("Up to 81% until 31/10/2026", "en")
    assert "אחוז" not in said and "באוקטובר" not in said


def test_sentence_audio_is_kept_per_voice(tmp_path, monkeypatch):
    """A sentence is synthesized once and kept on disk under its voice; a change of voice synthesizes it anew."""
    from mks.api.routers import public as P
    from mks.config import get_settings

    calls = []

    class FakeSpeech:
        SpeechError = RuntimeError
        sig = "elevenlabs|voice-A"

        @staticmethod
        def voice_signature(lang):
            return FakeSpeech.sig

        @staticmethod
        def synthesize(text, lang):
            calls.append(text)
            return b"OGG:" + text.encode(), "audio/ogg"

        @staticmethod
        def last_engine():
            return "elevenlabs"

    monkeypatch.setattr(P, "_speech", lambda: FakeSpeech)
    monkeypatch.setattr(get_settings(), "storage_dir", tmp_path)
    P._audio_cache.clear()
    assert P._synth("שלום לכם", "he")[0] == "OGG:שלום לכם".encode()
    P._audio_cache.clear()                       # a restart: memory gone, the disk copy stays
    assert P._synth("שלום לכם", "he")[0] == "OGG:שלום לכם".encode()
    assert calls == ["שלום לכם"]
    FakeSpeech.sig = "elevenlabs|voice-B"        # another voice: synthesized again
    P._audio_cache.clear()
    P._synth("שלום לכם", "he")
    assert calls == ["שלום לכם", "שלום לכם"]


def test_claim_source_written_as_a_list_is_accepted():
    from types import SimpleNamespace

    from mks.evidence import _claim_ok
    src = "The absorption basket is financial assistance provided monthly as living expenses for the first six months."
    hit = SimpleNamespace(text=src, url="https://www.gov.il/en/pages/new-olim-rights-guide", open_conflicts=[], pending=False,
                          curated_record=False)
    claim = {"text": "The absorption basket is monthly financial assistance for the first six months.", "source": [1],
             "quote": "The absorption basket is financial assistance provided monthly as living expenses"}
    assert _claim_ok(claim, [hit], lambda t, q: True)["source"] == 1


def test_clarification_phrased_as_a_request_is_kept():
    from mks.evidence import parse_answer
    raw = '{"status": "clarify", "question": "Для получения информации о скидке на арнону, пожалуйста, уточните, на какую категорию вы подпадаете (новый репатриант, пенсионер, инвалид)?"}'
    out = parse_answer(raw, [], lambda t, q: True)
    assert out and out["status"] == "clarify" and out["question"].startswith("Для получения")
    assert parse_answer('{"status": "missing", "claims": [], "question": "missing"}', [], lambda t, q: True)["question"] == ""


def test_clarification_that_is_not_a_question_is_dropped():
    from mks.evidence import parse_answer
    raw = '{"status": "clarify", "question": "የእርስዎ ጥያቄ ስለ ነፃ የዕብራይስጥ ትምህርት ነው፣ ነገር ግን መረጃ የለኝም"}'
    assert parse_answer(raw, [], lambda t, q: True) is None


def test_a_quoted_sentence_start_expands_to_the_whole_sentence():
    from mks.evidence import expand_quote
    src = "מבוא קצר. עולים זכאים להנחה של 81% עד 100 מ״ר במשך שנה אחת. משפט אחר."
    assert expand_quote("עולים זכאים להנחה של 81%", src) == "עולים זכאים להנחה של 81% עד 100 מ״ר במשך שנה אחת."
    assert expand_quote("משהו שלא מופיע במקור כלל", src) == "משהו שלא מופיע במקור כלל"
