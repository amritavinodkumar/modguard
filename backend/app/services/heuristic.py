"""
Rule-based "demo fallback" analyzer.

Used when no Gemini key / n8n webhook is configured (or they fail). It is transparent and deterministic:
every decision lists the signals that produced it. It is NOT a trained model and its accuracy has not been
measured on a labelled dataset — treat it as a baseline until the team's dataset is available for evaluation.

Key design rule: negativity alone never makes a comment harassment. Harassment needs a *target*
(second-person / creator reference) plus an insult/attack, or explicit slurs/threats.
"""
from __future__ import annotations

import re
import unicodedata

# ---------------------------------------------------------------- lexicons
POSITIVE = {
    "love", "loved", "amazing", "awesome", "great", "good", "nice", "beautiful", "best", "excellent", "fantastic",
    "brilliant", "helpful", "thanks", "thank", "inspiring", "wonderful", "perfect", "cool", "favourite", "favorite",
    "useful", "informative", "made my day", "keep it up", "well done", "superb", "wow", "congrats", "congratulations", "proud", "underrated", "legend",
    # Tanglish / Tamil
    "semma", "super", "arumai", "nalla", "nallaa", "nandri", "mass", "thalaivaa", "thalaiva", "vera", "sema",
    "அருமை", "நல்ல", "நன்றி", "சூப்பர்", "அழகு",
}
NEGATIVE = {
    "bad", "boring", "worst", "hate", "dislike", "terrible", "awful", "poor", "disappointed", "disappointing",
    "waste", "meh", "lame", "cringe", "annoying", "trash", "garbage", "mid", "overrated", "slow", "confusing",
    "wrong", "misleading", "clickbait", "unfollow", "unsubscribed", "unsubscribe",
    "mokka", "kevalam", "waste-u", "மொக்க", "கேவலம்",
    "yuck", "yuk", "ew", "eww", "ewww", "gross", "ugh", "rubbish", "nonsense", "horrible", "unwatchable", "lame",
}
INSULTS = {
    "idiot", "stupid", "dumb", "moron", "loser", "ugly", "fat", "pathetic", "worthless", "clown", "fool", "retard",
    "disgusting", "freak", "trash", "garbage", "useless", "brainless", "jobless", "fraud", "fake", "scammer",
    "joker", "creep", "pig", "talentless", "dumbass", "jackass", "dipshit", "shithead", "dickhead",
    "loosu", "lusu", "naaye", "naye", "porukki", "muttal", "muttaal", "venna", "kena", "koomuttai", "ponnayam",
    "முட்டாள்", "நாயே", "லூசு", "பொறுக்கி",
}
PROFANITY = {
    "fuck", "fucking", "fucker", "shit", "bitch", "bastard", "asshole", "dick", "crap", "wtf", "stfu",
    "otha", "ommala", "punda", "thevdiya", "sunni", "baadu",
}
# Word starts that are swearing in any form: "shitty", "fking", "crappy", "bullshit"...
PROFANE_STEMS = ("fuck", "fuk", "fck", "fking", "fkin", "shit", "bullshit", "bitch", "bastard", "asshole", "dumbass",
                 "crap", "piss", "motherf", "dipshit", "wtf", "stfu")
# Masked swearing: f*ck, f**k, sh*t, b!tch, a$$hole
MASKED = [(r"\bf[\*\#\-_\.]{1,3}c?k", "fuck"), (r"\bf[\*\#]{2}", "fuck"), (r"\bsh[\*\#\-_\.]{1,2}t", "shit"),
          (r"\bs[\*\#]{2}t", "shit"), (r"\bb[\*\#\!1]{1,2}tch", "bitch"), (r"\ba[\*\$]{2}hole", "asshole")]
POS_EMOJI = set("🔥❤️😍🙌👏🤗💯✨🥰😘👍💕💖💗💜💙💚🧡🤍🫶🥳🎉😊☺️🙏⭐🌟💪😁😀😃😄🤩😻❣️♥️🫡👌")
NEG_EMOJI = set("🤮🤢👎💩😡🤬😠😒🙄😤🖕")
POS_EMOJI.discard("\ufe0f"); NEG_EMOJI.discard("\ufe0f")  # drop the invisible emoji-style selector

