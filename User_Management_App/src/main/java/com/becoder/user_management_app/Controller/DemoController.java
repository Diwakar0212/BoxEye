package com.becoder.user_management_app.Controller;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.core.io.Resource;
import org.springframework.core.io.UrlResource;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.stereotype.Controller;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.multipart.MultipartFile;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStreamReader;
import java.net.MalformedURLException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.nio.file.StandardCopyOption;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.TimeUnit;

@Controller
public class DemoController {

    private final Path uploadDir;
    private final String pythonExe;
    private final Path mlScriptDir;

    public DemoController(@Value("${file.upload-dir:uploads}") String uploadPath,
                          @Value("${python.executable:python}") String pythonExe,
                          @Value("${ml.script-dir:}") String mlScriptDir) throws IOException {
        this.uploadDir = Paths.get(uploadPath).toAbsolutePath().normalize();
        Files.createDirectories(this.uploadDir);
        Files.createDirectories(this.uploadDir.resolve("output"));
        this.pythonExe = pythonExe;

        if (mlScriptDir.isEmpty()) {
            // Auto-detect: go up from the Spring Boot project to find VisionBoxz_ML
            this.mlScriptDir = this.uploadDir.getParent().getParent().resolve("VisionBoxz_ML").normalize();
        } else {
            this.mlScriptDir = Paths.get(mlScriptDir).toAbsolutePath().normalize();
        }
    }

    @GetMapping("/demo")
    public String demoPage() {
        return "demo";
    }

    @PostMapping("/api/demo/upload")
    @ResponseBody
    public ResponseEntity<?> uploadFile(@RequestParam("file") MultipartFile file) throws IOException {
        String originalName = file.getOriginalFilename();
        if (originalName == null || originalName.isBlank()) {
            return ResponseEntity.badRequest().body(Map.of("error", "No file selected"));
        }

        // Validate file type
        String contentType = file.getContentType();
        if (contentType == null || (!contentType.startsWith("image/") && !contentType.startsWith("video/"))) {
            return ResponseEntity.badRequest().body(Map.of("error", "Only image and video files are allowed"));
        }

        // Generate safe filename
        String extension = originalName.contains(".") ? originalName.substring(originalName.lastIndexOf('.')) : "";
        String safeFilename = UUID.randomUUID() + extension;

        Path targetPath = this.uploadDir.resolve(safeFilename).normalize();
        if (!targetPath.startsWith(this.uploadDir)) {
            return ResponseEntity.badRequest().body(Map.of("error", "Invalid file path"));
        }

        Files.copy(file.getInputStream(), targetPath, StandardCopyOption.REPLACE_EXISTING);

        return ResponseEntity.ok(Map.of(
                "filename", safeFilename,
                "originalName", originalName,
                "type", contentType.startsWith("image/") ? "image" : "video",
                "url", "/api/demo/files/" + safeFilename
        ));
    }

    @GetMapping("/api/demo/files/{filename:.+}")
    @ResponseBody
    public ResponseEntity<Resource> serveFile(@PathVariable String filename) throws MalformedURLException {
        Path filePath = this.uploadDir.resolve(filename).normalize();
        if (!filePath.startsWith(this.uploadDir)) {
            return ResponseEntity.badRequest().build();
        }

        Resource resource = new UrlResource(filePath.toUri());
        if (!resource.exists()) {
            // Check in output folder
            filePath = this.uploadDir.resolve("output").resolve(filename).normalize();
            if (!filePath.startsWith(this.uploadDir)) {
                return ResponseEntity.badRequest().build();
            }
            resource = new UrlResource(filePath.toUri());
        }
        if (!resource.exists()) {
            return ResponseEntity.notFound().build();
        }

        String contentType = "application/octet-stream";
        String name = filename.toLowerCase();
        if (name.endsWith(".mp4") || name.endsWith(".avi") || name.endsWith(".mov")) {
            contentType = "video/mp4";
        } else if (name.endsWith(".jpg") || name.endsWith(".jpeg")) {
            contentType = "image/jpeg";
        } else if (name.endsWith(".png")) {
            contentType = "image/png";
        } else if (name.endsWith(".webm")) {
            contentType = "video/webm";
        }

        return ResponseEntity.ok()
                .contentType(MediaType.parseMediaType(contentType))
                .header(HttpHeaders.CONTENT_DISPOSITION, "inline; filename=\"" + filename + "\"")
                .body(resource);
    }

