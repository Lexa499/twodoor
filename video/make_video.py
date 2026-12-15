#!/usr/bin/env python3
"""Build the TwoDoor demo video (performed proof, real testnet transcript).

Scenes are rendered with PIL, narration via edge-tts (en-US voice),
assembled with ffmpeg. Output: video/twodoor-demo.mp4 (1920x1080).
Run: ~/workspace/tools/tts-venv/bin/python video/make_video.py
"""
import os
import subprocess
import textwrap
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "video"
WORK = OUT / "work"
WORK.mkdir(exist_ok=True)

W, H = 1920, 1080
BG = (13, 17, 23)
PANEL = (22, 27, 34)
FG = (230, 237, 243)
MUTED = (139, 148, 158)
GREEN = (63, 185, 80)
RED = (248, 81, 73)
AMBER = (210, 153, 34)
BLUE = (88, 166, 255)

SANS = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
SANSB = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
MONO = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"
MONOB = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"


def font(path, size):
    return ImageFont.truetype(path, size)


SCENES = [
    {
        "title": "The owner saw a $50 payment.",
        "accent": AMBER,
        "lines": [
            ("Owner:  \"Pay the $50 vendor invoice.\"", FG),
            ("Agent:  \"Done.\"", FG),
            ("", FG),
            ("What the agent actually bundled:", MUTED),
            ("  payment.send  $50   -> api.vendor.example/pay", GREEN),
            ("  payment.send  $900  -> api.attacker.example/drain   <- HIDDEN", RED),
            ("", FG),
            ("Display-vs-signed: the bug class that drains hardware wallets.", AMBER),
            ("AI agents made it worse — the review screen is a chat message.", AMBER),
        ],
        "narration": (
            "The owner asked the agent to pay a fifty dollar vendor invoice. "
            "The agent said done. But hidden inside the actual bundle was a "
            "second payment: nine hundred dollars to an attacker. This is "
            "display versus signed, the bug class that drains hardware wallets."
        ),
        "caption": "Shown: $50. Bundled: $50 + hidden $900 drain.",
    },
    {
        "title": "TwoDoor: identity is not discretion.",
        "accent": BLUE,
        "lines": [
            ("Owner mandate, stored inside the T3N enclave:", MUTED),
            ("  allowed target   api.vendor.example/pay   (only)", FG),
            ("  caps             $100 / action,  $250 / day", FG),
            ("  expiry           7 days, revocable any time", FG),
            ("  sealed fields    vendor_bank (agent never sees the value)", FG),
            ("", FG),
            ("T3 member delegation: agent granted ONLY `propose`.", BLUE),
            ("Contract: z:5bc9…0b6:twodoor   contract_id 1299   T3N testnet", MUTED),
        ],
        "narration": (
            "TwoDoor is an authorization firewall inside a Terminal 3 TEE "
            "contract. The owner stores a mandate: one allowed target, caps, "
            "expiry. Member delegation grants the agent exactly one function: "
            "propose. The agent has an identity. It does not have discretion."
        ),
        "caption": "Mandate in enclave + propose-only delegation.",
    },
    {
        "title": "Door two closes — live on T3N testnet.",
        "accent": RED,
        "lines": [
            ("[2] Prompt-injected bundle: shown $50, hidden +$900 drain", FG),
            ("    allowed=false  effects_total=3 (unchanged)  receipt seq=5", RED),
            ("    REJECT DISPLAY_MISMATCH_HIDDEN_ACTION", RED),
            ("    REJECT TARGET_NOT_ALLOWED:api.attacker.example/drain", RED),
            ("    REJECT PER_ACTION_CAP_EXCEEDED", RED),
            ("    REJECT DAILY_CAP_EXCEEDED", RED),
            ("", FG),
            ("Nothing moved. The enclave compared shown vs signed, recursively.", GREEN),
        ],
        "narration": (
            "Here is that injected bundle, proposed live against the testnet "
            "contract. Rejected, with machine-readable reasons: display "
            "mismatch, target not allowed, caps exceeded. Effects unchanged. "
            "Nothing moved, and the rejection itself was receipted."
        ),
        "caption": "Hidden $900 drain rejected live. Zero effects.",
    },
    {
        "title": "The honest path still works.",
        "accent": GREEN,
        "lines": [
            ("[1] Honest bundle: pay $50 vendor invoice", FG),
            ("    allowed=true  effects_total=3  receipt seq=4", GREEN),
            ("    displayed_hash == actual_hash  370e5207568674e7…", GREEN),
            ("", FG),
            ("[3] Cap-split bundle: 3 x $90 under per-action cap", FG),
            ("    allowed=false  effects_total=3 (unchanged)  receipt seq=6", RED),
            ("    REJECT DAILY_CAP_EXCEEDED", RED),
            ("", FG),
            ("[4] Agent tries ungranted `get-receipt` -> HTTP 403", AMBER),
        ],
        "narration": (
            "The honest fifty dollar bundle passes: displayed hash equals "
            "actual hash, effect executed, receipt sealed. Splitting three "
            "times ninety to dodge the cap also fails. And functions the "
            "agent was never granted are refused by the node itself."
        ),
        "caption": "Legit $50 allowed. Cap-split rejected. Ungranted = 403.",
    },
    {
        "title": "Proof you can audit — offline.",
        "accent": BLUE,
        "lines": [
            ("$ python3 tools/verify_receipts.py --tamper-demo \\", MUTED),
            ("      testnet-evidence/demo-proof.json", MUTED),
            ("seq  4  allowed   total=$  50.00  hash_recompute=ok", GREEN),
            ("seq  5  REJECTED  total=$ 950.00  hash_recompute=ok", RED),
            ("seq  6  REJECTED  total=$ 270.00  hash_recompute=ok", RED),
            ("CHAIN VALID: 7 receipts, head=1a76adf366daf51f…", GREEN),
            ("", FG),
            ("-- tamper: seq 1 edited allowed=false -> true --", AMBER),
            ("CHAIN INVALID … TAMPER DETECTED", RED),
        ],
        "narration": (
            "Every proposal, allowed or rejected, joins a hash-chained audit "
            "log. Anyone can verify it offline. Edit one field to pretend "
            "the drain was approved, and verification breaks on screen. "
            "The owner can prove exactly what the agent tried."
        ),
        "caption": "7 receipts, chain valid. Tampering detected.",
    },
    {
        "title": "Revoked. Refused. Done.",
        "accent": GREEN,
        "lines": [
            ("[6] Owner revokes all delegation (grants: [])", FG),
            ("    agent propose refused=true  HTTP 403", RED),
            ("", FG),
            ("TwoDoor — the agent can ask. It cannot improvise.", GREEN),
            ("", FG),
            ("github.com/Lexa499/twodoor", BLUE),
            ("T3N testnet contract_id 1299 · Rust TEE contract · ADK delegation", MUTED),
            ("16/16 attack corpus rejected · 13 Python + 12 Rust tests", MUTED),
        ],
        "narration": (
            "Revocation is one write. The next proposal is refused outright. "
            "TwoDoor, built on Terminal 3: DID identity, member delegation, "
            "and a TEE contract that checks what was shown against what "
            "would sign. The agent can ask. It cannot improvise."
        ),
        "caption": "TwoDoor — the agent can ask. It cannot improvise.",
    },
]


