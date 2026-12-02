# VLM Tiling Experiment

**Clip:** Pexels video 7409037, 34 s, 4K (3840×2160) aerial footage of a crowded parking
area with people and cars. 17 frames sampled (one every 2 s).
**Model:** BLIP-base (`Salesforce/blip-image-captioning-base`) on CPU, no GPU.

## The problem

With the whole frame, BLIP described every frame as "a parking lot full of cars", even
though many people are clearly visible in the video. BLIP resizes every image to about
384×384 pixels before looking at it, so people in a 4K drone frame shrink to a few pixels,
and the one-sentence caption only describes the dominant content: the cars.

## The fix: tiling

Each frame is split into a grid (2×2 or 3×3) and every tile is captioned separately.
Each tile covers a smaller area, so people become large enough to be noticed. The unique
tile captions are joined with ";".

## Results

| Setting | Seconds/frame | Frames with person | Frames with vehicle | Example caption |
|---|---|---|---|---|
| Whole frame (1×1) | 0.87 | 0/17 | 17/17 | a parking lot full of cars |
| 2×2 tiles | 2.76 | 13/17 | 17/17 | a parking lot full of cars; a parking lot with many cars parked in it; a group of people standing around a parking lot |
| 3×3 tiles | 5.95 | 16/17 | 17/17 | a crowd of people standing around a parking lot; a woman is standing in front of a car; a parking lot full of cars; … |

"Frames with person" counts frames in which a person was mentioned, not individual people.

## Trade-off

- 2×2 is about 3× slower and 3×3 about 7× slower than the whole frame.
- Fine for offline processing of recorded video; too slow for real time on a CPU.
- A person standing on the border between two tiles may be cut in half and missed.

## Second finding: plurals

BLIP writes plurals ("cars", "men"), but the extractor only knew singular words, so at
first 0/17 frames produced any events. Fixed with plural normalisation
(`normalize()` in `extractor.py`) and a test (`test_plurals_are_normalised`).

## Manual check

<Write what you saw, e.g.: "I opened several saved frames next to their 3×3 captions;
the people mentioned in the captions are visible in the images.">

## Alerts

0 alerts for all settings, which is correct: the clip is a 34-second daytime scene
(start time set to 12:00) with no suspicious actions, so no rule applies.

## Conclusion

I used 3×3 tiling for the demo: it found people in 16 of 17 frames. The extra captioning
time (5.95 s/frame) is acceptable because the video is processed offline, before replay.