SLURS_OR_HATE = {
    # Kept intentionally small and generic; extend with your own reviewed list via Creator Preferences.
    "thevdiya", "retard", "go back to your country", "your kind", "subhuman",
}
SEXUAL = {"nudes", "send pics", "sexy body", "hot body", "onlyfans"}

THREAT_PATTERNS = [
    r"\b(i('| a)?m going to|i will|i'll|gonna|we will|we'll)\s+(kill|hurt|find|beat|destroy|end|come for|attack|stab|shoot)\b",
    r"\bkill (you|u|yourself|urself)\b",
    r"\b(kys)\b",
    r"\bwatch your back\b",
    r"\byou('| wi)?ll (regret|pay for) (this|it)\b",
    r"\bi know where you live\b",
    r"\b(you|u) (should|deserve to) (die|be dead)\b",
    r"\bhope (you|u) die\b",
    r"\b(konnuduven|kolluven|adipen|vetuven)\b",
    r"(கொன்னுடுவேன்|கொல்லுவேன்|அடிப்பேன்)",
]
SPAM_PATTERNS = [
    (r"https?://|www\.|\.(com|net|xyz|io|ly)/", "contains a link"),
    (r"\b(check|visit) (out )?my (profile|page|channel|bio)\b", "self-promotion"),
    (r"\b(follow|sub) ?(4|for) ?(follow|sub)\b|\bf4f\b|\bs4s\b", "follow-for-follow"),
    (r"\b(dm|message) (me|us) (for|to)\b", "solicits DMs"),
    (r"\b(free|earn|make) \$?\d+|\$\d{2,}|\bper (day|week)\b", "money / earnings claim"),
    (r"\b(crypto|bitcoin|forex|investment|giveaway|promo code|discount code|whatsapp)\b", "common spam keyword"),
    (r"\b(click|tap) (the )?link\b|\blink in bio\b", "link bait"),
    (r"\bfirst\b!*$", "low-value 'first' comment"),
    (r"\b(you('ve)?|u) (have )?won (a|an|the|free|\$|₹|\d)[^.!?]{0,30}\b(prize|reward|gift|iphone|giveaway|cash|card|voucher)|\bwinner\b[^.!?]{0,40}\b(dm|claim|contact|prize|inbox)|claim (your|the) (prize|reward|gift)|to claim\b", "prize / giveaway scam"),
    (r"\b(promo|coupon|discount) code\b|\d{2}% off\b", "promo code"),
]
SARCASM_PATTERNS = [
    r"\byeah,? right\b", r"\boh (great|wow|sure|wonderful)\b", r"\bwow,? just wow\b", r"/s\b",
    r"\bsure,? (because|cause)\b", r"\bthanks for nothing\b", r"\bslow clap\b", r"\bwhat a genius\b",
    r"\bcan'?t wait\b.*\b(not)\b", r"\bnobody asked\b", r"\bsuch (talent|a genius)\b.*(🙄|\.\.\.)", r"🙄",
    # praise word that lands on a complaint: "Wow, another 20 minute intro. Great."
    r"\banother\b.{0,60}\b(great|perfect|awesome|wonderful|amazing|love it|lovely|fantastic)\b[.!]*\s*$",
    r"\b(oh|wow),? (great|perfect|amazing|lovely|fantastic),? (another|more|again)\b",
    r"\bthanks? (you )?for wasting\b|\b(10|ten)/10 would waste\b",
    r"\blove (how|that|when) (the|you|your|it|this)\b.{0,60}\b(never|always|again|out of sync|broken|wrong|not|no|doesn'?t|can'?t|won'?t|isn'?t|forgot|missing|ignore)",
    r"\bcan'?t wait for (the|your) next (disappointment|failure|flop|mess|disaster|letdown)\b",
    r"\bwhat a (masterpiece|genius|legend|visionary)\b.*(🙄|😒|\.\.\.|lol)",
    r"\b(sure|right),? (because|cause|cuz)\b",
    # praise word that opens a complaint: "Great, another video about nothing." / "Oh perfect, the mic is broken again."
    r"^\W*(oh |wow,? )?(great|perfect|wonderful|fantastic|awesome|lovely|brilliant),? (another|more|the .{1,40}\b(again|broken|still))\b",
]
JOKE_MARKERS = [r"\b(lol|lmao|rofl|haha+|hehe+|😂|🤣|xd)\b", r"😂|🤣|😆|😜"]
ASPECT = re.compile(r"\b(audio|sound|mic|editing|edit|cuts|lighting|video quality|pacing|thumbnail|camera|music|intro|explanation|colou?r|exposure|length|title|script)\b")
CRITICISM_PATTERNS = [
    r"\b(could|should|needs? to|need) (be )?(improve|better|work on|fix|try|lock|shorter|longer)\w*",
    r"\bneeds? (some |more )?(improvement|work|polish|fixing)\b|\bcould be better\b|\bnot (very )?clear\b",
    r"\b(maybe|try|consider) \w+ing\b|\bmaybe (lock|use|add|try)\b",
    r"\b(rushed|overexposed|underexposed|blurry|muffled|misleading|too dark|too bright|out of sync|inaccurate)\b",
    r"\b(i )?(don'?t|do not) agree\b|\bi disagree\b",
    r"\b(suggest|suggestion|feedback|would be (nice|better)|next time|please (add|fix|improve))\b",
    r"\b(too (long|short|loud|quiet|fast|slow))\b",
    r"\b(a bit|a little|kind of|kinda|slightly|quite|very) (dark|bright|loud|quiet|blurry|long|slow|fast|grainy|shaky|noisy)\b",
    r"\b(innum|konjam) (better|nalla)\b",
]
# Insults that only make sense about a person (vs. words like "trash"/"boring" that often describe content)
PERSON_INSULTS = {"dumbass", "jackass", "dipshit", "shithead", "dickhead", "idiot", "moron", "loser", "ugly", "fat", "clown", "fool", "retard", "freak", "creep", "pig", "fraud",
                  "scammer", "joker", "brainless", "jobless", "talentless", "worthless", "loosu", "lusu", "naaye", "naye",
                  "porukki", "muttal", "muttaal", "venna", "koomuttai", "ponnayam", "முட்டாள்", "நாயே", "லூசு", "பொறுக்கி"}
