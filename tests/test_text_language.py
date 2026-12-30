# test_text_language.py - telling a text's language, and the encoding of an old subtitle file

import pytest

from ccgen.core.subtitle_parser import parse_subtitle, subtitle_language
from ccgen.core.text_language import decode_text, guess_language

_TEXTS = {
    "en": "I don't know where he is, but we have to find him before they do.",
    "es": "No sé dónde está, pero lo tenemos que encontrar antes que los otros y por eso no hay tiempo.",
    "fr": "Je ne sais pas où il est, mais nous devons le trouver avant les autres dans la ville.",
    "de": "Ich weiß nicht, wo er ist, aber wir müssen ihn finden, und das ist nicht für die anderen.",
    "pt": "Não sei onde ele está, mas não é uma coisa que você tem de fazer com os outros.",
    "tr": "Onun nerede olduğunu bilmiyorum ama bu gece onu bulmak için bir yol var.",
    "ru": "Я не знаю, где он, но мы должны найти его раньше, чем они это сделают, и ты знаешь это.",
    "ar": "لا أعرف أين هو، لكن علينا أن نجده قبل أن يفعل الآخرون ذلك في هذه المدينة.",
    "ur": "مجھے نہیں معلوم کہ وہ کہاں ہے لیکن ہمیں اسے دوسروں سے پہلے ڈھونڈنا ہو گا۔",
    "hi": "मुझे नहीं पता कि वह कहाँ है लेकिन हमें उसे दूसरों से पहले ढूँढना है।",
    "ja": "彼がどこにいるのかわからないけど、ほかの人より先に見つけないといけない。",
    "ko": "그가 어디에 있는지 모르지만 다른 사람들보다 먼저 찾아야 합니다.",
    "zh": "我不知道他在哪里，但是我们必须在别人之前找到他，所以现在就要走了。",
}


@pytest.mark.parametrize("language", _TEXTS)
def test_every_language_of_the_app_is_told(language):
    assert guess_language(_TEXTS[language]) == language


@pytest.mark.parametrize("text", [
    "Ciao, come stai? Non lo so, ma questa sera andiamo al cinema con gli amici della scuola.",  # Italian
    "Mujhe nahi pata ke woh kahan hai lekin hum ko usse pehle mil na hai.",  # Roman Urdu
    "من نمی‌دانم، اما امشب با دوستان مدرسه به سینما می‌رویم.",  # Persian
    "Я не знаю, але сьогодні ввечері ми йдемо в кіно з друзями зі школи.",  # Ukrainian
    "Okay. No!", "", "12:30",
])
def test_a_doubtful_text_is_left_to_the_user(text):
    assert guess_language(text) == ""


def test_a_turkish_name_does_not_make_a_text_turkish():
    text = _TEXTS["en"] + " Erdoğan said that this is the way it was for all of them."
    assert guess_language(text) == "en"


@pytest.mark.parametrize("language, encoding", [
    ("fr", "cp1252"), ("tr", "cp1254"), ("ar", "cp1256"), ("ru", "cp1251"), ("ja", "shift_jis"), ("ja", "euc_jp"),
    ("ko", "cp949"), ("zh", "gb18030"), ("ur", "utf-16"), ("ur", "utf-8-sig"),
])
def test_older_encodings_are_read(language, encoding):
    text = "1\n00:00:01,000 --> 00:00:04,000\n" + _TEXTS[language]
    assert decode_text(text.encode(encoding)) == text


def test_bytes_that_are_no_text_say_so():
    with pytest.raises(ValueError, match="Save it as UTF-8"):
        decode_text(bytes(range(1, 256)))


def test_an_old_file_is_parsed_and_its_language_told(tmp_path):
    path = tmp_path / "movie.srt"
    path.write_bytes(("1\r\n00:00:01,000 --> 00:00:04,000\r\n" + _TEXTS["ar"] + "\r\n").encode("cp1256"))
    assert [cue["text"] for cue in parse_subtitle(str(path))] == [_TEXTS["ar"]]
    assert subtitle_language(str(path)) == "ar"
    assert subtitle_language(str(tmp_path / "movie_en.srt")) == "en"  # its name is enough
    assert subtitle_language(str(tmp_path / "gone.srt")) == ""
