"""
Box Eye - Live MJPEG Stream Server
Streams YOLOv8-annotated webcam frames over HTTP for the VisionBox dashboard.
Run: python stream_server.py
Access: http://localhost:5000/video_feed
"""
import cv2
import threading
import time
import requests
from flask import Flask, Response, jsonify
from flask_cors import CORS
from ultralytics import YOLO
import os

app = Flask(__name__)
CORS(app)

# --- Configuration ---
YOLO_MODEL = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'best.pt')
CAMERA_INDEX = 0
BACKEND_API = "http://localhost:8080/api/detection"
CONFIDENCE = 0.5

# --- Shared State ---
lock = threading.Lock()
output_frame = None
latest_stats = {"totalCount": 0, "smallCount": 0, "mediumCount": 0, "largeCount": 0}
stream_active = False
stream_thread = None


def detection_loop():
    """Capture webcam frames, run YOLO tracking, annotate and share."""
    global output_frame, latest_stats, stream_active

    model = YOLO(YOLO_MODEL)
    cap = cv2.VideoCapture(CAMERA_INDEX)

    if not cap.isOpened():
        print("ERROR: Cannot open camera")
        stream_active = False
        return

    count = 0
    confirmed_ids = set()     # IDs that have been counted
    candidate_ids = {}        # ID -> frames seen
    MIN_FRAMES = 3
    last_api_time = 0

    print("Camera stream started")
    while stream_active:
        success, frame = cap.read()
        if not success:
            time.sleep(0.01)
            continue

        results = model.track(frame, persist=True, conf=CONFIDENCE, verbose=False)

        current_frame_ids = set()
        if results[0].boxes.id is not None:
            boxes = results[0].boxes.xyxy.int().cpu().tolist()
            ids = results[0].boxes.id.int().cpu().tolist()

            for box, track_id in zip(boxes, ids):
                current_frame_ids.add(track_id)

                if track_id not in confirmed_ids:
                    candidate_ids[track_id] = candidate_ids.get(track_id, 0) + 1
                    if candidate_ids[track_id] >= MIN_FRAMES:
                        confirmed_ids.add(track_id)
                        count += 1
                        del candidate_ids[track_id]

                # Green if confirmed, yellow if candidate
                color = (0, 255, 0) if track_id in confirmed_ids else (0, 255, 255)
                cv2.rectangle(frame, (box[0], box[1]), (box[2], box[3]), color, 2)
                label = f"ID: {track_id}" if track_id in confirmed_ids else f"ID: {track_id}?"
                cv2.putText(frame, label, (box[0], box[1] - 10),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)

        # Remove candidates that disappeared
        disappeared = [cid for cid in candidate_ids if cid not in current_frame_ids]
        for cid in disappeared:
            del candidate_ids[cid]

        # Draw total count
        cv2.putText(frame, f"Total Boxes: {count}", (50, 50),
                    cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 255), 3)

        # Update shared frame
        with lock:
            output_frame = frame.copy()
            latest_stats = {
                "totalCount": count,
                "smallCount": 0,
                "mediumCount": 0,
                "largeCount": count
            }

        # Send to Spring Boot backend every 2 seconds
        now = time.time()
        if now - last_api_time > 2:
            last_api_time = now
            try:
                requests.post(BACKEND_API, json=latest_stats, timeout=2)
            except Exception:
                pass

    cap.release()
    print("Camera stream stopped")


def generate_frames():
    """Yield MJPEG frames for the HTTP response."""
    global output_frame
    while True:
        with lock:
            if output_frame is None:
                time.sleep(0.05)
                continue
            _, buffer = cv2.imencode('.jpg', output_frame, [cv2.IMWRITE_JPEG_QUALITY, 70])
            frame_bytes = buffer.tobytes()

        yield (b'--frame\r\n'
               b'Content-Type: image/jpeg\r\n\r\n' + frame_bytes + b'\r\n')
        time.sleep(0.033)  # ~30 FPS cap


@app.route('/video_feed')
def video_feed():
    """MJPEG stream endpoint."""
    return Response(generate_frames(),
                    mimetype='multipart/x-mixed-replace; boundary=frame')


@app.route('/stats')
def stats():
    """Return current detection stats as JSON."""
    with lock:
        return jsonify(latest_stats)


@app.route('/start', methods=['POST'])
def start_stream():
    """Start the camera detection loop."""
    global stream_active, stream_thread
    if stream_active:
        return jsonify({"status": "already running"})

    stream_active = True
    stream_thread = threading.Thread(target=detection_loop, daemon=True)
    stream_thread.start()
    return jsonify({"status": "started"})


@app.route('/stop', methods=['POST'])
def stop_stream():
    """Stop the camera detection loop."""
    global stream_active
    stream_active = False
    return jsonify({"status": "stopped"})


@app.route('/status')
def stream_status():
    """Check if stream is running."""
    return jsonify({"active": stream_active})


if __name__ == '__main__':
    # Auto-start the detection loop
    stream_active = True
    stream_thread = threading.Thread(target=detection_loop, daemon=True)
    stream_thread.start()

    print("Stream server running at http://localhost:5000")
    print("Video feed: http://localhost:5000/video_feed")
    app.run(host='0.0.0.0', port=5000, threaded=True)
