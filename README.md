# 📦 Box Eye – Intelligent Cargo Monitoring System

Box Eye is a smart logistics automation system that automates box counting during truck loading operations.  
It integrates **YOLOv8 (Deep Learning)** with a **Spring Boot backend** for real-time detection, live camera streaming, and a demo upload feature — all accessible through a secure web dashboard.

---

## 🏗 System Architecture

```mermaid
graph TD
    subgraph Edge_Layer["Edge Layer (Vision Engine)"]
        A[Live Camera Feed] --> B{YOLOv8 Engine}
        B -->|Detect & Track| C[Unique Box Counting]
        C -->|HTTP POST JSON| D[REST API Client]
        E[Demo Upload] --> B
    end

    subgraph Stream_Layer["Streaming Layer (Flask)"]
        A --> F[MJPEG Stream Server]
        F -->|Port 5000| G[Browser Video Feed]
    end

    subgraph Service_Layer["Service Layer (Spring Boot)"]
        D --> H[DetectionApiController]
        H --> I[DetectionService]
        J[Web Dashboard UI] --> K[Spring Security]
        L[DemoController] -->|Subprocess| B
    end

    subgraph Data_Layer["Data Layer (H2 / MySQL)"]
        I --> M[(Detection DB)]
        K --> M
    end

    M -->|Live Analytics| J
```

---

## 🔄 Technical Workflow

### 1. Detection Layer
- Captures live frames using OpenCV
- YOLOv8 detects cargo boxes with confidence threshold filtering
- **Confirmation-based tracking** — IDs must persist for 3+ frames before counting (prevents overcounting from flickering detections)
- Frame skipping (every 2nd frame) + reduced inference resolution (`imgsz=480`) for faster processing

### 2. Streaming Layer
- Flask MJPEG server streams live camera feed with bounding box overlays
- Start/Stop controls via REST API
- Real-time stats endpoint for the dashboard

### 3. Demo Layer
- Upload images (JPG, PNG, WebP) or videos (MP4, AVI, MOV) through the web UI
- Server-side detection runs automatically via Python subprocess
- Annotated output displayed side-by-side with the original
- Video output re-encoded to H.264 for browser playback

### 4. Transmission Layer
- Python sends JSON payload via HTTP POST to Spring Boot REST API
- Detection counts persisted to database

### 5. Presentation Layer
- Thymeleaf + Bootstrap 5 responsive dashboard
- Chart.js for real-time loading analytics
- Live camera page with MJPEG stream embed

---

## 🛠 Tech Stack

### AI / ML
- Python 3.9+
- Ultralytics YOLOv8
- OpenCV
- imageio-ffmpeg (H.264 video encoding)

### Backend
- Java 17+
- Spring Boot 3.2.4
- Spring Data JPA / Hibernate
- H2 Database (in-memory, MySQL compatibility mode) — can switch to MySQL

### Streaming
- Flask + flask-cors
- MJPEG over HTTP

### Security
- Spring Security
- BCrypt Password Hashing

### Frontend
- Thymeleaf
- Bootstrap 5
- Chart.js

---

## 🚀 Installation & Setup

### 1️⃣ Backend Setup (Spring Boot)

The app uses **H2 in-memory database** by default — no database setup required.

> To use MySQL instead, update `application.properties` with your MySQL connection details.

Navigate to `User_Management_App/` and run:

```bash
mvn spring-boot:run
```

Access the dashboard at: **http://localhost:8080**

---

### 2️⃣ Vision Engine Setup (Python)

Navigate to `VisionBoxz_ML/` and install dependencies:

```bash
pip install ultralytics opencv-python requests flask flask-cors imageio-ffmpeg
```

Ensure the trained model file `best.pt` is present in the `VisionBoxz_ML/` directory.

#### Demo Mode (image/video upload)

Demo detection is triggered automatically from the web UI — no manual Python command needed.

#### Live Camera

Start the MJPEG stream server:

```bash
python stream_server.py
```

Then open **http://localhost:8080/live-camera** in your browser and click Start.

#### Standalone Detection

```bash
# Webcam
python main.py

# Image file
python main.py --source path/to/image.jpg

# Video file
python main.py --source path/to/video.mp4

# Headless mode (no GUI, outputs JSON)
python main.py --source path/to/file --headless --output-dir path/to/output
```

---

## 📡 API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/api/detection` | Save a detection event |
| `GET` | `/api/live` | Get latest detection data |
| `GET` | `/api/analytics/daily` | Daily detection counts |
| `GET` | `/api/analytics/weekly` | Weekly detection counts |
| `POST` | `/api/demo/upload` | Upload image/video for demo |
| `POST` | `/api/demo/detect` | Run detection on uploaded file |
| `GET` | `/api/demo/output/{file}` | Serve annotated output file |

### Sample Detection Payload

```json
{
  "totalCount": 7,
  "smallCount": 0,
  "mediumCount": 0,
  "largeCount": 7
}
```

---

## 📁 Project Structure

```
├── User_Management_App/          # Spring Boot Web Application
│   ├── src/main/java/.../
│   │   ├── Controller/
│   │   │   ├── HomeController.java       # Page routes
│   │   │   └── DemoController.java       # Demo upload & detection
│   │   ├── RestController/
│   │   │   └── DetectionApiController.java  # Detection REST API
│   │   ├── Entity/
│   │   │   ├── UserDtls.java             # User entity
│   │   │   └── DetectionLog.java         # Detection event entity
│   │   ├── Repository/
│   │   ├── Service/
│   │   └── SecurityConfig.java
│   ├── src/main/resources/
│   │   ├── application.properties
│   │   └── templates/
│   │       ├── index.html                # Dashboard
│   │       ├── demo.html                 # Demo upload page
│   │       ├── live.html                 # Live camera page
│   │       ├── analytics.html            # Analytics page
│   │       ├── login.html
│   │       └── register.html
│   └── pom.xml
├── VisionBoxz_ML/                # YOLOv8 Detection Engine
│   ├── main.py                   # Detection script (image/video/webcam)
│   ├── stream_server.py          # Flask MJPEG streaming server
│   └── best.pt                   # Trained YOLOv8 model
└── README.md
```

---

## ⚙️ Requirements

- Java 17+
- Python 3.9+
- Webcam (for live camera feature)

---

## ✨ Key Features

- **Real-time box detection** with YOLOv8 object tracking
- **Confirmation-based counting** — eliminates overcounting from flickering detections
- **Demo page** — drag-and-drop image/video upload with automatic detection
- **Live camera streaming** via MJPEG with start/stop controls
- **Browser-playable video output** — H.264 re-encoding with ffmpeg
- **Fast video processing** — frame skipping + reduced inference resolution
- **Secure authentication** with Spring Security + BCrypt
- **Live analytics dashboard** with Chart.js
- **REST API** for detection data

---

## 🔮 Future Enhancements

- Docker containerization
- Cloud deployment (AWS / Azure)
- Multi-camera support
- Size-based box classification (small/medium/large)
- Alert notification system

---
