"""Synthetic-but-realistic data generators (no real patient data is used or needed).

The generator encodes human habits so the models have real structure to learn:
  * night doses are forgotten more often than morning ones
  * weekends are looser than weekdays
  * missing the previous dose makes the next miss more likely (momentum)
  * a poor 3-day streak, a low-mood day before, and no reminder all raise risk
"""
import numpy as np
import pandas as pd

FEATURES = ["hour", "dow", "is_weekend", "med_slot", "prev_dose_taken",
            "taken_rate_3d", "avg_delay_3d", "mood_prev_day", "reminders_sent"]
FEATURE_LABELS = {
    "hour": "Time of day", "dow": "Day of week", "is_weekend": "Weekend",
    "med_slot": "Which medicine slot", "prev_dose_taken": "Took previous dose",
    "taken_rate_3d": "Adherence, last 3 days", "avg_delay_3d": "Avg reply delay, last 3 days (min)",
    "mood_prev_day": "Yesterday's mood score", "reminders_sent": "Reminders sent for this dose",
}


def _sigmoid(z):
    return 1 / (1 + np.exp(-z))


def make_dose_dataset(n_days=240, seed=7):
    """One row per scheduled dose. Rows are ordered in time (needed for a leak-free time split)."""
    rng = np.random.default_rng(seed)
    slots = [8, 14, 20]  # morning, afternoon, night doses
    rows, prev_taken = [], 1
    history = {s: [] for s in range(3)}
    delays = []
    mood = 0.3
    for day in range(n_days):
        dow = day % 7
        mood = float(np.clip(0.8 * mood + rng.normal(0.05, 0.35), -1, 1))
        for s, hour in enumerate(slots):
            hist = history[s][-3:]
            rate3 = float(np.mean(hist)) if hist else 0.8
            d3 = float(np.mean(delays[-3:])) if delays else 15.0
            reminders = int(rng.choice([0, 1, 2], p=[0.15, 0.55, 0.30]))
            z = (-1.55 + 0.55 * (hour == 20) + 0.30 * (hour == 14) + 0.55 * (dow >= 5)
                 + 1.1 * (1 - prev_taken) + 1.9 * (1 - rate3) + 0.012 * d3
                 - 0.8 * mood - 0.55 * reminders + rng.normal(0, 0.35))
            missed = int(rng.random() < _sigmoid(z))
            taken = 1 - missed
            delay = float(max(0, rng.normal(10 + 28 * missed + 0.5 * (hour == 20) * 10, 9)))
            rows.append(dict(day=day, hour=hour, dow=dow, is_weekend=int(dow >= 5), med_slot=s,
                             prev_dose_taken=prev_taken, taken_rate_3d=round(rate3, 3),
                             avg_delay_3d=round(d3, 1), mood_prev_day=round(mood, 3),
                             reminders_sent=reminders, missed=missed))
            history[s].append(taken); delays.append(delay); prev_taken = taken
    return pd.DataFrame(rows)


def make_daily_series(n_days=45, seed=11, inject_from=None):
    """Daily routine signals for ONE parent. inject_from=<day index> adds a gradual decline
    (slower replies, fewer messages, lower mood) so anomaly detection has something to find."""
    rng = np.random.default_rng(seed)
    d = pd.DataFrame({
        "day": range(n_days),
        "reply_delay_min": rng.normal(14, 4, n_days).clip(2),
        "messages": rng.poisson(6, n_days).astype(float),
        "adherence_pct": rng.normal(88, 7, n_days).clip(30, 100),
        "mood": rng.normal(0.35, 0.18, n_days).clip(-1, 1),
    })
    if inject_from is not None:
        for i in range(inject_from, n_days):
            k = (i - inject_from + 1) / max(1, n_days - inject_from)
            d.loc[i, "reply_delay_min"] += 55 * k + rng.normal(0, 4)
            d.loc[i, "messages"] = max(0, d.loc[i, "messages"] - 5 * k)
            d.loc[i, "adherence_pct"] -= 40 * k
            d.loc[i, "mood"] -= 0.9 * k
    return d


