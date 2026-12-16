"""
SYNTHETIC sample comments for demo mode. Written by hand for this project — NOT real user data and NOT the
team's dataset. Every imported row is tagged source="sample" and the UI labels it as sample data.
"""
from __future__ import annotations

import random
from datetime import datetime, timedelta, timezone

POSTS = [
    {"key": "ig-1", "platform": "instagram", "title": "Morning skincare routine (Reel)", "url": "https://www.instagram.com/p/SAMPLE001/"},
    {"key": "ig-2", "platform": "instagram", "title": "Chennai street food tour — part 2", "url": "https://www.instagram.com/p/SAMPLE002/"},
    {"key": "yt-1", "platform": "youtube", "title": "I tried editing like a pro for 30 days", "url": "https://www.youtube.com/watch?v=SAMPLE00001"},
    {"key": "yt-2", "platform": "youtube", "title": "Budget phone camera test 2026", "url": "https://www.youtube.com/watch?v=SAMPLE00002"},
]

# (post_key, author, text)
COMMENTS = [
    ("ig-1", "glowwithmaya", "Loved this routine, my skin has been so much better since I tried it!"),
    ("ig-1", "priya.k", "Which sunscreen is that? Looks amazing"),
    ("ig-1", "random_user_221", "I don't like this video."),
    ("ig-1", "troll_account_x", "You are so ugly, no skincare can fix that face"),
    ("ig-1", "followboost.daily", "Check out my profile for FREE followers!! www.boostfast.xyz"),
    ("ig-1", "deepa_r", "The lighting in this reel is too dark, couldn't see the texture of the products"),
    ("ig-1", "harini.s", "Semma glow! vera level routine 😍"),
    ("ig-1", "troll_account_x", "Pathetic. Stop posting, nobody cares about you, loser"),
    ("ig-1", "user_8812", "Oh great, another 10-step routine nobody has time for. Yeah right 🙄"),
    ("ig-1", "nisha.beauty", "Thank you for not gatekeeping 🙏"),
    ("ig-1", "crypto_king_2026", "Earn $500 per day from home with crypto, DM me for details"),
    ("ig-1", "anon_9931", "You look like a clown lol 🤡 stupid"),
    ("ig-1", "kavya.m", "Can you do a budget version next time?"),
    ("ig-2", "foodie_vikram", "Bro that kothu parotta looked insane 🔥"),
    ("ig-2", "chennai_eats", "Super video anna, nalla explained"),
    ("ig-2", "troll_account_x", "Fat idiot only knows how to eat, disgusting"),
    ("ig-2", "meh_reviewer", "This was kind of boring honestly"),
    ("ig-2", "local_guide_ram", "You missed the best place in Mylapore, should try Rayar's next time"),
    ("ig-2", "spambot_773", "follow 4 follow?? f4f follow back guaranteed"),
    ("ig-2", "spambot_773", "follow 4 follow?? f4f follow back guaranteed"),
    ("ig-2", "spambot_773", "follow 4 follow?? f4f follow back guaranteed"),
    ("ig-2", "spambot_773", "follow 4 follow?? f4f follow back guaranteed"),
    ("ig-2", "anbu_tamil", "அருமை! நன்றி 🙏"),
    ("ig-2", "karthik_007", "nee oru loosu da, food pathi onnum theriyadhu"),
    ("ig-2", "sam_jokes", "lol I gained 2kg just watching this 😂"),
    ("ig-2", "user_5521", "Mokka video, waste of time"),
    ("ig-2", "harsh_critic", "Audio is too loud when the traffic noise comes in, please fix the mic"),
    ("yt-1", "editor_pro", "Your editing needs improvement, the cuts in the middle feel rushed."),
    ("yt-1", "learnwithme", "This was so helpful, thank you! Subscribed."),
    ("yt-1", "hater_9000", "Worst editor on YouTube. You're a talentless fraud"),
    ("yt-1", "hater_9000", "Unsubscribed. You're a fraud and everyone knows it"),
    ("yt-1", "angry_dude88", "I will find you and make you regret posting this"),
    ("yt-1", "subforsub_99", "sub 4 sub? I subbed already, link in bio"),
    ("yt-1", "colorist_jen", "The colour grading at 4:32 is gorgeous. Which LUT?"),
    ("yt-1", "sarcastic_sam", "Wow, just wow. 30 days to learn what takes 30 minutes. Such genius..."),
    ("yt-1", "pacing_police", "Video is too long, could be 10 minutes shorter"),
    ("yt-1", "rohan_edits", "Mass bro, semma transitions!"),
    ("yt-1", "account_a1", "Delete your channel you worthless clown"),
    ("yt-1", "account_b2", "Delete your channel you worthless clown!!"),
    ("yt-1", "account_c3", "delete your channel, you worthless clown"),
    ("yt-1", "account_d4", "Delete ur channel you worthless clown"),
    ("yt-1", "quiet_viewer", "First"),
    ("yt-1", "wtf_guy", "What the fuck was that ending, I'm crying 😂"),
    ("yt-1", "neutral_nat", "Watched till the end."),
    ("yt-1", "maria_c", "I don't agree with your take on Premiere vs Resolve, Resolve is better for colour."),
    ("yt-2", "techie_arun", "Great comparison, really wanted to see the low light test"),
    ("yt-2", "hater_9000", "Another useless review from a fraud, pathetic"),
    ("yt-2", "budget_buyer", "Thumbnail is misleading, the phone in it isn't even reviewed"),
    ("yt-2", "giveaway_official", "🎁🎁 CONGRATS you won a free iPhone! click the link in my bio to claim 🎁🎁"),
    ("yt-2", "account_e5", "Delete your channel you worthless clown"),
    ("yt-2", "shalini_v", "Romba useful video, thanks!"),
    ("yt-2", "camera_nerd", "Night samples were overexposed, maybe lock exposure next time?"),
    ("yt-2", "troll_account_x", "Stupid ugly idiot, can't even hold a phone"),
    ("yt-2", "dev_kumar", "Underrated channel, keep it up!"),
    ("yt-2", "realist_raj", "Meh. Expected more."),
    ("yt-2", "angry_dude88", "Watch your back"),
    ("yt-2", "joke_master", "My phone camera after watching this: 📸💀 haha"),
    ("yt-2", "selva_tn", "unaku onnum theriyadhu naaye"),
    ("yt-2", "plain_jane", "Which one would you buy for vlogging?"),
    ("yt-2", "promo_codes_4u", "Use promo code SAVE90 at www.cheapdeals.io for 90% off 🔥🔥🔥"),
]


def build_sample(seed: int = 7) -> list[dict]:
    rnd = random.Random(seed)
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    post_base = {p["key"]: now - timedelta(days=12 - i * 3, hours=rnd.randint(0, 10)) for i, p in enumerate(POSTS)}
    rows = []
    burst = {}
    for i, (pk, author, text) in enumerate(COMMENTS):
        base = post_base[pk]
        if author.startswith("account_"):  # cluster posted close together (for the coordination demo)
            ts = burst.setdefault(pk, base + timedelta(hours=5)) + timedelta(minutes=rnd.randint(1, 25))
        elif author == "spambot_773":
            ts = base + timedelta(hours=2, minutes=2 * i % 9)
        else:
            ts = base + timedelta(hours=rnd.randint(0, 70), minutes=rnd.randint(0, 59))
        rows.append({"post_key": pk, "author_id": author, "author_name": author, "text": text,
                     "timestamp": min(ts, now), "external_id": f"sample-{i + 1:03d}"})
    return rows