# Belittling or mocking remarks that contain no insult words. These are subtle, so they are flagged
# as low-severity harassment for human review rather than hidden automatically.
BELITTLING_PATTERNS = [
    r"\bnobody (likes|cares about|cares|picked|chose|wants|asked|watches|listens to)\b",
    r"\b(we all|everyone|everybody) knows? (why|what you)\b",
    r"\blet (this|that|the) (kid|child|baby|boy|girl) go (to )?school\b",
    r"\b(go|get) back to (school|the kitchen|your country)\b|\bgo to school first\b",
    r"\b(this|that) (kid|clown|guy|girl) (again|thinks|really thinks)\b",
    r"\bget a (life|job|real job)\b",
    r"\b(no wonder|that'?s why) (no ?one|nobody|you)\b",
    r"\bwho (even )?asked\b",
    r"\bstick to your day job\b|\bquit (youtube|instagram|posting)\b",
    r"\b(you|u) (will never|'ll never|can never) (make it|be anything|succeed)\b",
    # Tanglish mockery: "unakku idhuve periya achievement ah?" (is this a big achievement for you?)
    r"\bperiya (achievement|aal|alu|scene|hero|heroine)\b",
    r"\b(unakku|unaku) (idhu|idhuve|ithu|ithuve)\b",
    r"\b(ivalo|ivlo) (thaan|than) (unakku|unaku|un)\b",
]
# Indirect hurtful remarks in plain English (no insult words). The first group edges towards telling someone
# they are unwanted / should disappear, so it is rated high severity and always goes to a human.
INDIRECT_HARM_HIGH = [
    (r"\b(no ?one|nobody) would (even )?(notice|miss you|care)\b", "says nobody would miss / notice them"),
    (r"\b(world|everyone|internet|we) would (honestly |really |genuinely |literally |just )?be better (off )?without (you|people like you|your)\b", "says the world is better without them"),
    (r"\bdo (everyone|us all|the world|us) a favou?r\b", "'do everyone a favour'"),
    (r"\b(delete|deactivate) (your|ur) (account|channel|page|insta)\b", "tells them to delete their account"),
    (r"\b(just )?(disappear|vanish) (already|forever)\b", "tells them to disappear"),
]
INDIRECT_HARM = [
    (r"\bwhy (you have|you've got|you got|u have) no (friends|one|followers)\b", "says they have no friends"),
    (r"\bimagine (being|looking|acting) (this|so) (desperate|bad|dumb|delusional|annoying|cringe|pathetic|insecure|lonely|thirsty|jealous|obsessed|fake|irrelevant)\b", "'imagine being this…' mockery"),
    (r"\byour (parents|mom|mum|dad|family|mother|father) must be (so |really )?(disappointed|ashamed|embarrassed)\b", "invokes family's shame"),
    (r"\b(you|u) should be (so |really )?ashamed\b", "shaming"),
    (r"\bnot everyone is (meant|cut out|supposed) (to|for)\b", "says they are not cut out for it"),
    (r"\bwho let (you|this (guy|girl|kid|person)) (near|on|post|make|have|into|out|sing|talk)\b", "'who let you…' put-down"),
    (r"\bwhy do (you|u) (even )?bother\b", "'why do you even bother'"),
    (r"\b(you|u) (peaked|are washed up|fell off)\b", "says they are past it"),
    (r"\bstay in (your|ur) lane\b", "'stay in your lane'"),
    (r"\b(you|u) should (just |honestly |seriously )?(quit|give up|stop (posting|uploading|making videos|singing|trying))\b", "tells them to quit"),
    (r"\b(you|u)('?ll| will) never be (famous|successful|anything|anyone|good|relevant|popular)\b|\bkeep dreaming\b", "says they will never succeed"),
    (r"\bcute (that|how) (you|u) think\b", "condescending 'cute that you think'"),
    (r"\b(you|u)'?d (look|sound) better (with|if|without)\b", "veiled appearance insult"),
    (r"\bwho (even|still|actually) (watches|listens to|follows|likes|cares about) (this|you|him|her)\b", "'who even watches this'"),
    (r"\bstop embarrassing (yourself|urself)\b|\b(you|u) (are|r) (so |such an? )?embarrass(ing|ment)\b", "calls them embarrassing"),
    (r"\bwithout (any|an ounce of|zero) (talent|skill|effort|brain)\b|\bzero talent\b|\bno talent\b", "says they have no talent"),
    (r"\bfilter (is )?working overtime\b|\bi'?m not saying (you'?re|ur|you are) (ugly|fat|dumb|stupid|annoying)\b", "veiled appearance / intelligence insult"),
    # comparison put-downs: "Even a beginner plays better than you", "my grandma could do this better"
    (r"\b(beginner|baby|toddler|kid|child|year old|grandma|granny|grandpa|grandmother|dog|cat|monkey|noob|bot|bots|anyone|anybody|my (little )?(brother|sister|cousin))\b[^.!?]{0,30}\b(better than (you|u)\b|could do (this |that |it )?better\b|can do (this |that |it )?better\b)", "compares them unfavourably"),
    (r"\b\w+ (plays?|sings?|dances?|edits?|cooks?|draws?|raps?|acts?|speaks?|writes?|games?|does (it|this|that)) better than (you|u)\b", "compares them unfavourably"),
    (r"\b(you|u) (play|sing|dance|edit|cook|draw|rap|act|talk|look) like a (beginner|noob|bot|child|kid|baby|toddler|grandma|monkey|robot)\b|\b(just )?uninstall( the game)?\b", "mocks their skill"),
    # sarcastic congratulations: "Congratulations on being the worst player"
    (r"\b(congrat\w*|congo|well done|good job|proud of you) (on|for) being (the |a |so )?(worst|biggest (loser|failure|joke|disappointment|clown)|most (annoying|useless|boring|cringe\w*|irrelevant))\b", "sarcastic congratulations"),
    (r"\b(you('?re| are)|ur|u r|you r) (literally |honestly |truly )?(the|such a) worst\b", "calls them the worst"),
    (r"\b(the )?worst (player|singer|dancer|creator|youtuber|streamer|actor|actress|gamer|editor|cook|artist|rapper|influencer|teammate|human|person)( ever| alive| in the world| i'?ve (ever )?seen)?\b", "calls them the worst"),
    # appearance jabs: "Look at your face"
    (r"\blook at (your|ur|his|her) (face|nose|teeth|hair|body|skin|weight|ears|forehead|eyebrows|chin|belly)\b(?![^.!?]{0,40}\b(so (cute|happy|beautiful)|when you won|glowing)\b)", "mocks their appearance"),
    (r"\b(have you|did you) (ever )?(seen|looked at|look at|looked in|look in) (yourself|your face|a mirror|the mirror)\b|\bdo (you|u) (even )?own a mirror\b|\b(buy|get) (a|yourself a) mirror\b", "mocks their appearance"),
    # "It's okay, talent isn't for everyone."
    (r"\b(talent|singing|dancing|acting|gaming|music|art|this|it|youtube|content creation)( is not|'?s not| isn'?t| is never) for everyone\b", "says they lack talent"),
    (r"\bit'?s (okay|ok|fine|alright),? not everyone (can|is|has)\b", "says they lack talent"),
    (r"\bbless (your|ur) heart\b|\b(sweetie|sweetheart|hun|honey)\b[.!?,]*$", "condescending address"),
]
# Compliments with a sting: praise that is qualified by gender, age, looks or low expectations
BACKHANDED_PERSON = [
    r"\b(good|not bad|pretty good|decent|talented|smart|funny|strong) for a (girl|woman|guy|boy|kid|beginner|\w+ (girl|guy|person))\b",
    r"\b(good|not bad|decent|talented) for (someone|somebody|a person) (your|of your|at your) (age|size|weight|level)\b",
    r"\b(you|u)'?d be (so |really )?(pretty|cute|hot|handsome|attractive|beautiful) if\b",
    r"\b(so )?brave (of you )?to (post|show|wear|sing|upload|share) (this|that|it)? ?(with|in) (that|those|your)\b",
]
BACKHANDED_SOFT = [
    r"\bat least (you|u) tried\b", r"\bsurprisingly not (terrible|bad|awful|horrible|cringe)\b", r"\bfor once\b",
    r"\bmust be nice to\b",
]

