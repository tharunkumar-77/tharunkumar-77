#!/usr/bin/env python3
"""Build a compact animated LeetCode card from real public profile data.

Run: python scripts/leetcode_live.py
Never invents solved counts. A failed LeetCode query leaves the last card untouched.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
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
README = ROOT / "README.md"
IMAGE_URL = (
    "https://raw.githubusercontent.com/tharunkumar-77/"
    "tharunkumar-77/main/assets/leetcode/leetcode-ocean-blue.gif"
)
IMAGE_REF = re.compile(
    r"(?:\./assets/leetcode/leetcode-ocean-blue\.gif"
    r"|https://raw\.githubusercontent\.com/tharunkumar-77/"
    r"tharunkumar-77/main/assets/leetcode/leetcode-ocean-blue\.gif)"
    r"(?:\?v=[0-9a-f]{12})?"
)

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
            # Reject incomplete responses instead of blanking an existing heatmap.
            if not isinstance(raw_calendar, str) or not raw_calendar.strip():
                raise RuntimeError("LeetCode submission calendar is unavailable")
            entries = json.loads(raw_calendar)
            if not isinstance(entries, dict):
                raise RuntimeError("Malformed LeetCode submission calendar")
            calendar = {datetime.fromtimestamp(int(ts), tz=timezone.utc).date().isoformat():
                        max(0, int(value)) for ts, value in entries.items()}
            today_utc = datetime.now(timezone.utc).date()
            # No fabricated counts or arbitrary timestamps in the snapshot.
            return {
                "username": USERNAME,
                "total": total,
                "easy": counts["easy"],
                "medium": counts["medium"],
                "hard": counts["hard"],
                "calendar": calendar,
                "theme": "ocean-blue-v2",
                # Refresh the rolling 52-week grid on weekly boundaries.
                "week_ending": (
                    today_utc + timedelta(days=(5 - today_utc.weekday()) % 7)
                ).isoformat(),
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
    img = Image.new("RGB", (WIDTH, HEIGHT), (8, 19, 38))
    d = ImageDraw.Draw(img)
    bg = (8, 19, 38)
    edge = (42, 122, 204)
    d.rounded_rectangle((2, 2, WIDTH - 3, HEIGHT - 3), radius=17, fill=bg, outline=edge, width=2)
    d.rounded_rectangle((12, 12, WIDTH - 13, HEIGHT - 13), radius=13, outline=(19, 51, 86), width=1)

    # Subtle orbiting light and decorative pixels.
    position = 18 + (frame / 17) * (WIDTH - 36)
    d.rounded_rectangle((int(position) - 18, 2, int(position) + 18, 4), radius=2, fill=(64, 176, 248))
    for n in range(17):
        x = 32 + (n * 89) % 466
        y = 14 + (n * 29) % 18
        brightness = 0.23 + 0.6 * (0.5 + 0.5 * math.sin(frame * 0.43 + n * 1.5))
        d.rectangle((x, y, x + 1, y + 1), fill=color_blend(bg, (83, 189, 250), brightness))

    d.text((26, 18), "LEETCODE / STATS", font=font(16, True), fill=(191, 229, 255))
    d.text((344, 20), "AUTO SYNC", font=font(11, True), fill=(133, 188, 225))
    pulse = 0.5 + 0.5 * math.sin(frame / 18 * math.pi * 2)
    d.ellipse((495, 20, 506, 31), fill=color_blend((21, 57, 101), (107, 223, 255), pulse))
    d.line((26, 49, 504, 49), fill=(42, 83, 129), width=1)

    # Genuine distinct accepted-problem totals, no artificial ticking count.
    d.text((27, 56), str(data["total"]), font=font(46, True), fill=(221, 241, 255))
    d.text((29, 109), "PROBLEMS SOLVED", font=font(10, True), fill=(136, 190, 232))
    d.text((29, 128), "@Tharun_kumar07", font=font(10), fill=(112, 158, 194))

    for i, (label, value, hue) in enumerate([
        ("EASY", data["easy"], (50, 213, 218)),
        ("MEDIUM", data["medium"], (75, 162, 245)),
        ("HARD", data["hard"], (47, 109, 229)),
    ]):
        y = 65 + i * 29
        d.text((207, y), label, font=font(11, True), fill=(171, 208, 237))
        d.text((458, y), str(value), font=font(12, True), fill=(220, 242, 255))
        d.rounded_rectangle((278, y + 3, 440, y + 10), radius=4, fill=(25, 53, 84))
        share = min(1.0, value / max(data["total"], 1))
        animated = min(1.0, (frame + 4) / 10)
        amount = int(162 * share * animated)
        if amount:
            d.rounded_rectangle((278, y + 3, 278 + max(5, amount), y + 10), radius=3, fill=hue)

    d.line((26, 159, 504, 159), fill=(34, 82, 134), width=1)
    d.text((27, 167), "SUBMISSION ACTIVITY  /  LAST 52 WEEKS", font=font(11, True), fill=(148, 201, 237))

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
                fill = (15, 31, 50)
            else:
                pal = [(20, 44, 73), (20, 84, 145), (24, 124, 207), (54, 173, 244), (125, 215, 255)]
                fill = pal[min(4, count if count < 4 else 4)]
            # A little glimmer moves across existing activity, without inventing activity.
            if count > 0 and abs(week - (frame * 3 % 52)) <= 1:
                fill = color_blend(fill, (200, 238, 255), .26)
            x = 29 + week * (tile + gap)
            y = 188 + day * (tile + 2)
            d.rounded_rectangle((x, y, x + tile, y + tile), radius=1, fill=fill)

    d.text((457, 189), "LESS", font=font(9), fill=(126, 170, 210))
    for i, c in enumerate([(20, 44, 73), (20, 84, 145), (24, 124, 207), (54, 173, 244), (125, 215, 255)]):
        d.rectangle((455 + i * 10, 206, 461 + i * 10, 213), fill=c)
    return img

def main():
    data = fetch_data()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    stats_path = OUTPUT / "stats.json"
    target = OUTPUT / "leetcode-ocean-blue.gif"
    snapshot = json.dumps(data, sort_keys=True, separators=(",", ":"))

    # Every genuine data change gets a new README image URL. This avoids
    # serving an older GIF from the GitHub image proxy's cache.
    digest = hashlib.sha256(snapshot.encode("utf-8")).hexdigest()[:12]
    image_url = f"{IMAGE_URL}?v={digest}"
    before = README.read_text(encoding="utf-8")
    after, replacements = IMAGE_REF.subn(image_url, before)
    if replacements != 1:
        raise RuntimeError(f"Expected one LeetCode image reference; found {replacements}")

    old_snapshot = stats_path.read_text(encoding="utf-8").strip() if stats_path.exists() else None
    stats_changed = old_snapshot != snapshot or not target.is_file()
    readme_changed = before != after
    if not stats_changed and not readme_changed:
        print(f"LeetCode stats unchanged: {data['total']} solved. No commit needed.")
        return

    if stats_changed:
        frames = [render_frame(data, n) for n in range(18)]
        frames[0].save(
            target, format="GIF", save_all=True, append_images=frames[1:],
            duration=110, loop=0, optimize=True, disposal=2,
        )
        stats_path.write_text(snapshot + "\n", encoding="utf-8")
        print(f"Updated animated GIF from LeetCode: {data['total']} solved "
              f"({data['easy']} easy, {data['medium']} medium, {data['hard']} hard).")
        print(f"Output: {target} ({target.stat().st_size} bytes)")
    if readme_changed:
        README.write_text(after, encoding="utf-8")
        print(f"Updated README GIF URL: v={digest}")

if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
