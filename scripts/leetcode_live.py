#!/usr/bin/env python3
"""Build a compact animated LeetCode card from real public profile data.

Run: python scripts/leetcode_live.py
Never invents solved counts. A failed LeetCode query leaves the last card untouched.
"""
from __future__ import annotations

import json
import math
import os
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import requests
from PIL import Image, ImageDraw, ImageFont

USERNAME = "Tharun_kumar07"
GRAPHQL_URL = "https://leetcode.com/graphql/"
QUERY = """
query profile($username: String!) {
  matchedUser(username: $username) {
    submitStatsGlobal {
      acSubmissionNum { difficulty count }
    }
    userCalendar {
      submissionCalendar
    }
  }
}
"""
ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "assets" / "leetcode"
WIDTH, HEIGHT = 530, 242

def fetch_data():
    session = requests.Session()
    session.headers.update({
        "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36",
        "Accept": "application/json",
        "Content-Type": "application/json",
        "Origin": "https://leetcode.com",
        "Referer": "https://leetcode.com/",
    })
    payload = {"query": QUERY, "variables": {"username": USERNAME}}
    problems = []
    for attempt in range(3):
        try:
            response = session.post(GRAPHQL_URL, json=payload, timeout=20)
            response.raise_for_status()
            answer = response.json()
            if answer.get("errors"):
                raise RuntimeError("LeetCode GraphQL errors: " + str(answer["errors"])[:300])
            person = (answer.get("data") or {}).get("matchedUser")
            if not person:
                raise RuntimeError("LeetCode profile missing or hidden")
            stats = ((person.get("submitStatsGlobal") or {}).get("acSubmissionNum") or [])
            counts = {str(x["difficulty"]).lower(): int(x["count"]) for x in stats}
            if not all(k in counts for k in ("easy", "medium", "hard")):
                raise RuntimeError("LeetCode did not return counts for all difficulties")
            total = int(counts.get("all", sum(counts[k] for k in ("easy", "medium", "hard"))))
            if total < sum(counts[k] for k in ("easy", "medium", "hard")):
                raise RuntimeError("Inconsistent solved counts from LeetCode")
            raw_calendar = (person.get("userCalendar") or {}).get("submissionCalendar")
            calendar = {}
            if isinstance(raw_calendar, str) and raw_calendar.strip():
                entries = json.loads(raw_calendar)
                calendar = {datetime.fromtimestamp(int(ts), tz=timezone.utc).date().isoformat():
                            max(0, int(value)) for ts, value in entries.items()}
            # No fabricated stats, no timestamps in the snapshot: avoid empty update commits.
            return {
                "username": USERNAME,
                "total": total,
                "easy": counts["easy"],
                "medium": counts["medium"],
                "hard": counts["hard"],
                "calendar": calendar,
            }
        except Exception as exc:
            problems.append(f"attempt {attempt + 1}: {exc}")
            if attempt < 2:
                time.sleep(4 * (attempt + 1))
    raise RuntimeError("Could not fetch LeetCode statistics; preserving previous card.\n" + "\n".join(problems))

def font(size, bold=False):
    names = ([
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "C:/Windows/Fonts/arialbd.ttf",
    ] if bold else [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "C:/Windows/Fonts/arial.ttf",
    ])
    for name in names:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    return ImageFont.load_default()

def color_blend(a, b, k):
    return tuple(int(a[i] + (b[i] - a[i]) * k) for i in range(3))

