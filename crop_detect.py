import subprocess, re, json, os
from collections import Counter

try:
    probe_raw = subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=width,height,duration",
        "-show_entries", "format=duration",
        "-of", "json", "input.mkv"
    ])
    probe = json.loads(probe_raw.decode("utf-8", errors="ignore"))

    stream = probe["streams"][0]
    src_w = int(stream["width"])
    src_h = int(stream["height"])
    
    dur_str = stream.get("duration") or probe.get("format", {}).get("duration") or "3600"
    duration = float(dur_str)

    print(f"Source file: {src_w}x{src_h}, Duration: {duration:.1f}s")

    # Sample 5 distinct points (15%, 30%, 50%, 70%, 85%) to avoid intro/outro logos
    sample_times = [duration * p for p in [0.15, 0.30, 0.50, 0.70, 0.85]]
    crops = []

    for t in sample_times:
        cmd = [
            "ffmpeg", "-hide_banner", "-ss", str(int(t)), "-t", "15",
            "-i", "input.mkv", "-map", "0:v:0", "-an", "-sn", "-dn",
            "-vf", "cropdetect=limit=24:round=2:reset=0", "-f", "null", "-"
        ]
        res = subprocess.run(cmd, capture_output=True, text=True)
        matches = re.findall(r"crop=(\d+:\d+:\d+:\d+)", res.stderr)
        crops.extend(matches)

    crop_filter = ""
    if crops:
        most_common_crop, count = Counter(crops).most_common(1)[0]
        cw, ch, cx, cy = [int(v) for v in most_common_crop.split(":")]
        print(f"Detected raw crop: crop={cw}:{ch}:{cx}:{cy} ({count} samples out of {len(crops)})")

        # 1. If cropped size is within 16px of source, skip crop (full frame)
        if (src_w - cw) <= 16 and (src_h - ch) <= 16:
            print("Diff is under 16px -> Keeping full frame")
            crop_filter = ""
        # 2. Side-pillarbox guard: if height is full but small width cropped, ignore (intro/dark edges)
        elif (src_w - cw) <= (src_w * 0.10) and (src_h - ch) <= 16:
            print("Minor horizontal difference -> Ignoring false side crop")
            crop_filter = ""
        else:
            # If top/bottom letterbox, keep full width
            if (src_w - cw) <= 32:
                cw = src_w
                cx = 0
            crop_filter = f"crop={cw}:{ch}:{cx}:{cy}"

    print(f"Final Crop Filter: {crop_filter if crop_filter else 'None (Full Frame)'}")
    with open(os.environ.get("GITHUB_ENV", "env.txt"), "a", encoding="utf-8") as env:
        if crop_filter:
            env.write(f"CROP_FILTER={crop_filter},\n")
        else:
            env.write("CROP_FILTER=\n")
except Exception as e:
    print(f"Crop detection exception: {e}")
    with open(os.environ.get("GITHUB_ENV", "env.txt"), "a", encoding="utf-8") as env:
        env.write("CROP_FILTER=\n")
