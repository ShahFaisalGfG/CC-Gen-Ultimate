# consent_texts.py - what a person reads aloud to let their voice be used outside CC-Gen-Ultimate, in every
# spoken language
#
# A one-time code at the end shows that the sentence was read for this occasion and isn't an old
# recording. It is written in words: a row of digits is read in either direction in Arabic and Urdu, and
# as whole numbers elsewhere. Nought and one are left out, because they have too many names. The numbers of
# Hindi and Urdu are too short to be heard well one by one, so these two have other words.

from dataclasses import dataclass

# What a code is made of; each language has a word for every one of these.
CODE_DIGITS = "23456789"
CODE_LENGTH = 4


@dataclass(frozen=True)
class ConsentText:
    """The sentence of one language, with {code} where the code goes, and its words for CODE_DIGITS."""

    text: str
    words: tuple[str, ...]
    # Other ways speech recognition writes them.
    heard: tuple[tuple[str, str], ...] = ()
    between: str = ", "


CONSENT_TEXTS = {
    "ar": ConsentText(
        "أوافق على أن ينسخ هذا التطبيق صوتي وأن تُستخدم النسخة في برامج أخرى. الرمز الخاص بي هو {code}.",
        ("اثنان", "ثلاثة", "أربعة", "خمسة", "ستة", "سبعة", "ثمانية", "تسعة"),
        (("اثنين", "2"), ("إثنان", "2"), ("ثلاث", "3"), ("أربع", "4"), ("خمس", "5"), ("ست", "6"), ("سبع", "7"),
         ("ثمان", "8"), ("ثماني", "8"), ("تسع", "9")), "، "),
    "de": ConsentText(
        "Ich bin einverstanden, dass diese App meine Stimme nachbildet und dass die Kopie in anderen Programmen "
        "verwendet wird. Mein Code ist {code}.",
        ("zwei", "drei", "vier", "fünf", "sechs", "sieben", "acht", "neun"), (("zwo", "2"),)),
    "en": ConsentText(
        "I agree that this app may copy my voice, and that the copy may be used in other programs. My code is {code}.",
        ("two", "three", "four", "five", "six", "seven", "eight", "nine"),
        (("to", "2"), ("too", "2"), ("for", "4"), ("ate", "8"))),
    "es": ConsentText(
        "Acepto que esta aplicación copie mi voz y que la copia se use en otros programas. Mi código es {code}.",
        ("dos", "tres", "cuatro", "cinco", "seis", "siete", "ocho", "nueve")),
    "fr": ConsentText(
        "J'accepte que cette application copie ma voix et que la copie soit utilisée dans d'autres programmes. "
        "Mon code est {code}.",
        ("deux", "trois", "quatre", "cinq", "six", "sept", "huit", "neuf")),
    "hi": ConsentText(
        "मेरी सहमति है कि यह ऐप मेरी आवाज़ की नकल बनाए और वह दूसरे प्रोग्रामों में भी इस्तेमाल हो। मेरा कोड है {code}।",
        ("गुलाब", "दरवाज़ा", "बादल", "मछली", "समंदर", "किताब", "आसमान", "चाँदनी")),
    "ja": ConsentText(
        "このアプリが私の声を複製し、その複製をほかのプログラムでも使うことに同意します。私のコードは、{code}です。",
        ("二", "三", "四", "五", "六", "七", "八", "九"),
        (("に", "2"), ("さん", "3"), ("よん", "4"), ("ご", "5"), ("ろく", "6"), ("なな", "7"), ("しち", "7"),
         ("はち", "8"), ("きゅう", "9")), "、"),
    "ko": ConsentText(
        "이 앱이 제 목소리를 복제하고 그 복제본을 다른 프로그램에서도 사용하는 것에 동의합니다. 제 코드는 {code}입니다.",
        ("이", "삼", "사", "오", "육", "칠", "팔", "구"), (("륙", "6"),)),
    "pt": ConsentText(
        "Aceito que este aplicativo copie a minha voz e que a cópia seja usada em outros programas. Meu código é {code}.",
        ("dois", "três", "quatro", "cinco", "seis", "sete", "oito", "nove"), (("duas", "2"),)),
    "ru": ConsentText(
        "Разрешаю этому приложению копировать мой голос и использовать копию в других программах. Мой код: {code}.",
        ("два", "три", "четыре", "пять", "шесть", "семь", "восемь", "девять"), (("две", "2"),)),
    "tr": ConsentText(
        "Bu uygulamanın sesimi kopyalamasını ve kopyanın başka programlarda kullanılmasını kabul ediyorum. Kodum {code}.",
        ("iki", "üç", "dört", "beş", "altı", "yedi", "sekiz", "dokuz")),
    "ur": ConsentText(
        "میری اجازت ہے کہ یہ ایپ میری آواز کی نقل بنائے اور وہ دوسرے پروگراموں میں بھی استعمال ہو۔ میرا کوڈ ہے {code}۔",
        ("گلاب", "دروازہ", "بادل", "مچھلی", "سمندر", "کتاب", "آسمان", "چاندنی"), between="، "),
    "zh": ConsentText(
        "我同意这个应用复制我的声音，并在其他程序中使用这个复制的声音。我的代码是{code}。",
        ("二", "三", "四", "五", "六", "七", "八", "九"), (("两", "2"), ("兩", "2")), "，"),
}
# The same in Latin letters, for those who read a language that way.
ROMAN_CONSENT_TEXTS = {
    "ur": ConsentText(
        "Meri ijazat hai ke yeh app meri awaaz ki naqal banaye aur woh doosre programon mein bhi istemal ho. "
        "Mera code hai {code}.",
        ("gulab", "darwaza", "badal", "machhli", "samandar", "kitab", "aasman", "chandni")),
}
