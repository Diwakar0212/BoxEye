import cv2
import os
import sys
import json
import argparse
import subprocess
import requests
from ultralytics import YOLO

try:
    import imageio_ffmpeg
    FFMPEG_PATH = imageio_ffmpeg.get_ffmpeg_exe()
except ImportError:
    FFMPEG_PATH = "ffmpeg"  # fallback to system ffmpeg

parser = argparse.ArgumentParser(description='Box Eye - YOLOv8 Detection')
parser.add_argument('--source', type=str, default='0',
                    help='Video/image file path, or 0 for webcam (default: 0)')
parser.add_argument('--headless', action='store_true',
                    help='Run without GUI (for server-side processing)')
parser.add_argument('--output-dir', type=str, default=None,
                    help='Output directory (default: <source_dir>/output)')
args = parser.parse_args()

# 1. Model Setup
script_dir = os.path.dirname(os.path.abspath(__file__))
model_path = os.path.join(script_dir, 'best.pt')
model = YOLO(model_path)

# Determine source: webcam (0) or file path
source = args.source
is_webcam = source == '0'
if is_webcam:
    cap = cv2.VideoCapture(0)
else:
    if not os.path.exists(source):
        print(json.dumps({"error": f"File not found: {source}"}))
        sys.exit(1)
    cap = cv2.VideoCapture(source)

# Backend URL (Spring Boot)
API_URL = "http://localhost:8080/api/detection"

count = 0
confirmed_ids = set()     # IDs that have been counted
candidate_ids = {}          # ID -> number of frames seen (not yet confirmed)
MIN_FRAMES = 3              # Frames an ID must persist before being counted

# For file mode: determine if image or video and set up output writer
is_image = False
out_writer = None
output_path = None

if not is_webcam:
    ext = os.path.splitext(source)[1].lower()
    basename = os.path.basename(source)

    if args.output_dir:
        output_dir = args.output_dir
    else:
        output_dir = os.path.join(os.path.dirname(source), "output")
    os.makedirs(output_dir, exist_ok=True)

    # Always produce .jpg for images, .mp4 for videos
    name_no_ext = os.path.splitext(basename)[0]
    if ext in ['.jpg', '.jpeg', '.png', '.bmp', '.webp']:
        is_image = True
        output_path = os.path.join(output_dir, "result_" + name_no_ext + ".jpg")
    else:
        is_image = False
        output_path = os.path.join(output_dir, "result_" + name_no_ext + ".mp4")

if is_image and not is_webcam:
    # Process single image
    frame = cv2.imread(source)
    if frame is None:
        print(json.dumps({"error": f"Could not read image: {source}"}))
        sys.exit(1)

    results = model.predict(frame, conf=0.5)
    if results[0].boxes is not None and len(results[0].boxes) > 0:
        boxes = results[0].boxes.xyxy.int().cpu().tolist()
        count = len(boxes)
        for i, box in enumerate(boxes):
            cv2.rectangle(frame, (box[0], box[1]), (box[2], box[3]), (0, 255, 0), 2)
            cv2.putText(frame, f"Box {i+1}", (box[0], box[1]-10),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)

    cv2.putText(frame, f"Total Boxes: {count}", (50, 50),
                cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 255), 3)

    # Save annotated image
    if output_path:
        cv2.imwrite(output_path, frame)

    # Send to backend
    try:
        data = {"totalCount": count, "smallCount": 0, "mediumCount": 0, "largeCount": count}
        requests.post(API_URL, json=data)
    except Exception:
        pass

    # Output JSON result for headless mode
    output_filename = os.path.basename(output_path) if output_path else ""
    result = {"totalCount": count, "smallCount": 0, "mediumCount": 0, "largeCount": count, "outputFile": output_filename}
    print(json.dumps(result))

    if not args.headless:
        cv2.imshow("Box Eye Demo", frame)
        cv2.waitKey(0)
        cv2.destroyAllWindows()

