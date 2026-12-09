"""Dates, amounts, percentages, areas and times as the voice says them in en / fr / es / ru / am (owner 2026-12-09)."""
import pytest

from mks.speech.text import speakable


@pytest.mark.parametrize("lang, written, spoken", [
    ("en", "from 01.03.2024", "from March first, two thousand twenty four"),
    ("en", "up to 1,988,090 ₪", "up to one million nine hundred eighty eight thousand ninety shekels"),
    ("en", "2,145.50 NIS", "two thousand one hundred forty five shekels and fifty agorot"),
    ("en", "an 81% discount for 100 m²", "an eighty one percent discount for one hundred square metres"),
    ("en", "pay 0.5%", "pay half a percent"),
    ("en", "8:30-13:00", "eight thirty to one p.m."),
    ("en", "phone 09-9678142", "phone zero nine nine six seven eight one four two"),
    ("fr", "avant le 1.1.2025", "avant le premier janvier deux mille vingt-cinq"),
    ("fr", "jusqu'à 1 988 090 ₪", "jusqu'à un million neuf cent quatre-vingt-huit mille quatre-vingt-dix shekels"),
    ("fr", "0,5 %", "un demi pour cent"),
    ("fr", "de 8h30 à 13h00", "de huit heures trente à treize heures"),
    ("es", "entre el 10.01.2027 y el 30.01.2027",
     "entre el diez de enero de dos mil veintisiete y el treinta de enero de dos mil veintisiete"),
    ("es", "hasta 1.988.090 ₪", "hasta un millón novecientos ochenta y ocho mil noventa séqueles"),
    ("es", "del 81 %", "del ochenta y uno por ciento"),
    ("es", "de 8:30 a 13:00", "de las ocho y media a las trece"),
    ("ru", "С 01.03.2024 по 15.1.2028", "С первого марта две тысячи двадцать четвёртого года по пятнадцатое января "
                                       "две тысячи двадцать восьмого года"),
    ("ru", "Заявка на 2026 год", "Заявка на две тысячи двадцать шестой год"),
    ("ru", "2 145,50 ₪", "две тысячи сто сорок пять шекелей пятьдесят агорот"),
    ("ru", "скидка 81%", "скидка восемьдесят один процент"),
    ("ru", "приём 8:30-13:00", "приём с восьми тридцати до тринадцати"),
    ("am", "ከ15.1.2028", "ከጃንዋሪ አስራ አምስት ቀን ሁለት ሺህ ሃያ ስምንት"),
    ("am", "81%", "ሰማንያ አንድ በመቶ"),
])
def test_numbers(lang, written, spoken):
    assert speakable(written, lang) == spoken