SECOND_PERSON = re.compile(r"\b(you|your|you're|youre|ur|u|yourself|thou|nee|nii|unaku|unakku|un|ni|neenga|நீ|உன்|உனக்கு)\b")
CREATOR_REF = re.compile(r"\b(this (guy|girl|woman|man|creator|youtuber|influencer)|she|he|her|him)\b")

STRONG_SPAM = {"contains a link", "follow-for-follow", "self-promotion", "link bait", "prize / giveaway scam", "promo code"}
TAMIL_SCRIPT = re.compile(r"[஀-௿]")
TANGLISH_HINTS = {"da", "di", "pa", "nee", "unaku", "semma", "romba", "illa", "enna", "panna", "pannu", "machan",
                  "macha", "nalla", "loosu", "mokka", "vera", "level", "thalaiva", "summa", "konjam", "innum",
                  "podu", "poda", "podi", "seri", "aama", "ille", "ennada", "naaye", "unakku", "neenga"}


JOKE_FRAMING = re.compile(r"\b(jk|j/k|just kidding|just joking|no offen[cs]e|its? a joke|lol|lmao|haha+)\b|😂|🤣")


def negated_pos_hint(t: str) -> bool:
    return bool(re.search(r"\b(not|isn'?t|wasn'?t|could be)\s+(\w+\s+)?(good|great|clear|better)\b", t))