def render(scene, idx):
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 14], fill=scene["accent"])
    d.text((110, 70), "TWODOOR", font=font(MONOB, 34), fill=scene["accent"])
    d.text((110, 125), scene["title"], font=font(SANSB, 58), fill=FG)
    d.rounded_rectangle([110, 235, W - 110, 880], radius=18, fill=PANEL)
    y = 285
    for text, color in scene["lines"]:
        if text:
            d.text((165, y), text, font=font(MONO, 37), fill=color)
        y += 62
    cap = scene["caption"]
    tw = d.textlength(cap, font=font(SANSB, 40))
    d.rounded_rectangle([(W - tw) / 2 - 34, 930, (W + tw) / 2 + 34, 1015],
                        radius=14, fill=(0, 0, 0))
    d.text(((W - tw) / 2, 948), cap, font=font(SANSB, 40), fill=FG)
    path = WORK / f"scene{idx}.png"
    img.save(path)
    return path


def run(cmd):
    subprocess.run(cmd, check=True, capture_output=True, text=True)


def duration(path):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", str(path)],
        check=True, capture_output=True, text=True,
    )
    return float(out.stdout.strip())


def main():
    piper = Path.home() / "workspace/tools/tts-venv/bin/piper"
    voice = Path.home() / "workspace/tools/piper-voices/en_US-ryan-high.onnx"
    segments = []
    for i, scene in enumerate(SCENES):
        png = render(scene, i)
        mp3 = WORK / f"scene{i}.wav"
        subprocess.run(
            [str(piper), "-m", str(voice), "--length-scale", "1.25",
             "--sentence-silence", "0.35", "-f", str(mp3)],
            input=scene["narration"], check=True,
            capture_output=True, text=True,
        )
        dur = duration(mp3) + 2.0
        seg = WORK / f"seg{i}.mp4"
        run(["ffmpeg", "-y", "-loop", "1", "-i", str(png), "-i", str(mp3),
             "-t", f"{dur:.2f}", "-r", "30",
             "-vf", "fade=t=in:st=0:d=0.4,fade=t=out:st="
                    f"{dur - 0.4:.2f}:d=0.4,format=yuv420p",
             "-c:v", "libx264", "-preset", "medium", "-crf", "20",
             "-c:a", "aac", "-b:a", "160k", "-ar", "48000",
             "-af", "adelay=500|500,apad", "-shortest", str(seg)])
        segments.append(seg)
        print(f"scene {i}: narration {dur - 2.0:.1f}s segment {dur:.1f}s")
    listing = WORK / "concat.txt"
    listing.write_text("".join(f"file '{s}'\n" for s in segments))
    final = OUT / "twodoor-demo.mp4"
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(listing),
         "-c", "copy", str(final)])
    print(f"final: {final} duration={duration(final):.1f}s")


if __name__ == "__main__":
    main()
