"""YOLOE 탐지 전용 실험. Django, GMS, 프로젝트 모듈 없이 실행한다.

실행 예:
    python test.py santa_samples --preset current --conf 0.20 --tile-conf 0.30
    python test.py santa_samples --preset single --conf 0.10
    python test.py santa_samples --preset two --conf 0.10

이미지 한 장 또는 이미지 폴더를 전달한다.
모든 확대 구역을 검사해 YOLOE의 실제 반환 후보와 후처리 탈락 이유를 기록한다.
"""

import argparse
import csv
import time
from pathlib import Path

# ===== 실험 설정: 아래 값만 바꾸어도 된다 =====
WEIGHTS = "yoloe-26s-seg.pt"
DEVICE = "cpu"
SANTA_CLASSES = ["Santa Claus"]
OTHER_CLASSES = []

DEFAULT_CONF = 0.10            # 전체 검사 후보 수집 기준
TILE_CONFIDENCE = 0.10         # 실험에서 낮은 점수까지 관찰하는 확대 검사 기준
FULL_IMAGE_CONFIDENT = 0.35   # 기존 서비스가 확대를 생략하는 기준
TILE_FRACTION = 0.64
FULL_IMAGE_SIZE = 768
TILE_IMAGE_SIZE = 640
MAX_DET = 30
AGNOSTIC_NMS = False
ADD_CENTER_TILE = False
MIN_MASK_AREA_RATIO = 0.0005
# ===========================================

CURRENT_SANTA = [
    "Santa Claus",
    "person wearing a red Santa suit and a white beard",
    "side view of Santa Claus",
    "Santa Claus in profile",
    "back view of Santa Claus",
]
PRESETS = {
    "current": (CURRENT_SANTA, ["person in winter clothes"]),
    "no-other": (CURRENT_SANTA, []),
    "single": (["Santa Claus"], []),
    "two": (["Santa Claus", "person in Santa Claus costume"], []),
    "angles": (["Santa Claus", "side view of Santa Claus", "back view of Santa Claus"], []),
    "custom": (SANTA_CLASSES, OTHER_CLASSES),
}


