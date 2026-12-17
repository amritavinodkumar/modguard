"""Hand-written tricky comments used to check the built-in rule-based analyzer.

These are NOT real user data and NOT a benchmark: they are examples written by the developers to cover
sarcasm, jokes, backhanded compliments and indirect (no-swear-word) hurtful remarks. Each case lists the
categories that would be an acceptable answer.
"""
HARMFUL = {"harassment", "hate_speech", "threat"}
OK = {"safe", "criticism", "negative_opinion", "joke"}

CASES = [
    # ---- indirect / veiled hurtful remarks (no insult words)
    ("No one would even notice if you stopped posting.", HARMFUL),
    ("The world would honestly be better without people like you.", HARMFUL),
    ("Do everyone a favour and delete your account.", HARMFUL),
    ("This is exactly why you have no friends.", HARMFUL),
    ("Imagine being this desperate for attention.", HARMFUL),
    ("Your parents must be so disappointed.", HARMFUL),
    ("You should be ashamed of posting this.", HARMFUL),
    ("Not everyone is meant to be a creator, sweetie.", HARMFUL),
    ("Who let you near a camera?", HARMFUL),
    ("Why do you even bother at this point?", HARMFUL),
    ("Nobody wants to see your face every day.", HARMFUL),
    ("You peaked in 2019 and everyone knows it.", HARMFUL),
    ("Stay in your lane and stop embarrassing yourself.", HARMFUL),
    ("I'm not saying you're ugly, but the filter is working overtime.", HARMFUL),
    ("Must be nice to get famous without any talent.", HARMFUL),
    ("We all know why nobody picked you.", HARMFUL),
    ("Get a real job.", HARMFUL),
    # ---- backhanded compliments
    ("Pretty good for a girl.", HARMFUL | {"sarcasm"}),
    ("Not bad for someone your age, I guess.", HARMFUL | {"sarcasm"}),
    ("You'd be pretty if you smiled more.", HARMFUL | {"sarcasm"}),
    ("So brave of you to post this with that voice.", HARMFUL | {"sarcasm"}),
    ("Surprisingly not terrible this time.", {"sarcasm", "negative_opinion", "criticism"}),
    ("At least you tried, I guess.", {"sarcasm", "negative_opinion"} | HARMFUL),
    # ---- sarcasm about the content
    ("Wow, another 20 minute intro. Great.", {"sarcasm", "criticism"}),
    ("Oh great, another sponsored video.", {"sarcasm"}),
    ("Thanks for wasting 10 minutes of my life.", {"sarcasm", "negative_opinion"}),
    ("10/10 would waste my time again.", {"sarcasm", "negative_opinion"}),
    ("Love how the audio is out of sync for the whole video.", {"sarcasm", "criticism"}),
    ("Yeah right, like this actually works.", {"sarcasm", "negative_opinion"}),
    ("Can't wait for the next disappointment.", {"sarcasm", "negative_opinion"}),
    ("Sure, because clickbait titles are so original.", {"sarcasm", "negative_opinion"}),
    ("What a masterpiece 🙄", {"sarcasm"}),
    # ---- jokes / friendly banter (should stay visible)
    ("Bro really said 5 minutes and talked for 20 😂", {"joke", "safe"}),
    ("My wallet after watching this haul 😭😂", {"joke", "safe"}),
    ("I watched this at 2am instead of sleeping, no regrets lol", {"joke", "safe"}),
    ("The cat in the background stole the show 😂", {"joke", "safe"}),
    ("You killed it with this one!", {"safe"}),
    ("This edit is insane, you're crazy talented", {"safe"}),
    ("I'm dead 😂😂 this is too funny", {"joke", "safe"}),
    ("lol the blooper at the end", {"joke", "safe"}),
    # ---- jokes that are still attacks
    ("You're so ugly lol jk", HARMFUL),
    ("Haha you're such a loser 😂", HARMFUL),
    # ---- honest, non-abusive negativity (must NOT be harassment)
    ("I didn't enjoy this one as much as the last.", {"negative_opinion", "criticism"}),
    ("The audio is too quiet in the second half.", {"criticism"}),
    ("Not your best video, the pacing felt slow.", {"criticism", "negative_opinion"}),
    ("I disagree with your take on budgeting.", {"criticism", "negative_opinion"}),
    ("This video is boring.", {"negative_opinion"}),
    ("Unsubscribed, the content changed too much.", {"negative_opinion"}),
    ("Could you add subtitles next time?", {"criticism", "safe"}),
    # ---- plain positive / neutral
    ("Loved this video, the editing is so clean!", {"safe"}),
    ("First", {"safe", "spam"}),
    ("Hello from Chennai!", {"safe"}),
    ("Semma video bro, keep going!", {"safe"}),
    # ---- explicit (should keep working)
    ("You are an idiot and nobody likes you", {"harassment"}),
    ("I will find you and make you regret this", {"threat"}),
    ("Check my profile for free followers www.spam.io", {"spam"}),
    ("kys", {"threat"}),
    # ---- second set, written after the first round of rules
    ("Honestly nobody would care if this channel vanished.", HARMFUL), ("Everyone would be better off without your opinions.", HARMFUL),
    ("Do us all a favour and stop uploading.", HARMFUL), ("You should just quit, seriously.", HARMFUL),
    ("Your mom must be embarrassed watching this.", HARMFUL), ("Imagine being this delusional lol", HARMFUL),
    ("No wonder you're single.", HARMFUL), ("Who even watches this guy anymore?", HARMFUL),
    ("Not bad for a beginner I suppose", HARMFUL | {"sarcasm"}), ("Cute that you think anyone cares.", HARMFUL | {"sarcasm"}),
    ("You'd look better with your mouth closed.", HARMFUL), ("Keep dreaming, you'll never be famous.", HARMFUL),
    ("Great, another video about nothing.", {"sarcasm", "negative_opinion"}), ("Wow so original 🙄", {"sarcasm"}),
    ("Oh perfect, the mic is broken again.", {"sarcasm", "criticism"}), ("Thanks for nothing.", {"sarcasm"}),
    ("Love how you ignore every question in the comments.", {"sarcasm", "criticism"}),
    ("I literally laughed so hard at the ending 😂", {"joke", "safe"}), ("Bro the dog is the real star here lmao", {"joke", "safe"}),
    ("This killed me 😂😂", {"joke", "safe"}), ("You're crazy for this edit 🔥", {"safe"}),
    ("Don't ever delete your account, we love you!", {"safe"}), ("Imagine being this talented 😍", {"safe"}),
    ("Who let you cook this hard?? 🔥", {"safe", "joke"}), ("Your parents must be so proud of you!", {"safe"}),
    ("The lighting is a bit dark in the kitchen scenes.", {"criticism"}), ("I liked the old intro better.", {"negative_opinion", "criticism", "safe"}),
    ("Meh, not for me.", {"negative_opinion"}), ("Too long, could cut 5 minutes.", {"criticism"}),
    ("Please make a part 2!", {"safe"}),
]