    @GetMapping("/api/demo/output/{filename:.+}")
    @ResponseBody
    public ResponseEntity<Resource> serveOutputFile(@PathVariable String filename) throws MalformedURLException {
        Path filePath = this.uploadDir.resolve("output").resolve(filename).normalize();
        if (!filePath.startsWith(this.uploadDir)) {
            return ResponseEntity.badRequest().build();
        }

        Resource resource = new UrlResource(filePath.toUri());
        if (!resource.exists()) {
            return ResponseEntity.notFound().build();
        }

        String contentType = "application/octet-stream";
        String name = filename.toLowerCase();
        if (name.endsWith(".mp4") || name.endsWith(".avi") || name.endsWith(".mov")) {
            contentType = "video/mp4";
        } else if (name.endsWith(".jpg") || name.endsWith(".jpeg")) {
            contentType = "image/jpeg";
        } else if (name.endsWith(".png")) {
            contentType = "image/png";
        }

        return ResponseEntity.ok()
                .contentType(MediaType.parseMediaType(contentType))
                .header(HttpHeaders.CONTENT_DISPOSITION, "inline; filename=\"" + filename + "\"")
                .body(resource);
    }

    @PostMapping("/api/demo/detect")
    @ResponseBody
    public ResponseEntity<?> runDetection(@RequestBody Map<String, String> request) {
        String filename = request.get("filename");
        if (filename == null || filename.isBlank()) {
            return ResponseEntity.badRequest().body(Map.of("error", "No filename provided"));
        }

        // Sanitize filename - only allow alphanumeric, dash, underscore, dot
        if (!filename.matches("[a-zA-Z0-9._-]+")) {
            return ResponseEntity.badRequest().body(Map.of("error", "Invalid filename"));
        }

        Path sourcePath = this.uploadDir.resolve(filename).normalize();
        if (!sourcePath.startsWith(this.uploadDir) || !Files.exists(sourcePath)) {
            return ResponseEntity.badRequest().body(Map.of("error", "File not found"));
        }

        Path outputDir = this.uploadDir.resolve("output").toAbsolutePath().normalize();
        Path mainPy = this.mlScriptDir.resolve("main.py");

        if (!Files.exists(mainPy)) {
            return ResponseEntity.internalServerError()
                    .body(Map.of("error", "ML script not found at: " + mainPy));
        }

        try {
            ProcessBuilder pb = new ProcessBuilder(
                    pythonExe, mainPy.toString(),
                    "--source", sourcePath.toString(),
                    "--output-dir", outputDir.toString(),
                    "--headless"
            );
            pb.directory(this.mlScriptDir.toFile());
            pb.redirectErrorStream(true);
            Process process = pb.start();

            // Read output
            StringBuilder output = new StringBuilder();
            try (BufferedReader reader = new BufferedReader(new InputStreamReader(process.getInputStream()))) {
                String line;
                while ((line = reader.readLine()) != null) {
                    output.append(line).append("\n");
                }
            }

            boolean finished = process.waitFor(300, TimeUnit.SECONDS);
            if (!finished) {
                process.destroyForcibly();
                return ResponseEntity.internalServerError()
                        .body(Map.of("error", "Detection timed out"));
            }

            // Parse the last line as JSON result
            String rawOutput = output.toString().trim();
            String[] lines = rawOutput.split("\n");
            String lastLine = lines[lines.length - 1].trim();

            // Return the JSON from the Python script
            return ResponseEntity.ok()
                    .contentType(MediaType.APPLICATION_JSON)
                    .body(lastLine);

        } catch (IOException | InterruptedException e) {
            return ResponseEntity.internalServerError()
                    .body(Map.of("error", "Failed to run detection: " + e.getMessage()));
        }
    }
}