def render_frame(data, frame):
    img = Image.new("RGB", (WIDTH, HEIGHT), (17, 10, 30))
    d = ImageDraw.Draw(img)
    bg = (17, 10, 30)
    edge = (94, 49, 126)
    d.rounded_rectangle((2, 2, WIDTH - 3, HEIGHT - 3), radius=17, fill=bg, outline=edge, width=2)
    d.rounded_rectangle((12, 12, WIDTH - 13, HEIGHT - 13), radius=13, outline=(44, 28, 66), width=1)

    # Subtle orbiting light and decorative pixels.
    position = 18 + (frame / 17) * (WIDTH - 36)
    d.rounded_rectangle((int(position) - 18, 2, int(position) + 18, 4), radius=2, fill=(198, 118, 247))
    for n in range(17):
        x = 32 + (n * 89) % 466
        y = 14 + (n * 29) % 18
        brightness = 0.23 + 0.6 * (0.5 + 0.5 * math.sin(frame * 0.43 + n * 1.5))
        d.rectangle((x, y, x + 1, y + 1), fill=color_blend(bg, (201, 133, 245), brightness))

    d.text((26, 18), "LEETCODE / LIVE", font=font(16, True), fill=(231, 188, 255))
    d.text((344, 20), "AUTO SYNC", font=font(11, True), fill=(172, 127, 200))
    pulse = 0.5 + 0.5 * math.sin(frame / 18 * math.pi * 2)
    d.ellipse((495, 20, 506, 31), fill=color_blend((71, 42, 92), (215, 139, 255), pulse))
    d.line((26, 49, 504, 49), fill=(70, 41, 94), width=1)

    # Genuine distinct accepted-problem totals, no artificial ticking count.
    d.text((27, 56), str(data["total"]), font=font(46, True), fill=(244, 220, 255))
    d.text((29, 109), "PROBLEMS SOLVED", font=font(10, True), fill=(181, 143, 211))
    d.text((29, 128), "@Tharun_kumar07", font=font(10), fill=(138, 115, 166))

    for i, (label, value, hue) in enumerate([
        ("EASY", data["easy"], (107, 222, 180)),
        ("MEDIUM", data["medium"], (228, 169, 110)),
        ("HARD", data["hard"], (241, 118, 170)),
    ]):
        y = 65 + i * 29
        d.text((207, y), label, font=font(11, True), fill=(210, 190, 227))
        d.text((458, y), str(value), font=font(12, True), fill=(242, 215, 255))
        d.rounded_rectangle((278, y + 3, 440, y + 10), radius=4, fill=(48, 31, 65))
        share = min(1.0, value / max(data["total"], 1))
        animated = min(1.0, (frame + 4) / 10)
        amount = int(162 * share * animated)
        if amount:
            d.rounded_rectangle((278, y + 3, 278 + max(5, amount), y + 10), radius=3, fill=hue)

    d.line((26, 159, 504, 159), fill=(69, 43, 93), width=1)
    d.text((27, 167), "SUBMISSION ACTIVITY  /  LAST 52 WEEKS", font=font(11, True), fill=(188, 154, 212))

    calendar = data.get("calendar") or {}
    # Exactly 52 full Sunday-Saturday weeks; columns progress left to right.
    today = datetime.now(timezone.utc).date()
    end = today + timedelta(days=(5 - today.weekday()) % 7)
    start = end - timedelta(days=363)
    tile, gap = 5, 3
    for week in range(52):
        for day in range(7):
            current = start + timedelta(days=week * 7 + day)
            count = calendar.get(current.isoformat(), 0)
            if current > today:
                fill = (30, 20, 41)
            else:
                pal = [(45, 32, 58), (89, 47, 119), (130, 67, 171), (173, 93, 213), (222, 157, 247)]
                fill = pal[min(4, count if count < 4 else 4)]
            # A little glimmer moves across existing activity, without inventing activity.
            if count > 0 and abs(week - (frame * 3 % 52)) <= 1:
                fill = color_blend(fill, (244, 205, 255), .26)
            x = 29 + week * (tile + gap)
            y = 188 + day * (tile + 2)
            d.rounded_rectangle((x, y, x + tile, y + tile), radius=1, fill=fill)

    d.text((457, 189), "LESS", font=font(9), fill=(134, 111, 161))
    for i, c in enumerate([(45, 32, 58), (89, 47, 119), (130, 67, 171), (173, 93, 213), (222, 157, 247)]):
        d.rectangle((455 + i * 10, 206, 461 + i * 10, 213), fill=c)
    return img

def main():
    data = fetch_data()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    stats_path = OUTPUT / "stats.json"
    target = OUTPUT / "leetcode-live.gif"
    snapshot = json.dumps(data, sort_keys=True, separators=(",", ":"))
    if target.is_file() and stats_path.is_file() and stats_path.read_text().strip() == snapshot:
        print("Stats unchanged. Existing animated GIF is up to date.")
        return
    frames = [render_frame(data, n) for n in range(18)]
    frames[0].save(
        target, format="GIF", save_all=True, append_images=frames[1:],
        duration=110, loop=0, optimize=True, disposal=2,
    )
    stats_path.write_text(snapshot + "\n", encoding="utf-8")
    print(f"Generated animated GIF from real LeetCode data: {data['total']} solved "
          f"({data['easy']} easy, {data['medium']} medium, {data['hard']} hard).")
    print(f"Output: {target} ({target.stat().st_size} bytes)")

if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
