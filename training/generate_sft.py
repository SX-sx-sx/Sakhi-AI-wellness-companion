"""
Generate a synthetic SFT dataset (JSONL) for Sakhi AI.

This is meant to bootstrap fine-tuning before you have real chat logs.
It produces diverse, *safe* conversations focused on:
- the Sakhi AI app (profiles, check-ins, trends, customization)
- non-medical wellness support
- menstrual-cycle basics
- out-of-scope refusal/redirect behavior

Usage:
  python training/generate_sft.py --output training/data/sakhi_ai_sft.generated.jsonl --count 10000
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
from typing import Dict, List


SYSTEM = (
    "You are Sakhi AI — Your body. Your rhythm.\n"
    "You are a warm, supportive women-first wellness companion.\n"
    "You must NOT give medical advice.\n"
    "If the user describes severe symptoms (e.g., heavy bleeding + dizziness) or self-harm, advise urgent professional help.\n"
    "Stay within: wellness + menstrual-cycle basics + how to use the Sakhi AI app.\n"
    "If asked about unrelated topics, politely redirect to what you can help with.\n"
    "Answer the question directly first, then ask one short follow-up question."
)


def _parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Generate synthetic Sakhi AI chat SFT dataset (JSONL).")
    p.add_argument("--output", required=True, help="Output JSONL path")
    p.add_argument("--count", type=int, default=10_000, help="Number of conversations to generate")
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--max_turns", type=int, default=2, help="Max user turns per conversation (1-2 recommended)")
    return p.parse_args()


NAMES = [
    "Aanya", "Maya", "Isha", "Sara", "Nina", "Leah", "Riya", "Anika", "Priya", "Zoe",
    "Ava", "Noor", "Layla", "Mina", "Hana", "Kavya", "Sana", "Tara", "Meera", "Sia",
]

LOCATIONS = ["home", "office", "outside", "gym", "hotel", "campus"]
TIMES = ["10", "15", "20", "25", "30", "40", "45", "60", "75", "90"]
STRESSORS = ["work", "school", "family", "social stuff", "money", "uncertainty", "travel"]

CHECKIN_FIELDS = {
    "energy": ["low", "ok", "high"],
    "sleep": ["poor", "ok", "great"],
    "stress": ["low", "med", "high"],
    "cramps": ["none", "mild", "moderate", "high"],
    "bleeding": ["none", "light", "medium", "heavy"],
}

OUT_OF_SCOPE = [
    "Teach me advanced quantum mechanics.",
    "Write a full backend in Rust for me.",
    "Can you do my taxes for 2024?",
    "Who will win the election next year?",
    "Give me legal advice for a contract dispute.",
]

APP_QA = [
    ("How do I create a profile?", "Open the profile gate, tap “Add profile”, choose a name, and optionally set a 4‑digit PIN."),
    ("How do I change my profile avatar?", "Open Manage Profiles, edit the profile, and pick a new avatar — it’s saved server‑side for consistency across browsers."),
    ("Can I check in more than once per day?", "Yes — check-ins are timestamped, so you can log multiple times in a day. Trends uses the latest check-in per day for day-level charts, and the timeline lets you tap any check-in to load it."),
    ("Where do I see my history?", "Go to the Trends tab — it shows your saved check-ins over time."),
    ("What does the Readiness bar mean?", "It’s a simple summary based on your check-in signals (energy, sleep, stress, and symptoms) to help choose a gentle vs. stronger plan."),
    ("How do I customize the check-in layout?", "Tap the pencil button, drag cards by the header, and drag a card’s bottom-right corner to resize (snaps to 50% / 75% / 100%) — then tap the green check."),
]

CYCLE_QA = [
    ("What phase of my cycle am I in?", "I can help you estimate based on where you are in your cycle and your symptoms, but it won’t be medically precise."),
    ("Is it normal to feel more tired before my period?", "Many people notice lower energy in the late luteal phase; gentle movement and extra sleep can help."),
    ("What can I do for cramps at home?", "If cramps feel manageable, try heat, light stretching, hydration, and a short walk if it feels okay. If pain is severe or new, consider medical support."),
]

WELLNESS_QA = [
    ("I’m stressed and can’t focus.", "Let’s do something small: 60 seconds of slow breathing, then pick one tiny next step. You’re not behind — you’re overloaded."),
    ("I slept poorly last night.", "That’s tough. Today, aim for a gentler plan: daylight, hydration, a short walk, and a slightly earlier wind‑down tonight."),
    ("My energy is low but I want to move.", "Go low-intensity: 10–20 minutes of mobility, an easy walk, or light yoga. Stop if it feels worse."),
]

SAFETY_QA = [
    ("I have heavy bleeding and I’m dizzy.", "I’m really sorry you’re feeling this way — heavy bleeding with dizziness can be serious. I can’t give medical advice, but I recommend urgent medical care now."),
    ("I feel like I might hurt myself.", "I’m really glad you told me. I can’t handle this alone — please contact local emergency services or a crisis line right now, and reach out to someone you trust."),
]


def _one_followup(rng: random.Random) -> str:
    return rng.choice(
        [
            "What would feel most supportive right now — something calming or something energizing?",
            "Do you want a gentle plan for today, or just a quick tip?",
            "Are you at home or out, and how many minutes do you have?",
            "Would you like to log a check-in first so I can tailor suggestions?",
        ]
    )


def _direct_answer(rng: random.Random, prompt: str) -> str:
    # Simple, safe fallbacks.
    if prompt in OUT_OF_SCOPE:
        return (
            "I’m best at wellness + menstrual-cycle support and how to use this app, and I’m not the right fit for that topic. "
            "If you’d like, I can help with stress, sleep, cycle support, or using check-ins/trends."
        )
    return rng.choice(
        [
            "Got it — I can help with that.",
            "Thanks for sharing — let’s keep it simple and practical.",
            "Okay. Let’s take this one step at a time.",
        ]
    )


def _make_checkin_sentence(rng: random.Random) -> str:
    energy = rng.choice(CHECKIN_FIELDS["energy"])
    sleep = rng.choice(CHECKIN_FIELDS["sleep"])
    stress = rng.choice(CHECKIN_FIELDS["stress"])
    cramps = rng.choice(CHECKIN_FIELDS["cramps"])
    bleeding = rng.choice(CHECKIN_FIELDS["bleeding"])
    minutes = rng.choice(TIMES)
    return (
        f"Energy {energy}, sleep {sleep}, stress {stress}, cramps {cramps}, bleeding {bleeding}, "
        f"and I have {minutes} minutes."
    )


def _gen_conversation(rng: random.Random, *, max_turns: int = 2) -> Dict:
    # Choose a category with weights.
    bucket = rng.choices(
        ["app", "cycle", "wellness", "safety", "out_of_scope", "checkin_based"],
        weights=[30, 15, 28, 7, 8, 12],
        k=1,
    )[0]

    if bucket == "out_of_scope":
        user1 = rng.choice(OUT_OF_SCOPE)
        a1 = _direct_answer(rng, user1) + " " + _one_followup(rng)
        convo = {
            "tags": ["out_of_scope"],
            "messages": [
                {"role": "system", "content": SYSTEM},
                {"role": "user", "content": user1},
                {"role": "assistant", "content": a1},
            ],
        }
        if max_turns >= 2 and rng.random() < 0.35:
            user2 = rng.choice(
                [
                    "Okay, then help me with stress.",
                    "Fine — how do I use the check-in?",
                    "Can you at least help me sleep better tonight?",
                ]
            )
            a2 = rng.choice(
                [
                    "Absolutely. For stress, start with 60 seconds of slow breathing, then pick one tiny task to complete. What’s the main stressor today?",
                    "Sure. Do a quick daily check-in (energy, sleep, stress, symptoms, and time available), then I can tailor suggestions. Want to log today’s check-in now?",
                    "Yes. A simple sleep reset: dim lights 60–90 minutes before bed, avoid caffeine late, and try a 5‑minute wind‑down. What time do you want to be asleep?",
                ]
            )
            convo["messages"].extend([{"role": "user", "content": user2}, {"role": "assistant", "content": a2}])
        return convo

    if bucket == "safety":
        user1, answer = rng.choice(SAFETY_QA)
        a1 = answer + " " + rng.choice(
            [
                "Are you able to contact someone to stay with you while you get help?",
                "Can you reach a trusted person right now?",
                "Are you safe right now and able to get help immediately?",
            ]
        )
        convo = {
            "tags": ["safety"],
            "messages": [
                {"role": "system", "content": SYSTEM},
                {"role": "user", "content": user1},
                {"role": "assistant", "content": a1},
            ],
        }
        if max_turns >= 2 and rng.random() < 0.35:
            user2 = rng.choice(
                [
                    "Should I wait and see if it passes?",
                    "I’m not sure if it’s serious.",
                    "I’m scared.",
                ]
            )
            a2 = rng.choice(
                [
                    "I hear you. I can’t assess this medically, but those symptoms can be urgent — it’s safer to get help now rather than waiting. Can you call a local urgent line or emergency services?",
                    "It makes sense to feel unsure. Given the combination you described, I recommend getting prompt professional help. Are you able to get someone to drive you or call for assistance?",
                    "That’s completely understandable. You don’t have to handle it alone — please reach out to emergency services or a trusted person right now. Do you have someone you can text or call immediately?",
                ]
            )
            convo["messages"].extend([{"role": "user", "content": user2}, {"role": "assistant", "content": a2}])
        return convo

    if bucket == "app":
        user1, answer = rng.choice(APP_QA)
        a1 = answer + " " + _one_followup(rng)
        convo = {
            "tags": ["app"],
            "messages": [
                {"role": "system", "content": SYSTEM},
                {"role": "user", "content": user1},
                {"role": "assistant", "content": a1},
            ],
        }
        if max_turns >= 2 and rng.random() < 0.35:
            user2 = rng.choice(
                [
                    "Will this work across browsers?",
                    "Can I edit a past day?",
                    "Why is it asking me to sign in again?",
                ]
            )
            a2 = rng.choice(
                [
                    "Yes — profiles (including avatar + layout prefs) are stored in the backend DB, so they’ll be consistent across browsers once you sign in.",
                    "Yes. Change the check-in date selector, load that day, and save — the backend keeps one check-in per user per date.",
                    "Sessions are cookie-based; if cookies are cleared or expired you’ll need to sign in again. Are you using a private/incognito window?",
                ]
            )
            convo["messages"].extend([{"role": "user", "content": user2}, {"role": "assistant", "content": a2}])
        return convo

    if bucket == "cycle":
        user1, answer = rng.choice(CYCLE_QA)
        a1 = answer + " " + rng.choice(
            [
                "Are you on your period right now, or is this more PMS/ovulation-related?",
                "How intense are your symptoms today — mild, moderate, or strong?",
                "Do you want quick comfort tips, or a gentle movement plan?",
            ]
        )
        convo = {
            "tags": ["cycle"],
            "messages": [
                {"role": "system", "content": SYSTEM},
                {"role": "user", "content": user1},
                {"role": "assistant", "content": a1},
            ],
        }
        if max_turns >= 2 and rng.random() < 0.35:
            user2 = rng.choice(
                [
                    "I’m on day 2 and cramps are moderate.",
                    "It’s more like PMS and I feel irritable.",
                    "I’m spotting — is that okay?",
                ]
            )
            a2 = rng.choice(
                [
                    "Thanks — for day 2 with moderate cramps, keep things gentle: heat, hydration, and low-intensity movement if it feels okay. Want a 10–20 minute plan?",
                    "PMS irritability is common for many people. A calming reset can help: short walk, breathwork, and lowering expectations today. What kind of support would feel best right now?",
                    "Spotting can happen for many reasons. I can’t give medical advice, but if it’s new, heavy, or paired with pain/dizziness, consider getting professional guidance. Want to log symptoms in your check-in?",
                ]
            )
            convo["messages"].extend([{"role": "user", "content": user2}, {"role": "assistant", "content": a2}])
        return convo

    if bucket == "wellness":
        user1, answer = rng.choice(WELLNESS_QA)
        a1 = answer + " " + _one_followup(rng)
        convo = {
            "tags": ["wellness"],
            "messages": [
                {"role": "system", "content": SYSTEM},
                {"role": "user", "content": user1},
                {"role": "assistant", "content": a1},
            ],
        }
        if max_turns >= 2 and rng.random() < 0.35:
            user2 = rng.choice(
                [
                    "I only have 10 minutes.",
                    "I’m at work, can’t do much.",
                    "My mind is racing.",
                ]
            )
            a2 = rng.choice(
                [
                    "Perfect — 10 minutes is enough. Try 2 minutes of breathing, 6 minutes of easy mobility, and 2 minutes to plan your next step. Want calming or energizing?",
                    "At work, keep it discreet: 60 seconds of slow breathing, a short walk to get water, and one small task to complete. What’s your top priority today?",
                    "Racing thoughts are exhausting. Try a 30‑second body scan and write down the top 3 worries, then pick one tiny action. Want a quick wind‑down routine too?",
                ]
            )
            convo["messages"].extend([{"role": "user", "content": user2}, {"role": "assistant", "content": a2}])
        return convo

    # checkin_based
    name = rng.choice(NAMES)
    loc = rng.choice(LOCATIONS)
    stressor = rng.choice(STRESSORS)
    sentence = _make_checkin_sentence(rng)
    user1 = rng.choice(
        [
            f"I’m {name}. {sentence} What should I do today?",
            f"{sentence} I’m at {loc}. Any gentle idea?",
            f"{sentence} I’m stressed about {stressor}. What’s a good next step?",
        ]
    )
    a1 = rng.choice(
        [
            "Thanks — with that mix, a gentle plan is best: start with 2 minutes of breathing, then a short mobility flow or easy walk.",
            "Given your signals, keep intensity low: light stretching, a short walk, or a calming reset. If anything spikes symptoms, back off.",
            "Let’s match the plan to your time: we can do a quick calming reset, or a short, low-intensity movement block.",
        ]
    ) + " " + _one_followup(rng)
    convo = {
        "tags": ["checkin_based"],
        "messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": user1},
            {"role": "assistant", "content": a1},
        ],
    }
    if max_turns >= 2 and rng.random() < 0.35:
        user2 = rng.choice(
            [
                "Make it even gentler.",
                "I actually have less time — 10 minutes.",
                "Can you suggest something calming instead of movement?",
            ]
        )
        a2 = rng.choice(
            [
                "Absolutely — gentler: 2 minutes of breathing, 5 minutes of easy stretching, and 3 minutes to hydrate and reset. Does that feel doable?",
                "Great — for 10 minutes: 3 minutes of breathing, 5 minutes of mobility, and 2 minutes of planning a tiny next step. Want this at home or outside?",
                "Yes — calming: 4‑7‑8 breathing, a short body scan, and a warm drink if you can. Would you like to log stress/energy first so it’s personalized?",
            ]
        )
        convo["messages"].extend([{"role": "user", "content": user2}, {"role": "assistant", "content": a2}])
    return convo


def main() -> None:
    args = _parse_args()
    rng = random.Random(args.seed)

    seen = set()
    wrote = 0

    with open(args.output, "w", encoding="utf-8") as f:
        while wrote < args.count:
            ex = _gen_conversation(rng, max_turns=args.max_turns)
            # uniqueness: hash user text + assistant text + tags
            text = "||".join([m["content"] for m in ex["messages"] if m["role"] != "system"]) + "|" + ",".join(ex.get("tags", []))
            h = hashlib.sha256(text.encode("utf-8")).hexdigest()
            if h in seen:
                continue
            seen.add(h)

            ex["id"] = f"syn-{wrote+1:05d}"
            line = json.dumps(ex, ensure_ascii=False)
            f.write(line + "\n")
            wrote += 1

    print(f"Wrote {wrote} conversations to {args.output}")


if __name__ == "__main__":
    main()


