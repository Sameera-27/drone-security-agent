import cv2
import numpy as np
import pytest

from src.extractor import extract_events
from src.simulator import build_frames
from src.vlm_captioner import build_scenario, caption_samples, sample_frames


from PIL import Image

from src.vlm_captioner import tile_image


def make_video(path, seconds=5, fps=10):
    """Write a small synthetic video (plain grey frames) for testing."""
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), fps, (64, 48))
    for i in range(seconds * fps):
        writer.write(np.full((48, 64, 3), i % 255, dtype=np.uint8))
    writer.release()


class FakeCaptioner:
    """Stands in for BLIP: returns pre-set captions in order."""
    def __init__(self, captions):
        self._captions = iter(captions)

    def caption(self, image):
        return next(self._captions)


def test_samples_one_frame_every_n_seconds(tmp_path):
    video = tmp_path / "clip.avi"
    make_video(video, seconds=5, fps=10)
    offsets = [offset for offset, _ in sample_frames(video, every_s=1.0, max_frames=100)]
    assert offsets == pytest.approx([0.0, 1.0, 2.0, 3.0, 4.0])


def test_max_frames_is_respected(tmp_path):
    video = tmp_path / "clip.avi"
    make_video(video)
    assert len(sample_frames(video, every_s=0.1, max_frames=3)) == 3


def test_captions_flow_through_the_normal_pipeline(tmp_path):
    video = tmp_path / "clip.avi"
    make_video(video, seconds=3)
    samples = sample_frames(video, every_s=1.0)
    fake = FakeCaptioner(["a man standing next to a gate",
                          "a white car parked in a driveway",
                          "an empty street"])
    scenario = build_scenario(caption_samples(samples, fake), "2026-12-01", "22:30", "Main Gate")

    frames = build_frames(scenario)
    assert [f.timestamp.strftime("%H:%M:%S") for f in frames] == ["22:30:00", "22:30:01", "22:30:02"]
    assert all(f.source == "vlm" for f in frames)
    kinds = [e.kind for f in frames for e in extract_events(f)]
    assert kinds == ["person", "car"]


def test_clip_crossing_midnight_is_rejected():
    with pytest.raises(ValueError, match="midnight"):
        build_scenario([{"offset_s": 120, "caption": "x"}], "2026-12-01", "23:59", "Main Gate")


def test_missing_video_raises():
    with pytest.raises(FileNotFoundError):
        sample_frames("does_not_exist.mp4")


def test_tile_image_makes_grid_of_crops():
    tiles = tile_image(Image.new("RGB", (400, 200)), grid=2)
    assert len(tiles) == 4
    assert all(t.size == (200, 100) for t in tiles)


def test_tiled_captions_are_deduplicated_and_joined():
    fake = FakeCaptioner(["cars in a parking lot", "a man walking",
                          "cars in a parking lot", "a woman standing"])
    result = caption_samples([(0.0, Image.new("RGB", (100, 100)))], fake, grid=2)
    assert result[0]["caption"] == "cars in a parking lot; a man walking; a woman standing"