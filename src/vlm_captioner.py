"""Real-video path: sample frames from a clip, caption them with BLIP (a small,
CPU-friendly vision-language model), and write a scenario file that the normal
pipeline can replay.

Usage:
    python -m src.vlm_captioner data/videos/clip.mp4 --zone "Main Gate" --start 12:00 --save-frames
"""
import argparse
import json
import time
from datetime import datetime, timedelta
from pathlib import Path

import cv2
from PIL import Image

from src.simulator import ZONE_COORDS

DEFAULT_MODEL = "Salesforce/blip-image-captioning-base"


class BlipCaptioner:
    """Wraps BLIP. torch/transformers are imported here (not at the top of the file)
    so that tests can import this module without loading the model."""

    def __init__(self, model_name: str = DEFAULT_MODEL):
        import torch
        from transformers import BlipForConditionalGeneration, BlipProcessor

        self.torch = torch
        self.processor = BlipProcessor.from_pretrained(model_name)   # resizes/normalises images
        self.model = BlipForConditionalGeneration.from_pretrained(model_name)
        self.model.eval()                                            # inference mode, not training

    def caption(self, image: Image.Image) -> str:
        inputs = self.processor(images=image, return_tensors="pt")  # image -> tensor of numbers
        with self.torch.inference_mode():                            # no training bookkeeping = faster
            output_ids = self.model.generate(**inputs, max_new_tokens=30)
        return self.processor.decode(output_ids[0], skip_special_tokens=True).strip()


def sample_frames(video_path, every_s: float = 2.0, max_frames: int = 30) -> list[tuple[float, Image.Image]]:
    """Return (offset_in_seconds, image) for one frame every `every_s` seconds."""
    if not Path(video_path).exists():
        raise FileNotFoundError(f"Video not found: {video_path}")
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise ValueError(f"Could not open video: {video_path}")

    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0     # some files don't report fps
    step = max(1, round(fps * every_s))         # e.g. 30 fps * 2 s = every 60th frame
    samples, index = [], 0
    while len(samples) < max_frames:
        ok, frame_bgr = cap.read()
        if not ok:                              # end of video
            break
        if index % step == 0:
            rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)   # OpenCV uses BGR, models expect RGB
            samples.append((index / fps, Image.fromarray(rgb)))
        index += 1
    cap.release()
    return samples
def tile_image(image: Image.Image, grid: int) -> list[Image.Image]:
    """Split an image into grid x grid crops (grid=1 returns the whole image).
    Small objects (people seen from a drone) become larger relative to each tile."""
    if grid <= 1:
        return [image]
    w, h = image.size
    tw, th = w // grid, h // grid
    return [image.crop((c * tw, r * th, (c + 1) * tw, (r + 1) * th))
            for r in range(grid) for c in range(grid)]

def caption_samples(samples, captioner, grid: int = 1) -> list[dict]:
    """Caption each sampled frame. `captioner` is anything with a .caption(image) method.
    With grid > 1, each frame is split into tiles and the unique tile captions are joined."""
    results = []
    for offset, image in samples:
        t0 = time.perf_counter()
        parts = []
        for tile in tile_image(image, grid):
            text = captioner.caption(tile)
            if text not in parts:            # skip duplicate tile captions
                parts.append(text)
        results.append({"offset_s": round(offset, 2), "caption": "; ".join(parts),
                        "seconds": time.perf_counter() - t0})
    return results


def build_scenario(captions: list[dict], date: str, start: str, zone: str,
                   name: str = "VLM-captioned clip", start_battery: float = 90) -> dict:
    """Turn captions into the same scenario format as the hand-written files."""
    if zone not in ZONE_COORDS:
        raise ValueError(f"Unknown zone '{zone}'. Choose from: {', '.join(ZONE_COORDS)}")
    t0 = datetime.fromisoformat(f"{date} {start}")
    frames = []
    for c in captions:
        t = t0 + timedelta(seconds=c["offset_s"])
        if t.date() != t0.date():
            raise ValueError("Clip would cross midnight; choose an earlier --start time.")
        frames.append({"time": t.strftime("%H:%M:%S"), "zone": zone, "description": c["caption"]})
    return {"name": name, "date": date, "start_battery_pct": start_battery,
            "source": "vlm", "frames": frames}


def main():
    p = argparse.ArgumentParser(description="Caption a real video clip with BLIP.")
    p.add_argument("video", help="path to a video file, e.g. data/videos/clip.mp4")
    p.add_argument("--zone", default="Main Gate", help="zone the clip shows")
    p.add_argument("--start", default="12:00", help="clock time the clip starts (simulated)")
    p.add_argument("--date", default="2026-12-01")
    p.add_argument("--every", type=float, default=2.0, help="seconds between sampled frames")
    p.add_argument("--max-frames", type=int, default=30)
    p.add_argument("--tiles", type=int, default=1,
                   help="split each frame into an N x N grid and caption each tile "
                        "(helps with small objects in aerial footage)")
    p.add_argument("--model", default=DEFAULT_MODEL)
    p.add_argument("--out", help="output scenario path (default: data/scenarios/vlm_<video>.json)")
    p.add_argument("--save-frames", action="store_true", help="save sampled frames as JPGs")
    args = p.parse_args()

    samples = sample_frames(args.video, args.every, args.max_frames)
    print(f"Sampled {len(samples)} frames. Loading {args.model} (first run downloads it)...")
    captioner = BlipCaptioner(args.model)
    captions = caption_samples(samples, captioner, args.tiles)

    for c in captions:
        print(f"  t={c['offset_s']:6.1f}s  ({c['seconds']:.2f}s)  {c['caption']}")
    avg = sum(c["seconds"] for c in captions) / max(len(captions), 1)
    print(f"\nAverage captioning time: {avg:.2f} s/frame on CPU")

    if args.save_frames:
        frames_dir = Path("data/videos/frames")
        frames_dir.mkdir(parents=True, exist_ok=True)
        for (offset, image), c in zip(samples, captions):
            image.save(frames_dir / f"frame_{offset:07.1f}s.jpg")
        print(f"Saved frames to {frames_dir}")

    stem = Path(args.video).stem
    out = Path(args.out or f"data/scenarios/vlm_{stem}.json")
    scenario = build_scenario(captions, args.date, args.start, args.zone,
                              name=f"VLM captions of {Path(args.video).name}")
    out.write_text(json.dumps(scenario, indent=2), encoding="utf-8")
    print(f"Wrote {out}\nNext: python -m src.main {out.as_posix()} --delay 0.3")


if __name__ == "__main__":
    main()