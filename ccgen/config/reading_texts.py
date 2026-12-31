# reading_texts.py - what a person reads aloud to have their voice cloned, and what voices say to be
# heard, in every spoken language
#
# Written for this app, so they carry no licence. Together the sentences of a language hold its
# sounds, in a statement, a question, and a lively line, so a clone gets melody as well as sound.
# The first QUICK_COUNT are enough for a voice; all of them make the best one. There are no digits
# and no names: both are heard back in several spellings. Each takes about five seconds to read.

from dataclasses import dataclass

QUICK_COUNT = 3


@dataclass(frozen=True)
class ReadingText:
    """One sentence to read; `roman` is the same in Latin letters where people also read those."""

    text: str
    roman: str = ""


_ENGLISH = (
    "The morning train was late again, so I walked along the river instead.",
    "Did you remember to close the blue window before you left the house?",
    "What a wonderful surprise, I never thought you would join us tonight!",
    "My younger brother fixes old radios and sells them at the village market.",
    "We usually measure the flour twice, because good bread needs patience.",
    "Could you show me which of these narrow paths goes up to the castle?",
    "Rain is expected on Thursday, but the weekend should be warm and dry.",
    "She laughed quietly, shook her head, and poured another cup of ginger tea.",
    "Just imagine, the whole garden was full of yellow birds this morning!",
    "Thank you for listening, I hope my voice was clear from start to end.",
)
_GERMAN = (
    "Der Zug kam heute Morgen wieder zu spät, also ging ich zu Fuß am Fluss entlang.",
    "Hast du daran gedacht, das blaue Fenster zu schließen, bevor du gegangen bist?",
    "Was für eine schöne Überraschung, damit hätte ich heute Abend nie gerechnet!",
    "Mein jüngerer Bruder repariert alte Radios und verkauft sie auf dem Markt.",
    "Wir wiegen das Mehl immer zweimal, denn gutes Brot braucht Geduld.",
    "Können Sie mir zeigen, welcher dieser schmalen Wege hinauf zur Burg führt?",
    "Am Donnerstag soll es regnen, aber das Wochenende wird warm und trocken.",
    "Sie lachte leise, schüttelte den Kopf und goss noch eine Tasse Tee ein.",
    "Stell dir vor, der ganze Garten war heute früh voller gelber Vögel!",
    "Danke fürs Zuhören, ich hoffe, meine Stimme war von Anfang bis Ende deutlich.",
)
_SPANISH = (
    "El tren de la mañana llegó tarde otra vez, así que caminé junto al río.",
    "¿Te acordaste de cerrar la ventana azul antes de salir de casa?",
    "¡Qué sorpresa tan maravillosa, nunca pensé que vendrías esta noche!",
    "Mi hermano pequeño arregla radios viejas y las vende en el mercado del pueblo.",
    "Siempre pesamos la harina dos veces, porque el buen pan exige paciencia.",
    "¿Me puede enseñar cuál de estos caminos estrechos sube hasta el castillo?",
    "El jueves va a llover, pero el fin de semana será cálido y seco.",
    "Ella se rio en voz baja, movió la cabeza y sirvió otra taza de té de jengibre.",
    "¡Imagínate, todo el jardín estaba lleno de pájaros amarillos esta mañana!",
    "Gracias por escuchar, espero que mi voz haya sonado clara de principio a fin.",
)
_FRENCH = (
    "Le train du matin était encore en retard, alors j'ai marché le long du fleuve.",
    "As-tu pensé à fermer la fenêtre bleue avant de quitter la maison ?",
    "Quelle merveilleuse surprise, je n'aurais jamais cru te voir ici ce soir !",
    "Mon jeune frère répare de vieilles radios et les vend au marché du village.",
    "Nous pesons toujours la farine deux fois, car le bon pain demande de la patience.",
    "Pouvez-vous me montrer lequel de ces chemins étroits monte jusqu'au château ?",
    "On annonce de la pluie jeudi, mais le week-end devrait être chaud et sec.",
    "Elle a ri doucement, hoché la tête, puis versé une autre tasse de thé au gingembre.",
    "Imagine un peu, tout le jardin était rempli d'oiseaux jaunes ce matin !",
    "Merci de m'avoir écouté, j'espère que ma voix était claire du début à la fin.",
)
_PORTUGUESE = (
    "O trem da manhã atrasou outra vez, então caminhei ao longo do rio.",
    "Você se lembrou de fechar a janela azul antes de sair de casa?",
    "Que surpresa maravilhosa, nunca pensei que você viria esta noite!",
    "Meu irmão mais novo conserta rádios velhos e os vende na feira da vila.",
    "Sempre pesamos a farinha duas vezes, porque um bom pão exige paciência.",
    "Pode me mostrar qual destes caminhos estreitos sobe até o castelo?",
    "Na quinta-feira deve chover, mas o fim de semana será quente e seco.",
    "Ela riu baixinho, balançou a cabeça e serviu mais uma xícara de chá de gengibre.",
    "Imagine só, o jardim inteiro estava cheio de pássaros amarelos hoje cedo!",
    "Agradeço por me ouvir, espero que a minha voz tenha ficado clara do começo ao fim.",
)
_RUSSIAN = (
    "Утренний поезд снова опоздал, поэтому пришлось идти пешком вдоль реки.",
    "Ты не забыл закрыть синее окно перед тем, как выйти из дома?",
    "Какой чудесный сюрприз, сегодня вечером мы все снова вместе!",
    "Мой младший брат чинит старые радиоприёмники и продаёт их на рынке.",
    "Мы всегда взвешиваем муку дважды, ведь хороший хлеб требует терпения.",
    "Покажите, пожалуйста, какая из этих узких дорожек ведёт к замку?",
    "В четверг обещают дождь, но выходные будут тёплыми и сухими.",
    "Она тихо засмеялась, покачала головой и налила ещё чашку имбирного чая.",
    "Представьте себе, сегодня утром весь сад был полон жёлтых птиц!",
    "Спасибо за внимание, надеюсь, мой голос звучал ясно от начала до конца.",
)
_TURKISH = (
    "Sabah treni yine geç kaldı, ben de nehir boyunca yürümeye karar verdim.",
    "Evden çıkmadan önce mavi pencereyi kapatmayı hatırladın mı?",
    "Ne kadar güzel bir sürpriz, bu akşam geleceğini hiç düşünmemiştim!",
    "Küçük kardeşim eski radyoları onarıyor ve köyün pazarında satıyor.",
    "Unu her zaman iki kez tartarız, çünkü iyi ekmek sabır ister.",
    "Bu dar yollardan hangisinin kaleye çıktığını bana gösterebilir misiniz?",
    "Perşembe günü yağmur bekleniyor, ama hafta sonu sıcak ve kuru olacak.",
    "Usulca güldü, başını salladı ve bir fincan daha zencefilli çay koydu.",
    "Düşünsene, bu sabah bütün bahçe sarı kuşlarla doluydu!",
    "Dinlediğiniz için teşekkürler, umarım sesim baştan sona anlaşılır olmuştur.",
)
_ARABIC = (
    "انتظرت القطار هذا الصباح طويلا، ثم مشيت على طول النهر.",
    "هل تذكرت أن تغلق النافذة الزرقاء قبل أن تخرج من البيت؟",
    "يا لها من مفاجأة رائعة، لم أتوقع أن تنضم إلينا الليلة!",
    "أخي الصغير يصلح أجهزة الراديو القديمة ويبيعها في سوق القرية.",
    "نحن نزن الطحين مرتين دائما، لأن الخبز الجيد يحتاج إلى الصبر.",
    "هل يمكنك أن تريني أي هذه الطرق الضيقة يصعد إلى القلعة؟",
    "من المتوقع أن يهطل المطر يوم الخميس، لكن الطقس سيكون دافئا بعد ذلك.",
    "ضحكت بهدوء، وهزت رأسها، ثم صبت كوبا آخر من الشاي الساخن.",
    "تخيل، كانت الحديقة كلها مليئة بالطيور الصفراء هذا الصباح!",
    "شكرا لاستماعك، أتمنى أن يكون صوتي واضحا من البداية إلى النهاية.",
)
_URDU = (
    ReadingText("آج صبح ٹرین پھر دیر سے آئی، اس لیے مجھے دریا کے کنارے پیدل جانا پڑا۔",
                "Aaj subah train phir der se aayi, is liye mujhe darya ke kinare paidal jana para."),
    ReadingText("کیا آپ نے گھر سے نکلنے سے پہلے نیلی کھڑکی بند کی تھی؟",
                "Kya aap ne ghar se nikalne se pehle neeli khirki band ki thi?"),
    ReadingText("واہ، کتنی خوشی کی بات ہے کہ آج رات آپ بھی ہمارے ساتھ ہیں!",
                "Wah, kitni khushi ki baat hai ke aaj raat aap bhi hamare saath hain!"),
    ReadingText("میرا چھوٹا بھائی پرانے ریڈیو ٹھیک کر کے گاؤں کے بازار میں بیچتا ہے۔",
                "Mera chhota bhai purane radio theek kar ke gaon ke bazaar mein bechta hai."),
    ReadingText("اچھی روٹی کے لیے آٹا غور سے تولنا اور تھوڑا صبر کرنا ضروری ہے۔",
                "Achhi roti ke liye aata ghaur se tolna aur thora sabr karna zaroori hai."),
    ReadingText("کیا آپ مجھے بتا سکتے ہیں کہ قلعے تک کون سا تنگ راستہ جاتا ہے؟",
                "Kya aap mujhe bata sakte hain ke qile tak kaun sa tang raasta jata hai?"),
    ReadingText("جمعرات کو بارش کی توقع ہے، لیکن اس کے بعد موسم گرم اور خشک رہے گا۔",
                "Jumeraat ko barish ki tawaqqo hai, lekin is ke baad mausam garm aur khushk rahe ga."),
    ReadingText("وہ آہستہ سے ہنسی، سر ہلایا اور ادرک والی چائے کا ایک اور کپ بھر دیا۔",
                "Woh aahista se hansi, sar hilaya aur adrak wali chai ka ek aur cup bhar diya."),
    ReadingText("ذرا سوچیے، آج صبح پورا باغ پیلے پرندوں سے بھرا ہوا تھا!",
                "Zara sochiye, aaj subah poora baagh peele parindon se bhara hua tha!"),
    ReadingText("سننے کا شکریہ، امید ہے میری آواز شروع سے آخر تک صاف سنائی دی۔",
                "Sunne ka shukriya, umeed hai meri aawaz shuru se aakhir tak saaf sunai di."),
)
_HINDI = (
    "आज सुबह ट्रेन फिर देर से आई, इसलिए मुझे नदी के किनारे पैदल जाना पड़ा।",
    "क्या आपने घर से निकलने से पहले नीली खिड़की बंद की थी?",
    "वाह, कितनी खुशी की बात है कि आज रात आप भी हमारे साथ हैं!",
    "मेरा छोटा भाई पुराने रेडियो ठीक करके गाँव के बाज़ार में बेचता है।",
    "अच्छी रोटी के लिए आटा ध्यान से तौलना और थोड़ा धीरज रखना ज़रूरी है।",
    "क्या आप मुझे बता सकते हैं कि किले तक कौन सा पतला रास्ता जाता है?",
    "गुरुवार को बारिश हो सकती है, लेकिन उसके बाद मौसम गर्म और सूखा रहेगा।",
    "वह धीरे से हँसी, सिर हिलाया और अदरक वाली चाय का एक और कप भर दिया।",
    "ज़रा सोचिए, आज सुबह पूरा बगीचा पीले पक्षियों से भरा हुआ था!",
    "सुनने के लिए धन्यवाद, आशा है मेरी आवाज़ शुरू से आखिर तक साफ़ सुनाई दी।",
)
_JAPANESE = (
    "今朝も電車が遅れたので、川に沿ってゆっくり歩いて行きました。",
    "家を出る前に、青い窓を閉めるのを忘れませんでしたか。",
    "なんてうれしい驚きでしょう、今夜会えるとは思いませんでした！",
    "弟は古いラジオを直して、村の市場で売っています。",
    "おいしいパンには忍耐が必要なので、小麦粉はいつも丁寧に量ります。",
    "この細い道のうち、どれがお城まで続いているか教えてもらえますか。",
    "木曜日は雨の予報ですが、週末は暖かくて乾いた天気になりそうです。",
    "彼女は静かに笑って首を振り、しょうが茶をもう一杯注ぎました。",
    "想像してみてください、今朝は庭じゅうが黄色い鳥でいっぱいだったんです！",
    "聞いてくれてありがとう、最後まで私の声がはっきり届いていたら幸せです。",
)
_KOREAN = (
    "오늘 아침에도 기차가 늦어서 강을 따라 천천히 걸어갔습니다.",
    "집에서 나오기 전에 파란 창문을 닫는 것을 잊지 않으셨나요?",
    "정말 반가운 소식이네요, 오늘 밤에 함께할 줄은 생각도 못 했어요!",
    "제 남동생은 오래된 라디오를 고쳐서 마을 시장에서 팔고 있습니다.",
    "좋은 빵에는 끈기가 필요해서 우리는 밀가루를 늘 꼼꼼하게 잽니다.",
    "이 좁은 길 가운데 어느 쪽이 성까지 올라가는지 알려 주시겠어요?",
    "목요일에는 비가 오겠지만 주말에는 따뜻하고 맑을 것 같습니다.",
    "그녀는 조용히 웃으며 고개를 젓고 생강차를 한 잔 더 따랐습니다.",
    "상상해 보세요, 오늘 아침 뜰이 온통 노란 새들로 가득했어요!",
    "들어 주셔서 고맙습니다, 제 목소리가 끝까지 또렷했기를 바랍니다.",
)
_CHINESE = (
    "今天早上的火车又晚点了，所以我沿着河边慢慢走了过去。",
    "你出门之前，记得把那扇蓝色的窗户关上了吗？",
    "真是太让人惊喜了，我没想到你今天晚上也会来！",
    "我弟弟喜欢修理旧收音机，然后拿到村里的市场上去卖。",
    "好面包需要耐心，所以我们每次都会仔细地称面粉。",
    "请问这几条小路里面，哪一条可以一直走到山上的城堡？",
    "星期四可能会下雨，不过周末应该又暖和又干燥。",
    "她轻轻地笑了笑，摇了摇头，又倒了一杯热姜茶。",
    "你想想看，今天早上整个花园里全都是黄色的小鸟！",
    "谢谢你听我说话，希望我的声音从头到尾都很清楚。",
)