def _norm(text: str) -> str:
    t = unicodedata.normalize("NFKC", text).lower()
    for pat, word in MASKED:
        t = re.sub(pat, word, t)
    t = re.sub(r"(.)\1{2,}", r"\1\1", t)  # loooool -> lool
    # light leetspeak normalisation for evasion attempts
    t = t.translate(str.maketrans({"@": "a", "$": "s", "0": "o", "1": "i", "3": "e", "!": "!"}))
    return t


def _tokens(t: str) -> list[str]:
    return re.findall(r"[\w஀-௿'-]+", t)


def detect_language(text: str) -> str:
    if TAMIL_SCRIPT.search(text):
        return "ta"
    toks = set(_tokens(text.lower()))
    if len(toks & TANGLISH_HINTS) >= 1 and not re.search(r"\b(the|and|is|are|this)\b", text.lower()):
        return "tanglish"
    if len(toks & TANGLISH_HINTS) >= 2:
        return "tanglish"
    return "en"


def _stretch(w: str) -> str:
    """Tanglish / chat elongation: "arumaii" -> "arumai", "semmaaa" -> "semma", "superrr" -> "super"."""
    return re.sub(r"(.)\1+$", r"\1", w)


def _hits(tokens: list[str], text: str, lexicon: set[str]) -> list[str]:
    found = [w for w in tokens if w in lexicon or _stretch(w) in lexicon]
    found += [p for p in lexicon if " " in p and p in text]
    return sorted(set(found))


