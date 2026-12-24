"""Generate presentation PDF + narrated demo MP4 from PIL slides.
Narration: edge-tts if available, else silent (captions burned in)."""
import json, subprocess, textwrap
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).parents[1]; ASSETS = ROOT / "assets"; ASSETS.mkdir(exist_ok=True)
W, H = 1280, 720
BG, FG, MUT, ACC, GRN, AMB = (11,16,32), (232,236,248), (159,176,216), (124,108,255), (94,234,212), (251,191,36)
def font(sz, bold=False):
    p = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    return ImageFont.truetype(p, sz)

metrics = json.loads((ASSETS / "metrics.json").read_text())["metrics"]
SLIDES = [
 ("SolveOnce", "Never Solve It Twice\nContextCon: Remember Everything · Challenge 2\nThree agents. One Meko memory. Solve once, reuse forever.",
  "Hi, I am Prabhas. This is SolveOnce, built for ContextCon Challenge 2, Never Solve It Twice. Three agents share one Meko memory, so an incident is solved once and its verified fix is reused forever."),
 ("The problem", "• Same incident, solved again and again\n• Every repeat burns tokens, time and on-call attention\n• Agent memory today is per-tool, per-session, forgotten\n• Reuse without a guard is dangerous: stale fixes get applied blindly",
  "The problem: support and on-call agents keep re-deriving the same fix for the same incident. Every repeat burns tokens and time. And naive reuse is dangerous, because a stale fix can be applied where it does not fit."),
 ("Tier-1 → specialist → human", "TIER-1 TRIAGE  →  searches Meko memory+KB before solving\nSPECIALIST  →  solves fresh/ambiguous once, with packet\nHUMAN  →  unknown escalates; human fix flows back to Meko\n\nOnly human-approved fixes are remembered. Trace replays all.",
  "SolveOnce has three agents on one shared Meko datapack. Triage searches Meko before anyone solves. The Reviewer approves reuse only when the relevance score is confident and the incident key matches. The Resolver solves only on a miss, then writes the verified fix back to Meko."),
 ("Meko is the context layer", "• One governed datapack: solveonce-incidents\n• context_search + memory_add + conversations\n• Knowledge runbooks + versioned artifacts\n• Human approve/edit/reject → memory_promote learning\n• Second MCP client proof on same datapack",
  "Meko is not an add-on here, it is the context layer. One governed datapack holds every resolution. Context search runs before solving, memory add stores root cause, fix and verification with metadata, and the same datapack is reachable over MCP by any other agent."),
 ("One agent learns, another reuses", "support-bot: Hindi ticket → human approves → Meko remembers\nwebsite-widget: same issue in Spanish → ♻ Tier-1 reuse + executes\nAny site: <script src=.../widget.js> — two lines to embed\nSDK · REST · React · MCP · CLI — anyone/anything can use it",
  "Here is the flow. The first pool exhaustion incident is solved fresh and remembered. When it returns paraphrased, Triage finds it in Meko with a score of zero point seven seven, the Reviewer approves, and the verified fix is reused. No re-derivation."),
 ("Proof pakka: synthetic data, real Meko", "30 tickets · human-approved first solves · 20/20 repeats reused\nFirst → repeat latency 7,585 → 4,718 ms (measured)\nAvg tokens 2,400 → 120 · steps 6 → 1 (labelled model)\n6/6 multilingual repeats reused · grouping 12 → 7 known issues",
  "Measured on synthetic data against real Meko: thirty incidents, ten unique, twenty repeats. All twenty repeats were reused. Repeat scores were zero point six six to zero point eight five, while new incidents scored below zero point three two. Estimated tokens fell by about fifty seven percent under a labelled synthetic cost model."),
 ("Safe reuse, full audit", "• Search memory+KB before solving — asserted in trace\n• Fused confidence + key match; zero false reuse\n• Copilot brief + reply in the ticket's language\n• Known-issue grouping links duplicates\n• Decision trace + Meko conversation audit",
  "Reuse is safe by design. It needs both a confident score and a matching incident key. A mismatch escalates to a fresh solve instead of blindly applying an old fix. Every decision leaves a trace, and the benchmark had zero false reuses."),
 ("Run it", "meko start\npython3 app.py        →  dashboard on :8099\npython3 scripts/benchmark.py\n\ngithub.com/minowau/solveonce-contextcon\nSolveOnce — because the second time should be free.",
  "It runs with Meko locally and a Python standard library dashboard. The code, benchmark and metrics are public on GitHub. SolveOnce: because the second time should be free. Thank you."),
]

def slide(i, title, body):
    img = Image.new("RGB", (W, H), BG); d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 10], fill=ACC)
    d.text((70, 60), title, font=font(54, True), fill=FG)
    y = 170
    for line in body.split("\n"):
        for part in textwrap.wrap(line, 62) or [""]:
            d.text((70, y), part, font=font(30), fill=MUT if not part.startswith("♻") else GRN)
            y += 44
        y += 6
    d.text((70, H-60), f"SolveOnce · ContextCon Challenge 2 · {i+1}/{len(SLIDES)}", font=font(20), fill=MUT)
    return img

def main():
    import sys
    imgs = [slide(i, t, b) for i, (t, b, _) in enumerate(SLIDES)]
    for i, im in enumerate(imgs): im.save(ASSETS / f"slide-{i+1}.png")
    imgs[0].save(ASSETS / "solveonce-presentation.pdf", save_all=True, append_images=imgs[1:])
    print("PDF + slides done")
    if "--deck-only" in sys.argv: return
    # Demo video: narrated if edge-tts exists
    work = ASSETS / "_video"; work.mkdir(exist_ok=True)
    segments = []
    for i, (_, _, narration) in enumerate(SLIDES):
        audio = work / f"a{i}.mp3"
        r = subprocess.run(["/tmp/ttsvenv/bin/edge-tts", "--voice", "en-IN-NeerjaNeural",
                            "--text", narration, "--write-media", str(audio)],
                           capture_output=True, text=True)
        seg = work / f"s{i}.mp4"
        if r.returncode == 0 and audio.exists():
            cmd = ["ffmpeg", "-y", "-loop", "1", "-i", str(ASSETS / f"slide-{i+1}.png"),
                   "-i", str(audio), "-c:v", "libx264", "-tune", "stillimage",
                   "-c:a", "aac", "-b:a", "128k", "-pix_fmt", "yuv420p", "-shortest", str(seg)]
        else:
            cmd = ["ffmpeg", "-y", "-loop", "1", "-i", str(ASSETS / f"slide-{i+1}.png"),
                   "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-t", "12",
                   "-c:v", "libx264", "-c:a", "aac", "-pix_fmt", "yuv420p", "-shortest", str(seg)]
        subprocess.run(cmd, capture_output=True, check=True)
        segments.append(seg)
    lst = work / "list.txt"
    lst.write_text("".join(f"file '{s}'\n" for s in segments))
    subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst),
                    "-c", "copy", str(ASSETS / "solveonce-demo.mp4")], capture_output=True, check=True)
    dur = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "csv=p=0", str(ASSETS / "solveonce-demo.mp4")],
                         capture_output=True, text=True).stdout.strip()
    print("demo duration seconds:", dur)

if __name__ == "__main__":
    main()
