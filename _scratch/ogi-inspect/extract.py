import sys
import os

import cv2
import numpy as np


def main() -> int:
    src, out_dir = sys.argv[1], sys.argv[2]
    os.makedirs(out_dir, exist_ok=True)

    cap = cv2.VideoCapture(src)
    if not cap.isOpened():
        print("cannot open video", file=sys.stderr)
        return 1

    fps = cap.get(cv2.CAP_PROP_FPS)
    count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    duration = count / fps if fps else 0.0
    print(f"fps={fps:.3f} frames={count} size={width}x{height} duration={duration:.2f}s")

    sample_n = 12
    idxs = np.linspace(0, max(count - 1, 0), sample_n).astype(int)
    frames = []
    for i in idxs:
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(i))
        ok, frame = cap.read()
        if not ok:
            print(f"frame {i} read failed", file=sys.stderr)
            continue
        t = i / fps if fps else 0.0
        path = os.path.join(out_dir, f"frame_{int(i):05d}_{t:06.2f}s.png")
        cv2.imwrite(path, frame)
        frames.append((i, t, frame))
    cap.release()

    if not frames:
        print("no frames extracted", file=sys.stderr)
        return 1

    tile_w = 480
    scale = tile_w / width
    tile_h = int(height * scale)
    cols, rows = 4, 3
    sheet = np.zeros((rows * (tile_h + 24), cols * tile_w, 3), dtype=np.uint8)
    for n, (i, t, frame) in enumerate(frames[: cols * rows]):
        r, c = divmod(n, cols)
        small = cv2.resize(frame, (tile_w, tile_h), interpolation=cv2.INTER_AREA)
        y = r * (tile_h + 24)
        sheet[y : y + tile_h, c * tile_w : (c + 1) * tile_w] = small
        cv2.putText(
            sheet,
            f"#{i} t={t:.2f}s",
            (c * tile_w + 6, y + tile_h + 17),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.5,
            (255, 255, 255),
            1,
            cv2.LINE_AA,
        )
    sheet_path = os.path.join(out_dir, "contact_sheet.png")
    cv2.imwrite(sheet_path, sheet)
    print("wrote", sheet_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