def _plain(*texts: str) -> tuple[ReadingText, ...]:
    return tuple(ReadingText(text) for text in texts)


READING_TEXTS: dict[str, tuple[ReadingText, ...]] = {
    "ar": _plain(*_ARABIC), "de": _plain(*_GERMAN), "en": _plain(*_ENGLISH), "es": _plain(*_SPANISH),
    "fr": _plain(*_FRENCH), "hi": _plain(*_HINDI), "ja": _plain(*_JAPANESE), "ko": _plain(*_KOREAN),
    "pt": _plain(*_PORTUGUESE), "ru": _plain(*_RUSSIAN), "tr": _plain(*_TURKISH), "ur": _URDU,
    "zh": _plain(*_CHINESE),
}

# What a voice says when the user wants to hear it: a stock voice's sample, and the sentence a new
# clone speaks beside the recording. None of the texts to read says the same.
SAMPLE_TEXTS = {
    "ar": "مرحبا، هكذا يبدو صوتي في مقاطع الفيديو الخاصة بك.",
    "de": "Hallo, so klingt meine Stimme in deinen Videos.",
    "en": "Hello, this is how my voice sounds in your videos.",
    "es": "Hola, así suena mi voz en tus vídeos.",
    "fr": "Bonjour, voici comment ma voix sonne dans vos vidéos.",
    "hi": "नमस्ते, आपके वीडियो में मेरी आवाज़ ऐसी सुनाई देगी।",
    "ja": "こんにちは。あなたの動画では、私の声はこのように聞こえます。",
    "ko": "안녕하세요. 영상에서 제 목소리는 이렇게 들립니다.",
    "pt": "Olá, é assim que a minha voz soa nos seus vídeos.",
    "ru": "Здравствуйте, вот так мой голос звучит в ваших видео.",
    "tr": "Merhaba, sesim videolarınızda böyle duyulacak.",
    "ur": "السلام علیکم، آپ کی ویڈیوز میں میری آواز ایسی سنائی دے گی۔",
    "zh": "你好，我的声音在你的视频里听起来是这样的。",
}
