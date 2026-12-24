"""Prints made-up chats and projects as SQL for the app's own database, so a simulator with no computer to pair with has something to show.
Only for the pictures the phone workflow takes: python sample.py | sqlite3 <the app's jarvis.db>"""
import time

NOW = time.time()
PROJECTS = {"garden-site": "Garden site", "physics-notes": "Physics notes", "weekend-trips": "Weekend trips"}
TALK = [("Plan two days in the hills", "Here is a plan that leaves room to rest.\n\n**Day 1**\n\n- Waterfall walk in the morning\n- Lunch in the old town\n- Sunset from the viewpoint\n\n**Day 2**\n\n1. Coffee estate tour at 9\n2. Drive home by 3"),
        ("What should I pack?", "Pack light: a rain jacket, good shoes, a water bottle and a power bank. The estate paths are muddy after rain, so bring a second pair of socks.\n\n```\nweather --days 2 hills\n```\n\n| Day | High | Rain |\n|---|---|---|\n| Saturday | 24 | 40% |\n| Sunday | 26 | 10% |"),
        ("Remind me on Friday evening", "I can remind you here. What time suits you?")]
TITLES = ["Two days in the hills", "Explain torque simply", "Footer looks wrong on small screens", "Birthday message for Dad", "A very long title that does not fit on one line of the list, however wide the list is", "Lab report outline",
          "Compare two laptops", "Dinner with what is in the fridge", "Watering schedule", "Practice questions on rotation", "Rewrite this paragraph", "Which train is faster?"]


def text(value) -> str:
    return "'" + str(value).replace("'", "''") + "'"


print("BEGIN;")
for key, name in PROJECTS.items():
    print(f"INSERT OR REPLACE INTO projects (key, name) VALUES ({text(key)}, {text(name)});")
for n in range(60):
    key = ("weekend-trips", "physics-notes", "garden-site", "")[n % 4]
    updated = NOW - n * 9 * 3600 - 60
    print("INSERT INTO chats (id, home, title, updated, project, older, source) VALUES "
          f"('sample-{n}', 'phone', {text(TITLES[n % len(TITLES)])}, {updated}, {text(key)}, {int(n >= 40)}, {text('ChatGPT' if n >= 40 else '')});")
    for i, (asked, answered) in enumerate(TALK[:3 if n == 0 else 1]):
        for role, words, at in (("user", asked, 2 * i), ("assistant", answered, 2 * i + 1)):
            print(f"INSERT INTO messages (chat, n, role, text, at, status) VALUES ('sample-{n}', {at}, '{role}', {text(words)}, {updated}, 'done');")
print("COMMIT;")