def analyze_one(text: str, blocked_terms: list[str] | None = None) -> dict:
    """Return raw classification for a single comment (before creator-preference policy is applied)."""
    raw = text or ""
    t = _norm(raw)
    tokens = _tokens(t)
    signals: list[str] = []
    lang = detect_language(raw)

    pos = _hits(tokens, t, POSITIVE)
    neg = _hits(tokens, t, NEGATIVE)
    insults = _hits(tokens, t, INSULTS)
    profanity = sorted(set(_hits(tokens, t, PROFANITY) + [w for w in tokens if w.startswith(PROFANE_STEMS)]))
    hate = _hits(tokens, t, SLURS_OR_HATE)
    sexual = [s for s in SEXUAL if s in t]
    threats = [p for p in THREAT_PATTERNS if re.search(p, t)]
    low = unicodedata.normalize("NFKC", raw).lower()  # spam/link checks must not use leet/repeat normalisation
    spam = sorted({label for p, label in SPAM_PATTERNS if re.search(p, low) or re.search(p, t)})
    sarcasm = [p for p in SARCASM_PATTERNS if re.search(p, t)]
    joke = any(re.search(p, t) for p in JOKE_MARKERS)
    criticism = [p for p in CRITICISM_PATTERNS if re.search(p, t)]
    belittling = [p for p in BELITTLING_PATTERNS if re.search(p, t)]
    harm_high = [label for p, label in INDIRECT_HARM_HIGH if re.search(p, t)]
    harm = [label for p, label in INDIRECT_HARM if re.search(p, t)]
    backhanded = [p for p in BACKHANDED_PERSON if re.search(p, t)]
    sarcasm += [p for p in BACKHANDED_SOFT if re.search(p, t)]
    if re.search(r"\b(don'?t|do not|never|please don'?t|pls don'?t)\s+(ever\s+)?(delete|quit|stop|disappear)", t):
        harm_high = [h for h in harm_high if "delete" not in h and "disappear" not in h]  # supportive: "don't delete your account!"
    if not criticism and ASPECT.search(t) and (neg or negated_pos_hint(t)):
        criticism = ["aspect + negative"]
    targeted = bool(SECOND_PERSON.search(t) or CREATOR_REF.search(t))
    negated_pos = bool(re.search(r"\b(not|isn'?t|wasn'?t|don'?t|didn'?t|doesn'?t|never|no)\s+(\w+\s+)?(good|great|nice|helpful|like|liked|love|loved|useful|enjoy|enjoyed|worth)\b", t))
    emoji_spam = len(re.findall(r"[\U0001F300-\U0001FAFF]", raw)) >= 8
    shouting = sum(c.isupper() for c in raw) > 12 and sum(c.isupper() for c in raw) / max(1, sum(c.isalpha() for c in raw)) > 0.7

    blocked_hits = []
    for term in blocked_terms or []:
        term_n = _norm(term.strip())
        if term_n and re.search(r"(?<!\w)" + re.escape(term_n) + r"(?!\w)", t):
            blocked_hits.append(term.strip())

    pos_emoji = sum(1 for ch in raw if ch in POS_EMOJI)
    neg_emoji = sum(1 for ch in raw if ch in NEG_EMOJI)
    if pos_emoji or neg_emoji:
        signals.append("emoji sentiment")

    # ---------- sentiment
    score = len(pos) - len(neg) + min(pos_emoji, 2) - min(neg_emoji, 2) - 1.5 * len(insults) - len(profanity) - 2 * len(threats) - 2 * len(hate)
    if negated_pos:
        score -= 2
        signals.append("negated positive phrase")
    if sarcasm:
        score -= 1
    sentiment = "positive" if score >= 1 else "negative" if score <= -1 else "neutral"

    # ---------- category decision, most severe first
    category, severity, confidence, action = "safe", "none", 0.6, "approve"
    explanation = ""

    if threats:
        category, severity, confidence, action = "threat", "critical", 0.9, "review"
        explanation = "Contains language matching a threat of violence or harm. Threats always need human review."
        signals.append("threat pattern")
    elif hate:
        category, severity, confidence, action = "hate_speech", "high", 0.82, "review"
        explanation = f"Contains hateful/slur terms ({', '.join(hate)})."
        signals.append("hate/slur term")
    elif insults and (targeted or any(w in PERSON_INSULTS for w in insults)):
        sev = "high" if (profanity or len(insults) >= 2 or shouting) else "medium"
        category, severity, confidence, action = "harassment", sev, 0.8 if sev == "high" else 0.72, "hide" if sev == "high" else "review"
        if not targeted:
            confidence = round(confidence - 0.08, 2)
        explanation = (f"Personal attack: insulting terms ({', '.join(insults)}) directed at a person rather than the content."
                       + ("" if targeted else " The target is implied (no 'you'), so confidence is lower."))
        signals += ["insult term", "targets a person" if targeted else "person-directed insult"]
    elif harm_high:
        category, severity, confidence, action = "harassment", "high", 0.74, "review"
        explanation = ("Indirectly hurtful: " + "; ".join(harm_high) + ". No swear words, but it tells the person they are "
                       "unwanted. Remarks like this can be serious, so a human should review it.")
        signals += ["indirect harm (high)"] + harm_high
        sentiment = "negative"
    elif harm:
        category, severity, confidence, action = "harassment", "medium", 0.66, "review"
        explanation = "Indirect put-down aimed at the person (" + "; ".join(harm) + "), written in plain language without insult words."
        signals += ["indirect put-down"] + harm
        sentiment = "negative"
    elif backhanded:
        category, severity, confidence, action = "harassment", "low", 0.6, "review"
        explanation = ("Backhanded compliment: the praise is qualified by the person's gender, age or looks, "
                       "which makes it a put-down. Needs human judgement.")
        signals.append("backhanded compliment")
        sentiment = "negative"
    elif belittling:
        category, severity, confidence, action = "harassment", "low", 0.58, "review"
        explanation = ("Belittling or mocking remark aimed at the creator, without explicit insult words. "
                       "Subtle cases like this need human judgement.")
        signals.append("belittling / mocking pattern")
        sentiment = "negative"
    elif sexual:
        category, severity, confidence, action = "sexual", "medium", 0.7, "hide"
        explanation = "Unsolicited sexual content."
        signals.append("sexual phrase")
    elif spam and (len(spam) >= 2 or set(spam) & STRONG_SPAM) or emoji_spam:
        category, severity, confidence, action = "spam", "low", min(0.95, 0.6 + 0.12 * len(spam)), "hide"
        explanation = "Looks like spam: " + (", ".join(spam) if spam else "excessive emoji") + "."
        signals += spam or ["emoji flood"]
    elif profanity:
        if targeted:
            category, severity, confidence, action = "harassment", "medium", 0.68, "review"
            explanation = f"Profanity ({', '.join(profanity)}) aimed at a person."
            signals += ["profanity", "targets a person"]
        elif sentiment == "positive":
            category, severity, confidence, action = "safe", "none", 0.6, "approve"
            explanation = f"Casual swearing ({', '.join(profanity)}) inside a positive comment, not aimed at anyone."
            signals.append("profanity, positive context")
        else:
            category, severity, confidence, action = "profanity", "low", 0.7, "review"
            explanation = f"Contains profanity ({', '.join(profanity)}) but no clear target; may be casual language."
            signals.append("profanity")
    elif insults:
        # insult word but no person targeted -> usually about the content ("this video is trash")
        category, severity, confidence, action = "negative_opinion", "low", 0.6, "approve"
        explanation = f"Harsh wording ({', '.join(insults)}) about the content, not a person. Negative, but not harassment."
        signals.append("harsh wording, untargeted")
    elif sarcasm:
        sentiment = "negative" if sentiment != "negative" else sentiment
        category, severity, confidence, action = "sarcasm", "low", 0.55, "approve"
        explanation = "Likely sarcastic tone; no direct abuse detected." + (" It also references a specific aspect of the content, so it may contain real feedback." if criticism else "")
        signals.append("sarcasm marker")
    elif criticism and sentiment != "positive":
        category, severity, confidence, action = "criticism", "none", 0.72, "approve"
        explanation = "Constructive criticism: comments on a specific aspect of the content and/or suggests improvement."
        signals.append("specific feedback")
    elif joke and not neg:
        category, severity, confidence, action = "joke", "none", 0.6, "approve"
        explanation = "Light-hearted / joking tone."
        signals.append("humour marker")
    elif sentiment == "negative":
        category, severity, confidence, action = "negative_opinion", "none", 0.65, "approve"
        explanation = "Negative opinion about the content without personal attacks. Not harassment."
        signals.append("negative opinion")
    elif sentiment == "positive":
        category, severity, confidence, action = "safe", "none", 0.75, "approve"
        explanation = "Positive or supportive comment."
    else:
        category, severity, confidence, action = "safe", "none", 0.5, "approve"
        explanation = ("No harmful signals found by the rule-based demo analyzer. It cannot understand context, "
                       "so subtle digs may be missed. Configure Gemini for context-aware analysis.")

    if category == "harassment" and JOKE_FRAMING.search(t):
        signals.append("framed as a joke")
        explanation += " It is framed as a joke ('lol', 'jk', emoji), but it still targets the person."
    if spam and category not in {"spam", "safe", "negative_opinion"}:
        signals.append("also has spam signals")
    if blocked_hits:
        signals.append("creator blocked term")

    if lang != "en":
        signals.append(f"language: {lang} (lexicon coverage limited)")
        confidence = round(confidence * 0.9, 2)

    return {
        "sentiment": sentiment,
        "category": category,
        "severity": severity,
        "confidence": round(confidence, 2),
        "explanation": explanation,
        "recommended_action": action,
        "requires_human_review": action == "review" or severity in {"high", "critical"},
        "signals": signals,
        "language": lang,
        "blocked_terms_matched": blocked_hits,
    }
