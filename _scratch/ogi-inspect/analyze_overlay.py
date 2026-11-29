import csv
import os
import sys

import cv2
import numpy as np


def main() -> int:
    src, out_dir = sys.argv[1], sys.argv[2]
    os.makedirs(out_dir, exist_ok=True)

    cap = cv2.VideoCapture(src)
    if not cap.isOpened():
        print("cannot open video", file=sys.stderr)
        return 1
    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    step = max(1, round(fps / 5))
    logo_x, logo_y = int(0.86 * width), int(0.80 * height)

    freq = np.zeros((height, width), dtype=np.float64)
    rows = []
    annotated = []
    idx = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        if idx % step != 0:
            idx += 1
            continue
        t = idx / fps
        hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
        mask = ((hsv[:, :, 1] >= 90) & (hsv[:, :, 2] >= 70)).astype(np.uint8) * 255
        mask[logo_y:, logo_x:] = 0
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
        n, lab, stats, _ = cv2.connectedComponentsWithStats(mask, 8)
        keep = np.zeros_like(mask)
        for i in range(1, n):
            if stats[i, cv2.CC_STAT_AREA] >= 40:
                keep[lab == i] = 255

        ys, xs = np.nonzero(keep)
        area = int(len(xs))
        if area:
            cx, cy = float(xs.mean()), float(ys.mean())
            hue = hsv[:, :, 0][keep > 0]
            red = float(((hue < 15) | (hue > 165)).mean())
            yellow = float(((hue >= 15) & (hue < 35)).mean())
            green = float(((hue >= 35) & (hue < 90)).mean())
            severity = red * 1.0 + yellow * 0.6 + green * 0.3
            pts = np.stack([xs, ys], axis=1).astype(np.float32)
            cov = np.cov((pts - pts.mean(0)).T)
            vals, vecs = np.linalg.eigh(cov)
            order = vals.argsort()[::-1]
            vals, vecs = vals[order], vecs[:, order]
            elong = float(np.sqrt(vals[0] / max(vals[1], 1e-6)))
            ang = float(np.degrees(np.arctan2(vecs[1, 0], vecs[0, 0])))
            if ang < 0:
                ang += 180.0
            freq[ys, xs] += 1.0
        else:
            cx = cy = elong = ang = red = yellow = green = severity = float("nan")

        rows.append(
            dict(
                t=round(t, 3),
                area=area,
                cx=round(cx, 2) if area else "",
                cy=round(cy, 2) if area else "",
                red=round(red, 4) if area else "",
                yellow=round(yellow, 4) if area else "",
                green=round(green, 4) if area else "",
                severity=round(severity, 4) if area else "",
                elong=round(elong, 3) if area else "",
                axis_deg=round(ang, 2) if area else "",
            )
        )
        if int(round(t)) % 1 == 0 and abs(t - round(t)) < 1e-6 and area:
            annotated.append((frame.copy(), keep, (cx, cy), t, area, severity))
        idx += 1
    cap.release()

    # long-term accumulation map -> stable source point
    lower = freq.copy()
    lower[: int(0.50 * height), :] = 0
    if lower.max() > 0:
        sy, sx = np.unravel_index(int(lower.argmax()), lower.shape)
    else:
        sx = sy = -1

    # fill direction from source to centroid, and velocity from centroid deltas
    prev = None
    for r in rows:
        if r["area"]:
            if sx >= 0:
                dx, dy = r["cx"] - sx, r["cy"] - sy
                r["src_dir_deg"] = round(float(np.degrees(np.arctan2(dy, dx))) % 360.0, 2)
            else:
                r["src_dir_deg"] = ""
            if prev is not None:
                dt = r["t"] - prev["t"]
                vx, vy = (r["cx"] - prev["cx"]) / dt, (r["cy"] - prev["cy"]) / dt
                r["v_px_s"] = round(float(np.hypot(vx, vy)), 2)
                r["vel_dir_deg"] = round(float(np.degrees(np.arctan2(vy, vx))) % 360.0, 2)
            else:
                r["v_px_s"] = r["vel_dir_deg"] = ""
            prev = r
        else:
            r["src_dir_deg"] = r["v_px_s"] = r["vel_dir_deg"] = ""

    csv_path = os.path.join(out_dir, "plume_timeline.csv")
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    norm = (freq / max(freq.max(), 1.0) * 255).astype(np.uint8)
    heat = cv2.applyColorMap(norm, cv2.COLORMAP_JET)
    cv2.drawMarker(heat, (sx, sy), (255, 255, 255), cv2.MARKER_CROSS, 24, 2)
    cv2.imwrite(os.path.join(out_dir, "accumulation_heatmap.png"), heat)

    for frame, mask, (cx, cy), t, area, severity in annotated:
        contour, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        cv2.drawContours(frame, contour, -1, (0, 255, 0), 2)
        cv2.circle(frame, (int(cx), int(cy)), 8, (255, 255, 255), 2)
        if sx >= 0:
            cv2.drawMarker(frame, (sx, sy), (255, 255, 255), cv2.MARKER_CROSS, 20, 2)
            cv2.arrowedLine(frame, (sx, sy), (int(cx), int(cy)), (255, 255, 255), 2, tipLength=0.08)
        cv2.putText(
            frame,
            f"t={t:.0f}s area={area} sev={severity:.2f}",
            (12, 28),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            (255, 255, 255),
            2,
            cv2.LINE_AA,
        )
        cv2.imwrite(os.path.join(out_dir, f"annotated_{int(round(t)):03d}s.png"), frame)

    vis = [r for r in rows if r["area"]]
    print(f"sampled={len(rows)} detections={len(vis)} source=({sx},{sy})")
    if vis:
        print(
            "first=%.2fs last=%.2fs max_area=%d mean_area=%.0f peak_severity=%.2f mean_source_dir=%.1f deg"
            % (
                vis[0]["t"],
                vis[-1]["t"],
                max(r["area"] for r in vis),
                float(np.mean([r["area"] for r in vis])),
                max(r["severity"] for r in vis),
                float(np.mean([r["src_dir_deg"] for r in vis])),
            )
        )
    print("csv:", csv_path)

    print("\n  t      area   cx     cy    red   yel   grn  sev   elong axis  s_dir vel")
    for r in rows:
        if r["t"] % 2 == 0 and r["area"]:
            print(
                f"{r['t']:5.1f} {r['area']:6d} {r['cx']:6.0f} {r['cy']:6.0f} "
                f"{r['red']:5.2f} {r['yellow']:5.2f} {r['green']:5.2f} {r['severity']:5.2f} "
                f"{r['elong']:5.2f} {r['axis_deg']:5.0f} {r['src_dir_deg']:6.0f} {str(r['v_px_s']):>6}"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