else:
    # Video or webcam mode
    PROCESS_EVERY_N = 2  # Only run YOLO on every Nth frame for speed
    frame_num = 0
    last_boxes = []       # Cached bounding boxes from last detection
    last_ids = []         # Cached track IDs from last detection
    temp_output_path = None

    while cap.isOpened():
        success, frame = cap.read()
        if success:
            # Set up video writer on first frame (for file mode)
            if not is_webcam and out_writer is None and output_path:
                h, w = frame.shape[:2]
                fps = cap.get(cv2.CAP_PROP_FPS) or 25
                fourcc = cv2.VideoWriter_fourcc(*'mp4v')
                # Write to a temp file first, then re-encode to H.264
                temp_output_path = output_path + '.tmp.mp4'
                out_writer = cv2.VideoWriter(temp_output_path, fourcc, fps, (w, h))

            frame_num += 1
            run_detection = (frame_num % PROCESS_EVERY_N == 1) or is_webcam

            if run_detection:
                results = model.track(frame, persist=True, conf=0.5, imgsz=480)

                current_frame_ids = set()
                if results[0].boxes.id is not None:
                    last_boxes = results[0].boxes.xyxy.int().cpu().tolist()
                    last_ids = results[0].boxes.id.int().cpu().tolist()

                    for box, tid in zip(last_boxes, last_ids):
                        current_frame_ids.add(tid)

                        if tid not in confirmed_ids:
                            candidate_ids[tid] = candidate_ids.get(tid, 0) + 1
                            if candidate_ids[tid] >= MIN_FRAMES:
                                confirmed_ids.add(tid)
                                count += 1
                                del candidate_ids[tid]

                    # Remove candidates that disappeared
                    disappeared = [cid for cid in candidate_ids if cid not in current_frame_ids]
                    for cid in disappeared:
                        del candidate_ids[cid]
                else:
                    last_boxes = []
                    last_ids = []

            # Draw cached bounding boxes on every frame (including skipped ones)
            for box, tid in zip(last_boxes, last_ids):
                color = (0, 255, 0) if tid in confirmed_ids else (0, 255, 255)
                cv2.rectangle(frame, (box[0], box[1]), (box[2], box[3]), color, 2)
                label = f"ID: {tid}" if tid in confirmed_ids else f"ID: {tid}?"
                cv2.putText(frame, label, (box[0], box[1]-10),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)

            cv2.putText(frame, f"Total Boxes: {count}", (50, 50),
                        cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 255), 3)

            # Write frame to output video
            if out_writer:
                out_writer.write(frame)

            if not args.headless:
                cv2.imshow("Box Eye Live", frame)
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break
        else:
            break

    cap.release()
    if out_writer:
        out_writer.release()
    if not args.headless:
        cv2.destroyAllWindows()

    # Re-encode to H.264 for browser playability
    if temp_output_path and os.path.exists(temp_output_path) and output_path:
        try:
            subprocess.run([
                FFMPEG_PATH, '-y', '-i', temp_output_path,
                '-c:v', 'libx264', '-preset', 'fast', '-crf', '23',
                '-movflags', '+faststart',
                '-pix_fmt', 'yuv420p',
                output_path
            ], check=True, capture_output=True, timeout=300)
            os.remove(temp_output_path)
        except Exception:
            # Fallback: rename temp file as output if ffmpeg fails
            if os.path.exists(temp_output_path):
                if os.path.exists(output_path):
                    os.remove(output_path)
                os.rename(temp_output_path, output_path)

    # Send final count to backend
    try:
        data = {"totalCount": count, "smallCount": 0, "mediumCount": 0, "largeCount": count}
        requests.post(API_URL, json=data, timeout=5)
    except Exception:
        pass

    # Output JSON result for headless mode
    output_filename = os.path.basename(output_path) if output_path else ""
    result = {"totalCount": count, "smallCount": 0, "mediumCount": 0, "largeCount": count, "outputFile": output_filename}
    print(json.dumps(result))