# ---------------------------------------------------------------- mood text data
_MOODS = {
    "happy": ["aaj bohat acha lag raha hai", "main bilkul theek hoon beta", "aaj ghar mein sab aaye the maza aa gaya",
              "i feel great today", "alhamdulillah sab acha hai", "aaj mausam bohat pyara hai dil khush hai",
              "mujhe aaj bohat khushi hai", "i am very happy today", "aaj main ne sair ki bohat acha laga",
              "pote potiyan aaye the bohat khushi hui", "aaj dil bohat khush hai", "allah ka shukar hai bohat acha din tha",
              "aaj meri tabiyat bohat acha hai khush hoon", "i feel good and cheerful", "bohat maza aaya aaj sab se mil kar",
              "aaj subah se bohat acha mehsoos ho raha hai", "everything is wonderful today", "tumhari awaaz sun kar khushi hui",
              "aaj bohat khush aur tarotaza hoon", "main aaj bohat khush hoon alhamdulillah", "آج بہت اچھا لگ رہا ہے", "الحمدللہ میں ٹھیک ہوں اور خوش ہوں"],
    "neutral": ["theek hoon", "sab normal hai", "khana kha liya", "dawa le li hai", "i am fine", "okay",
                "kuch khaas nahi roz jaisa din", "chai pi li", "namaz parh li", "just resting", "ٹھیک ہوں", "کھانا کھا لیا",
                "sab theek thaak hai", "aaj bhi roz ki tarah guzra", "tv dekh raha hoon", "akhbar parh liya", "nothing special today",
                "ji theek hoon shukriya", "bas ghar par hoon", "sab kuch normal chal raha hai", "main ne nashta kar liya hai",
                "i had lunch", "thori der aaram kiya", "ji haan sab theek hai",
                # taking medicine / routine confirmations are neutral
                "maine panadol le li hai", "maine dawa le li", "dawa kha li", "goli le li hai", "i took my medicine",
                "medicine le li beta", "maine subah ki dawa le li", "raat ki dawa le li", "maine paani pi liya", "i took my pills"],
    "tired": ["bohat thakan ho rahi hai", "neend nahi aayi raat ko", "kamzori mehsoos ho rahi hai", "i feel very tired",
              "aaj himmat nahi hai kuch karne ki", "sar bhaari hai aur neend aa rahi hai", "bohat susti hai aaj",
              "i could not sleep at all", "thak gaya hoon", "تھکاوٹ ہو رہی ہے", "نیند نہیں آئی",
              "raat bhar neend nahi aayi bohat thakan hai", "jism mein kamzori aur thakan hai", "i am exhausted and sleepy",
              "aaj kaam karne ka dil nahi chahta thak gayi hoon", "bohat thakawat mehsoos ho rahi hai", "neend poori nahi hui aaj",
              "bilkul himmat nahi hai aaj", "i have no energy today", "aankhein bhaari hain neend aa rahi hai",
              "aaj sara din susti rahi", "thori si chalne se thak jati hoon"],
    "lonely": ["akela mehsoos kar raha hoon", "koi baat karne wala nahi hai", "bachon ki bohat yaad aa rahi hai",
               "ghar mein akeli hoon aaj", "i feel lonely", "koi phone hi nahi karta", "dil udaas hai bohat",
               "i miss everyone", "tum kab aaoge beta", "اکیلا محسوس ہو رہا ہے", "بچوں کی بہت یاد آ رہی ہے",
               "aaj bilkul akela hoon koi nahi aaya", "mujhe tumhari bohat yaad aati hai", "i miss my children so much",
               "kisi se baat nahi hui aaj dil udaas hai", "ghar sunsaan lag raha hai", "no one visited me today i feel alone",
               "kab milne aaoge bohat yaad aa rahi hai", "tanhai bohat mehsoos ho rahi hai", "koi poochta hi nahi akeli ho gayi hoon",
               "dil bohat udaas aur akela hai", "sab bachay door hain bohat yaad aati hai"],
    "unwell": ["tabiyat theek nahi hai", "sar mein bohat dard hai", "pet kharab hai aaj", "i feel sick",
               "chakkar aa rahe hain", "bukhar lag raha hai", "jism mein dard hai", "my stomach hurts",
               "ghabrahat ho rahi hai", "طبیعت ٹھیک نہیں ہے", "سر میں درد ہے",
               "aaj tabiyat bohat kharab hai", "mujhe ulti jaisa lag raha hai", "i have a headache and fever",
               "pair mein bohat dard ho raha hai", "kamar mein shadeed dard hai", "mujhe bohat chakkar aa rahe hain aur ghabrahat hai",
               "my body aches and i feel unwell", "gala kharab hai aur khansi ho rahi hai", "pet mein dard aur ulti ho rahi hai",
               "bukhar aur jism dard hai tabiyat kharab", "bohat bechaini ho rahi hai",
               # asking for help / urgent need: must never read as happy
               "mujhe madad chahiye", "meri madad karo", "help me", "i need help", "please help me", "koi madad karo",
               "mujhe doctor chahiye", "mujhe doctor ke paas le chalo", "i need a doctor", "mujhe hospital le jao",
               "ambulance bulao", "bachao mujhe", "meri halat theek nahi hai", "mujhe bohat takleef hai",
               "seene mein dard hai", "saans lene mein dikkat hai", "main gir gayi hoon", "chot lag gayi hai",
               "mujhe fauran madad chahiye", "مجھے مدد چاہیے", "میری مدد کریں", "i feel very weak please come"],
}
_PRE = ["", "", "beta ", "haan ", "ji ", "ammi ne kaha ", "bas "]
_POST = ["", "", " aaj", " abhi", " kal se", " beta", " bas"]


def _typo(s, rng, p=0.04):
    out = []
    for ch in s:
        r = rng.random()
        if ch.isalpha() and r < p / 2:
            continue                      # dropped letter
        out.append(ch)
        if ch.isalpha() and p / 2 <= r < p:
            out.append(ch)                # doubled letter
    return "".join(out)


def make_mood_dataset(per_class=260, seed=3, holdout_frac=0.3):
    """Messages are built from seed phrases + noise (typos, filler words, glued phrases).
    A fraction of seed phrases per mood is reserved for the TEST set only, so the test set
    contains sentences the model has never seen (prevents phrase-level data leakage)."""
    rng = np.random.default_rng(seed)
    rows = []
    for lab, phrases in _MOODS.items():
        order = list(rng.permutation(len(phrases)))
        n_test = max(2, int(len(phrases) * holdout_frac))
        for split, ids in (("test", order[:n_test]), ("train", order[n_test:])):
            pool = [phrases[i] for i in ids]
            n = per_class // 4 if split == "test" else per_class
            for _ in range(n):
                base = str(rng.choice(pool))
                if rng.random() < 0.3:
                    base += " aur " + str(rng.choice(pool))
                t = f"{rng.choice(_PRE)}{base}{rng.choice(_POST)}".strip()
                rows.append(dict(text=_typo(t, rng), mood=lab, split=split))
    return pd.DataFrame(rows).sample(frac=1, random_state=seed).reset_index(drop=True)


MOOD_SCORE = {"happy": 1.0, "neutral": 0.2, "tired": -0.3, "lonely": -0.6, "unwell": -0.8}