def make_views(image, fraction, center):
    """전체와 4개 확대 이미지. 선택적으로 중앙을 추가한다."""
    w, h = image.size
    tw, th = max(1, round(w * fraction)), max(1, round(h * fraction))
    yield "whole", (0, 0), image
    origins = [
        ("top_left", 0, 0), ("top_right", w - tw, 0),
        ("bottom_left", 0, h - th), ("bottom_right", w - tw, h - th),
    ]
    if center:
        origins.append(("center", (w - tw) // 2, (h - th) // 2))
    for name, x, y in origins:
        yield name, (x, y), image.crop((x, y, x + tw, y + th))


def inspect_result(result, image, original_size, origin, classes, santa_count, view, full_threshold):
    """YOLOE 결과를 원본이 아닌 현재 검사 이미지 위에 그린다."""
    import cv2
    from PIL import ImageDraw

    output = image.copy()
    draw = ImageDraw.Draw(output)
    rows = []
    if result.boxes is None:
        return output, rows
    w, h = image.size
    ow, oh = original_size
    left, top = origin

    for i in range(len(result.boxes)):
        cid = int(result.boxes.cls[i].item())
        label = classes[cid] if 0 <= cid < len(classes) else str(cid)
        score = float(result.boxes.conf[i].item())
        x1, y1, x2, y2 = result.boxes.xyxy[i].tolist()
        is_santa = 0 <= cid < santa_count

        if not is_santa:
            reason = "other_class"
        elif result.masks is None:
            reason = "no_mask"
        elif ((left > 0 and x1 < 4) or (top > 0 and y1 < 4)
              or (left + w < ow and w - x2 < 4)
              or (top + h < oh and h - y2 < 4)):
            reason = "crop_edge"
        else:
            mask = result.masks.data[i].byte().cpu().numpy()
            if mask.sum() < ow * oh * MIN_MASK_AREA_RATIO:
                reason = "small_mask"
            else:
                contours, _ = cv2.findContours(mask, cv2.RETR_TREE, cv2.CHAIN_APPROX_SIMPLE)
                valid = any(
                    cv2.contourArea(c) >= 8
                    and len(cv2.approxPolyDP(c, max(.75, min(mask.shape) * .001), True)) >= 3
                    for c in contours
                )
                if not valid:
                    reason = "invalid_polygon"
                elif view == "whole" and score >= full_threshold:
                    reason = "whole_early_return"
                else:
                    reason = "valid_candidate"

        accepted = reason in {"whole_early_return", "valid_candidate"}
        color = "#26da72" if accepted else "#e75849"
        if result.masks is not None:
            mask = result.masks.data[i].byte().cpu().numpy()
            contours, _ = cv2.findContours(mask, cv2.RETR_TREE, cv2.CHAIN_APPROX_SIMPLE)
            for c in contours:
                pts = [tuple(map(int, p)) for p in c.reshape(-1, 2).tolist()]
                if len(pts) >= 3:
                    draw.line(pts + [pts[0]], fill=color, width=2)
        draw.rectangle((x1, y1, x2, y2), outline=color, width=3)
        # ASCII labels avoid system font issues on Windows and Linux.
        title = f"{label} {score:.3f} [{reason}]"
        label_y = max(0, y1 - 14)
        draw.text((max(0, x1), label_y), title, fill="white", stroke_width=1, stroke_fill="black")
        rows.append({
            "view": view, "class": label, "score": round(score, 5),
            "result": reason,
            "x1": round(x1 + left, 1), "y1": round(y1 + top, 1),
            "x2": round(x2 + left, 1), "y2": round(y2 + top, 1),
        })
    return output, rows


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path, help="이미지 한 장 또는 이미지 폴더")
    p.add_argument("--preset", choices=PRESETS, default="custom")
    p.add_argument("--conf", type=float, default=DEFAULT_CONF)
    p.add_argument("--tile-conf", type=float, default=TILE_CONFIDENCE)
    p.add_argument("--full-conf", type=float, default=FULL_IMAGE_CONFIDENT)
    p.add_argument("--fraction", type=float, default=TILE_FRACTION)
    p.add_argument("--center", action="store_true", default=ADD_CENTER_TILE)
    p.add_argument("--full-size", type=int, default=FULL_IMAGE_SIZE)
    p.add_argument("--tile-size", type=int, default=TILE_IMAGE_SIZE)
    p.add_argument("--max-det", type=int, default=MAX_DET)
    p.add_argument("--agnostic-nms", action="store_true", default=AGNOSTIC_NMS)
    p.add_argument("--weights", default=WEIGHTS)
    p.add_argument("--device", default=DEVICE)
    p.add_argument("--output", type=Path)
    a = p.parse_args()
    if not all(0 < x <= 1 for x in (a.conf, a.tile_conf, a.full_conf, a.fraction)):
        p.error("conf, tile-conf, full-conf, fraction은 0 초과 1 이하")
    if min(a.full_size, a.tile_size, a.max_det) < 1:
        p.error("size와 max-det은 양수")
    if a.source.is_dir():
        paths = sorted(x for x in a.source.iterdir() if x.is_file() and x.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"})
    elif a.source.is_file():
        paths = [a.source]
    else:
        p.error("이미지 또는 폴더가 없음")
    if not paths:
        p.error("검사할 이미지 없음")

    from PIL import Image
    from ultralytics import YOLOE

    santa, other = PRESETS[a.preset]
    classes = santa + other
    print("classes:", classes)
    print("whole conf:", a.conf, "tile conf:", max(a.conf, a.tile_conf))
    print("full early return:", a.full_conf)
    model = YOLOE(a.weights)
    model.set_classes(classes)
    output = a.output or Path(f"yoloe_results_{a.preset}_{a.conf:g}_{a.tile_conf:g}")
    output.mkdir(parents=True, exist_ok=True)
    all_rows = []
    for number, path in enumerate(paths, 1):
        with Image.open(path) as source:
            image = source.convert("RGB")
        folder = output / f"{number:03d}_{path.stem}"
        folder.mkdir(exist_ok=True)
        print(f"\n{path.name}")
        for view, origin, part in make_views(image, a.fraction, a.center):
            # 현재 서비스와 동일한 conf 설정, 단 원인 분석을 위해 조기 종료하지 않는다.
            conf = a.conf if view == "whole" else max(a.conf, a.tile_conf)
            imgsz = a.full_size if view == "whole" else a.tile_size
            start = time.perf_counter()
            result = model.predict(
                source=part, imgsz=imgsz, conf=conf, device=a.device,
                retina_masks=True, agnostic_nms=a.agnostic_nms,
                max_det=a.max_det, verbose=False,
            )[0]
            elapsed = time.perf_counter() - start
            annotated, rows = inspect_result(
                result, part, image.size, origin, classes, len(santa), view, a.full_conf
            )
            annotated.save(folder / f"{view}.png")
            print(f"  {view} ({elapsed:.2f}s)")
            if not rows:
                print("    no detection")
                rows = [{"view": view, "class": "", "score": "", "result": "no_detection"}]
            for row in rows:
                print(f"    {row['class']} {row['score']} {row['result']}")
                all_rows.append(dict(image=path.name, seconds=round(elapsed, 3), **row))

    with (output / "results.csv").open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=[
            "image", "view", "class", "score", "result", "x1", "y1", "x2", "y2", "seconds"
        ])
        writer.writeheader()
        writer.writerows(all_rows)
    print("\nSaved:", output)
    print("Each row is a detection in ONE view, not a unique Santa.")
    print("Color verification and IoU merging are not implemented here.")


if __name__ == "__main__":
    main()
