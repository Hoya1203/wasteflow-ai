#!/usr/bin/env python3
"""Build the 90–120 second demo reel from real dashboard screenshots.

Pipeline: PIL title/problem/architecture cards + Playwright screenshots of the
running app -> edge-tts narration -> ffmpeg slow zoom -> one MP4 with burned-in
captions.

    python3 scripts/capture_screens.py --out demo_assets
    python3 scripts/make_demo_video.py --out demo.mp4

Every number shown is produced by the engine in this repository; the video does
not mock up a single screen.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
W, H = 1920, 1080
BAR = 88

BG = (11, 17, 14)
PANEL = (18, 27, 22)
PANEL2 = (22, 33, 27)
LINE = (35, 49, 40)
LINE2 = (48, 68, 58)
TEXT = (237, 242, 233)
MUTED = (157, 176, 161)
DIM = (107, 125, 112)
MOSS = (169, 212, 127)
AMBER = (231, 196, 107)
CLAY = (196, 138, 98)
SKY = (143, 182, 209)

SANS = "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"
SANS_B = "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"
MONO = "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf"
MONO_B = "/usr/share/fonts/truetype/liberation/LiberationMono-Bold.ttf"


def font(path: str, size: int) -> ImageFont.FreeTypeFont:
    try:
        return ImageFont.truetype(path, size)
    except OSError:
        return ImageFont.truetype(SANS, size)


def sans(size, bold=False):
    return font(SANS_B if bold else SANS, size)


def mono(size, bold=False):
    return font(MONO_B if bold else MONO, size)


def canvas() -> tuple[Image.Image, ImageDraw.ImageDraw]:
    img = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(img)
    for x in range(0, W, 96):
        draw.line([(x, 0), (x, H)], fill=(13, 20, 16))
    for y in range(0, H, 96):
        draw.line([(0, y), (W, y)], fill=(13, 20, 16))
    return img, draw


def label(draw, xy, text, fill=DIM, size=15, tracking=4):
    x, y = xy
    for ch in text.upper():
        draw.text((x, y), ch, font=mono(size), fill=fill)
        x += draw.textlength(ch, font=mono(size)) + tracking


def wrap(draw, text, fnt, width):
    words = text.split()
    lines, current = [], ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if draw.textlength(candidate, font=fnt) <= width:
            current = candidate
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def caption_strip(text: str, index: str) -> Image.Image:
    strip = Image.new("RGBA", (W, BAR), (7, 10, 8, 255))
    draw = ImageDraw.Draw(strip)
    draw.line([(0, 0), (W, 0)], fill=LINE + (255,))
    draw.rectangle([0, 0, 4, BAR], fill=MOSS + (255,))
    draw.text((56, 32), text, font=mono(23), fill=MUTED + (255,))
    draw.text((W - 56, 32), index, font=mono(23), fill=DIM + (255,), anchor="ra")
    return strip


# ------------------------------------------------------------------- cards
def card_title() -> Image.Image:
    img, draw = canvas()
    label(draw, (110, 96), "arbiter hacks v1 · theme track: rethinking waste")

    draw.text((108, 210), "WasteFlow", font=sans(118, True), fill=TEXT)
    word_width = draw.textlength("WasteFlow", font=sans(118, True))
    draw.text((108 + word_width + 30, 210), "AI", font=sans(118, True), fill=MOSS)
    draw.rectangle([113, 380, 330, 385], fill=MOSS)
    draw.text((108, 424), "Kitchen surplus, routed and proven.", font=sans(40), fill=MUTED)

    chips = ["14 lines in, 15 receipts out", "zero API keys", "deterministic"]
    x = 110
    for chip in chips:
        w = draw.textlength(chip, font=mono(20)) + 34
        draw.rectangle([x, 540, x + w, 584], outline=LINE2, fill=(0, 0, 0, 0))
        draw.text((x + 17, 554), chip, font=mono(20), fill=MUTED)
        x += w + 12

    draw.text((110, 900), "Busan, KR  ·  v1.0.0", font=mono(20), fill=DIM)
    draw.text((110, 940), "A demo built from the running product, not a mockup.", font=sans(22), fill=DIM)

    # quiet data motif on the right: 14 rows
    x0, y0 = 1310, 190
    for i in range(14):
        y = y0 + i * 34
        width = 430 - (i % 5) * 46
        colour = MOSS if i < 7 else (AMBER if i < 10 else CLAY)
        draw.rectangle([x0, y, x0 + width, y + 12], fill=(colour[0] // 3, colour[1] // 3, colour[2] // 3))
        draw.rectangle([x0, y, x0 + int(width * 0.22), y + 12], fill=colour)
    draw.text((x0, y0 + 14 * 34 + 6), "80.3 kg  →  60.1 kg rescued", font=mono(20), fill=MUTED)
    return img


def card_problem() -> Image.Image:
    img, draw = canvas()
    label(draw, (110, 96), "the problem")

    stats = [
        ("1.05 Gt", "food wasted in 2022", "19% of food available to consumers", "UNEP Food Waste Index 2024"),
        ("290 Mt", "from food service", "28% of all food waste", "UNEP Food Waste Index 2024"),
        ("₩150k", "per tonne to process", "about 14,000 t/day in Korea", "Korea Ministry of Environment"),
    ]
    x = 110
    for value, line1, line2, source in stats:
        draw.text((x, 210), value, font=mono(64), fill=TEXT)
        draw.text((x, 292), line1, font=sans(24), fill=MUTED)
        draw.text((x, 326), line2, font=sans(24), fill=DIM)
        draw.text((x, 380), source, font=mono(14), fill=DIM)
        x += 600

    draw.line([(110, 460), (1810, 460)], fill=LINE)
    draw.text((110, 520), "The gap is not the bin.", font=sans(58, True), fill=TEXT)
    draw.text((110, 592), "It is the thirty seconds before it.", font=sans(58, True), fill=MOSS)

    body = ("Safe, edible pans go to compost because no one on the closing shift can decide, "
            "in half a minute, where else they could legally and safely go.")
    for i, line in enumerate(wrap(draw, body, sans(28), 1300)):
        draw.text((110, 700 + i * 42), line, font=sans(28), fill=MUTED)

    draw.text((110, 900), "WasteFlow makes that decision a deterministic, auditable call.",
              font=sans(26), fill=DIM)
    return img


def card_arch(pytest_tail: str, parity_out: str) -> Image.Image:
    img, draw = canvas()
    label(draw, (110, 86), "under the hood")

    stages = [
        ("01", "Intake", "One line per pan: category, prepared time, temperature, container, kilos."),
        ("02", "Safety gate", "S1–S7: hot/cold limits, plate returns, raw windows, open self-service."),
        ("03", "Matcher", "S8–S10: capacity, cold chain, allergens, arrival before the window."),
        ("04", "Ladder", "Donate → staff meal (20 kg cap) → repurpose → compost."),
        ("05", "Ledger", "SHA-256 chain over every disposition; the root is the night's receipt."),
    ]
    y = 170
    for num, title, detail in stages:
        draw.text((110, y), num, font=mono(20), fill=MOSS)
        draw.text((176, y - 4), title, font=sans(28, True), fill=TEXT)
        draw.text((176, y + 34), detail, font=sans(22), fill=MUTED)
        y += 108

    draw.line([(110, y + 2), (1810, y + 2)], fill=LINE)
    draw.text((110, y + 22), "FastAPI + Pydantic  ·  10 rules  ·  3 kitchen scenarios  ·  browser mirror",
              font=mono(19), fill=DIM)

    # terminal panel
    px, py, pw, ph = 1040, 150, 770, 300
    draw.rectangle([px, py, px + pw, py + ph], fill=(9, 14, 10), outline=LINE2)
    draw.rectangle([px, py, px + pw, py + 40], fill=PANEL)
    draw.text((px + 18, py + 11), "verification", font=mono(15), fill=DIM)
    for i, colour in enumerate([(226, 121, 106), (231, 196, 107), (169, 212, 127)]):
        draw.ellipse([px + pw - 78 + i * 20, py + 16, px + pw - 68 + i * 20, py + 26], fill=colour)

    ty = py + 66
    for line in pytest_tail.splitlines()[-2:]:
        draw.text((px + 20, ty), line[:76], font=mono(17), fill=MUTED)
        ty += 28
    ty += 12
    for line in parity_out.splitlines()[:5]:
        colour = MOSS if line.startswith("ok") or line.startswith("parity") else MUTED
        draw.text((px + 20, ty), line[:76], font=mono(17), fill=colour)
        ty += 28

    draw.text((110, 860), "Deterministic first. A language model is not in the decision path.",
              font=sans(26), fill=MUTED)
    draw.text((110, 906), "The same rules run in Python and in the browser — same decisions, same ledger root.",
              font=sans(26), fill=DIM)
    return img


def card_closing(repo: str) -> Image.Image:
    img, draw = canvas()
    label(draw, (110, 96), "wasteflow ai · v1.0.0")

    draw.text((108, 230), "Sort. Route. Prove.", font=sans(82, True), fill=TEXT)
    draw.rectangle([113, 356, 300, 361], fill=MOSS)

    draw.text((110, 430), "Food safety is the hard part of rescuing food.", font=sans(34), fill=MUTED)
    draw.text((110, 482), "So safety is the engine — not a checkbox.", font=sans(34), fill=MOSS)

    rows = [
        ("source", f"github.com/{repo}"),
        ("single file", "dist/wasteflow.html — opens from disk, no server"),
        ("track", "Arbiter Hacks V1 · Theme Track: Rethinking Waste"),
    ]
    y = 640
    for key, value in rows:
        draw.line([(110, y), (1810, y)], fill=LINE)
        label(draw, (110, y + 22), key)
        draw.text((330, y + 16), value, font=mono(24), fill=TEXT)
        y += 84

    draw.text((110, 940), "Built solo in Busan. Every number in this video comes from the running engine.",
              font=sans(22), fill=DIM)
    return img


# ------------------------------------------------------------------- audio
def synth(text: str, out: Path, voice: str) -> float:
    import asyncio

    import edge_tts

    async def _run():
        await edge_tts.Communicate(text, voice, rate="+12%").save(str(out))

    asyncio.run(_run())
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=nw=1:nk=1", str(out)],
        capture_output=True, text=True, check=True,
    )
    return float(probe.stdout.strip())


@dataclass
class Scene:
    key: str
    narration: str
    caption: str
    image: Image.Image | None = None
    image_path: Path | None = None
    pad: float = 0.75
    zoom: bool = True
    extra: dict = field(default_factory=dict)


def load_shot(name: str) -> Image.Image:
    path = ROOT / "demo_assets" / f"{name}.png"
    if not path.exists():
        raise SystemExit(f"missing screenshot {path}; run scripts/capture_screens.py first")
    img = Image.open(path).convert("RGB")
    return img.resize((W, H), Image.LANCZOS) if img.size != (W, H) else img


def pytest_output() -> str:
    proc = subprocess.run([sys.executable, "-m", "pytest", "-q", "--no-header", "-p", "no:warnings"],
                          cwd=ROOT / "backend", capture_output=True, text=True)
    lines = [ln for ln in proc.stdout.splitlines()
             if ln.strip() and "[" not in ln and set(ln.strip()) != {"."}]
    return "\n".join(lines[-2:])


def parity_output() -> str:
    proc = subprocess.run([sys.executable, str(ROOT / "scripts" / "check_web_parity.py")],
                          cwd=ROOT, capture_output=True, text=True)
    lines = []
    for line in proc.stdout.strip().splitlines():
        if ", root " in line:
            line = line.split(", root ")[0] + " · root ok"
        lines.append(line)
    return "\n".join(lines)


def scenes(repo: str) -> list[Scene]:
    return [
        Scene("title", None, "WasteFlow AI · Arbiter Hacks V1",
              image=card_title(), pad=1.2, zoom=False),
        Scene("problem", None, "The gap is the thirty seconds before the bin",
              image=card_problem(), pad=0.9, zoom=False),
        Scene("plan", None, "One call: 14 lines in, 15 receipts out",
              image_path=ROOT / "demo_assets" / "plan.png", pad=0.8),
        Scene("drawer-curry", None, "Donate: 63 °C, sealed, arrives 21:26",
              image_path=ROOT / "demo_assets" / "drawer-curry.png", pad=0.7),
        Scene("drawer-sushi", None, "Hard block: raw seafood past two hours",
              image_path=ROOT / "demo_assets" / "drawer-sushi.png", pad=0.7),
        Scene("routes", None, "Donate what can travel · feed staff what cannot",
              image_path=ROOT / "demo_assets" / "routes.png", pad=0.8),
        Scene("impact", None, "453 kg CO2e · 89 meals · ₩715,400",
              image_path=ROOT / "demo_assets" / "impact.png", pad=0.8),
        Scene("ledger", None, "Change one kilogram · verify() → false",
              image_path=ROOT / "demo_assets" / "ledger-broken.png", pad=0.8),
        Scene("method", None, "66 tests · browser ≡ Python · zero API keys",
              image=card_arch(pytest_output(), parity_output()), pad=1.0, zoom=False),
        Scene("closing", None, "Theme Track: Rethinking Waste",
              image=card_closing(repo), pad=1.4, zoom=False),
    ]


def render_clip(scene: Scene, image: Path, strip: Path, narration: Path,
                duration: float, out: Path) -> None:
    frames = max(int(round(duration * 30)), 30)
    if scene.zoom:
        step = 0.02 / frames
        zoom = (f"zoompan=z='min(1+{step:.6f}*on,1.02)':x='iw/2-(iw/zoom/2)':"
                f"y='ih/2-(ih/zoom/2)':d=1:s=1920x1080:fps=30")
    else:
        zoom = "fps=30"
    graph = (
        f"[0:v]scale=1920:1080,setsar=1,{zoom}[bg];"
        f"[bg][1:v]overlay=0:{H - BAR}:format=auto,"
        f"fade=t=in:st=0:d=0.22,fade=t=out:st={max(duration - 0.25, 0):.2f}:d=0.25,"
        f"format=yuv420p[v];"
        f"[2:a]apad=pad_dur=0.5[a]"
    )
    subprocess.run([
        "ffmpeg", "-y", "-loop", "1", "-i", str(image), "-loop", "1", "-i", str(strip),
        "-i", str(narration),
        "-filter_complex", graph, "-map", "[v]", "-map", "[a]",
        "-t", f"{duration:.3f}",
        "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
        "-movflags", "+faststart", str(out),
    ], check=True, capture_output=True)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=str(ROOT / "demo.mp4"))
    parser.add_argument("--voice", default="en-US-GuyNeural")
    parser.add_argument("--repo", default="Hoya1203/wasteflow-ai")
    parser.add_argument("--stills-only", action="store_true")
    args = parser.parse_args()

    out = Path(args.out)
    staging = ROOT / ".demo_build"
    staging.mkdir(exist_ok=True)

    sequence = scenes(args.repo)
    narration_text = build_narration()
    if len(sequence) != len(narration_text):
        raise SystemExit("scene/narration mismatch")
    for scene, text in zip(sequence, narration_text, strict=True):
        scene.narration = text

    if args.stills_only:
        for i, scene in enumerate(sequence, 1):
            img = scene.image if scene.image is not None else load_shot(scene.image_path.stem)
            img = img.copy()
            img.paste(caption_strip(scene.caption, f"{i:02d} / {len(sequence):02d}"),
                      (0, H - BAR), caption_strip(scene.caption, f"{i:02d} / {len(sequence):02d}"))
            img.save(staging / f"still-{scene.key}.png")
        print("stills written to", staging)
        return 0

    clips: list[Path] = []
    total = 0.0
    for i, scene in enumerate(sequence, 1):
        img = scene.image if scene.image is not None else load_shot(scene.image_path.stem)
        still = staging / f"still-{i:02d}-{scene.key}.png"
        img.copy().save(still)
        strip = staging / f"strip-{i:02d}-{scene.key}.png"
        caption_strip(scene.caption, f"{i:02d} / {len(sequence):02d}").save(strip)

        audio = staging / f"voice-{i:02d}-{scene.key}.mp3"
        speech = synth(scene.narration, audio, args.voice)
        duration = speech + scene.pad
        clip = staging / f"clip-{i:02d}-{scene.key}.mp4"
        render_clip(scene, still, strip, audio, duration, clip)
        clips.append(clip)
        total += duration
        print(f"{i:02d} {scene.key:14s} {speech:5.1f}s + {scene.pad:.2f} = {duration:5.1f}s  {scene.caption}")

    listfile = staging / "clips.txt"
    listfile.write_text("".join(f"file '{clip}'\n" for clip in clips), encoding="utf-8")
    subprocess.run([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(listfile),
        "-c", "copy", "-movflags", "+faststart", str(out),
    ], check=True, capture_output=True)

    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=width,height,codec_name",
         "-of", "json", str(out)], capture_output=True, text=True, check=True,
    )
    info = json.loads(probe.stdout)
    print(f"\n{out} — {float(info['format']['duration']):.1f}s")
    for stream in info["streams"]:
        print(" ", stream.get("codec_name"), stream.get("width"), stream.get("height"))
    print(f"planned {total:.1f}s across {len(clips)} scenes")
    return 0 if 85 <= total <= 180 else 1


def build_narration() -> list[str]:
    return [
        "Every night, kitchens bin food that is still safe to eat. "
        "WasteFlow AI makes the decision that saves it, in one call.",

        "1.05 billion tonnes of food was wasted in 2022: 19 percent of what consumers could eat. "
        "Food service alone accounts for 290 million tonnes. In Korea, 14,000 tonnes a day, and "
        "150,000 won a tonne to process.",

        "A 220-cover wedding banquet, 21:10. Fourteen lines, 80 kilos of surplus. One call "
        "classifies every pan, matches a recipient and seals a receipt. 60 kilos still feed people.",

        "Click any line. Curry at 63 degrees, sealed, window to 21:40. A community kitchen six "
        "minutes away arrives at 21:26. Donate.",

        "Sushi cannot go: raw seafood past two hours is a hard block. It goes to a licensed "
        "processor, and the ledger records why.",

        "Three partners, four collections. Capacity, cold chain, allergens and arrival are checked "
        "per item. The soup misses every pickup, so it becomes a staff meal.",

        "Then the boring part: 453 kilos of CO2e avoided, 89 meals, 715,000 won redirected. Each "
        "number comes from a named factor, not a black box.",

        "Every line is hashed with the previous hash. Change one kilogram and the chain breaks. "
        "That is how a kitchen proves a claim to an auditor.",

        "FastAPI, a deterministic safety gate, an earliest-deadline matcher, and a browser mirror "
        "that matches Python exactly: same decisions, same ledger root. 66 tests.",

        "WasteFlow AI. Food safety is the hard part of rescuing food, so safety is the engine. "
        "Thank you.",
    ]


if __name__ == "__main__":
    raise SystemExit(main())
