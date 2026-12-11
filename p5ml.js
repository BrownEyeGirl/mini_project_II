/* ml5 coco-ssd camera sketch and generation controls. */
// set the target polycount and preview zoom
const LOW_POLY = 300;
const API = "/api";

// share the latest camera and capture state across sketch callbacks
let video;
let detector;
let detections = [];
let captured = null;
let canvasElement;
let generationBusy = false;
let pendingTask;

// update the camera and generation messages independently
const byId = (id) => document.getElementById(id);
const setStatus = (message) => { byId("status").textContent = message; };
const setResult = (message) => { byId("result").textContent = message; };

// load the detector and start the camera
async function setup() {
  try {
    detector = await ml5.objectDetection("cocossd");
  } catch (error) {
    // surface detector startup errors in the camera panel
    setStatus(`Could not load object detector: ${error.message}`);
    console.error(error);
    return;
  }

  // attach the sketch to the camera panel and label the canvas
  const renderer = createCanvas(640, 480);
  renderer.parent("cameraMount");
  renderer.elt.setAttribute("aria-label", "Live camera with detected objects");
  canvasElement = renderer.elt;

  // check browser camera support before asking for access
  if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia) {
    setStatus("Camera blocked. Open this page from http://localhost.");
    return;
  }

  try {
    setStatus("Starting camera…");
    // use the video as the input while displaying its frames on the canvas
    video = createCapture(VIDEO);
    video.size(width, height);
    video.hide();
    setStatus("Click an object to capture it.");
    detector.detectStart(video, gotDetections);
  } catch (error) {
    // show a camera error message tailored to the failure
    const messages = {
      NotAllowedError: "Camera permission denied. Allow camera access, then reload.",
      NotFoundError: "No camera was found.",
      NotReadableError: "The camera is busy in another app.",
      SecurityError: "The browser blocked camera access. Open this page from localhost.",
    };
    setStatus(messages[error.name] || `Could not start camera or detector: ${error.message}`);
    console.error(error);
  }
}

// replace the previous detections with the latest callback result
function gotDetections(results) {
  detections = results || [];
}

// overlay the latest detections on the live camera frame
function draw() {
  if (!video) return;
  image(video, 0, 0);
  // draw a bounding box for each detected object
  for (const detection of detections) {
    stroke(0, 255, 0);
    strokeWeight(4);
    noFill();
    rect(detection.x, detection.y, detection.width, detection.height);

    // place the label just inside the top of its box
    noStroke();
    fill(255);
    textSize(24);
    text(detection.label, detection.x + 10, detection.y + 24);
  }
}

// choose the smallest detection box containing the click
function mousePressed(event) {
  // ignore presses outside the camera canvas
  if (!video || event?.target !== canvasElement) return;
  const x = mouseX;
  const y = mouseY;
  // test the pointer against each detection before sorting by area
  const hit = detections
    .filter((d) => x >= d.x && x <= d.x + d.width && y >= d.y && y <= d.y + d.height)
    .sort((a, b) => a.width * a.height - b.width * b.height)[0];
  if (hit) captureObject(hit);
}

// crop the source video into a square image for generation
function captureObject(detection) {
  const pad = 0.12;
  const source = video.elt;
  // convert from canvas coordinates to source video pixels
  const scaleX = source.videoWidth / width;
  const scaleY = source.videoHeight / height;
  // add a margin around the detection and clamp the crop to the frame
  const x = Math.max(0, (detection.x - detection.width * pad) * scaleX);
  const y = Math.max(0, (detection.y - detection.height * pad) * scaleY);
  const w = Math.min(source.videoWidth - x, detection.width * (1 + 2 * pad) * scaleX);
  const h = Math.min(source.videoHeight - y, detection.height * (1 + 2 * pad) * scaleY);
  // skip empty crops before allocating an output canvas
  if (w <= 0 || h <= 0) return;

  // fit the crop into a square between 512 and 1024 pixels wide
  const side = Math.min(1024, Math.max(512, w, h));
  const scale = side / Math.max(w, h);
  const output = document.createElement("canvas");
  output.width = output.height = side;
  const context = output.getContext("2d");
  // fill the spare space with white and keep the crop centered
  context.fillStyle = "#fff";
  context.fillRect(0, 0, side, side);
  context.drawImage(source, x, y, w, h,
    (side - w * scale) / 2, (side - h * scale) / 2, w * scale, h * scale);

  // use the same encoded image for the thumbnail and the request
  captured = { image: output.toDataURL("image/jpeg", 0.92), label: detection.label };
  byId("thumb").src = captured.image;
  byId("btnGen").disabled = generationBusy;
  setStatus(`Captured: ${detection.label}`);
}

// submit the captured image and wait for a model
byId("btnGen").addEventListener("click", async () => {
  if (generationBusy || (!captured && !pendingTask)) return;
  generationBusy = true;
  byId("btnGen").disabled = true;
  try {
    // resume an existing task after a temporary polling or save error
    if (!pendingTask) {
      setResult("Sending to Meshy…");
      const task = await apiRequest(`${API}/image-to-3d`, {
        method: "POST",
        body: JSON.stringify({
          image_url: captured.image,
          ai_model: "meshy-t2",
          target_polycount: LOW_POLY,
          should_texture: true,
          texture_model: "meshy-7",
          texture_prompt: `a realistic ${captured.label}`,
          target_formats: ["glb"],
        }),
      });
      if (!task.id || !task.token) throw new Error("The server did not return a generation task.");
      pendingTask = task;
    }
    await pollTask(pendingTask);
  } catch (error) {
    showFailure(error);
  }
});

// share json parsing and error handling across api requests
async function apiRequest(url, options = {}) {
  const response = await fetch(url, {
    ...options,
    headers: { "Content-Type": "application/json", ...options.headers },
  });
  // fall back to the status code if no json error is available
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.message || `Request failed: HTTP ${response.status}`);
  return data;
}

// poll until meshy finishes, then open the shop only after mongodb confirms the save
async function pollTask(task) {
  try {
    const taskUrl = `${API}/tasks/${encodeURIComponent(task.id)}`;
    const headers = { "X-Generation-Token": task.token };
    const result = await apiRequest(taskUrl, { headers });
    if (result.status === "SUCCEEDED") {
      setResult("Saving your head…");
      const saved = await apiRequest(taskUrl + "/save", { method: "POST", headers });
      window.location.assign(saved.shop_url);
      return;
    }
    if (["FAILED", "CANCELED", "EXPIRED"].includes(result.status)) {
      pendingTask = undefined;
      throw new Error(result.task_error?.message || "Meshy could not generate the model.");
    }
    setResult(`Generating… ${result.progress || 0}%`);
    window.setTimeout(() => pollTask(task), 5000);
  } catch (error) {
    showFailure(error);
  }
}

// make the current task retryable without starting another generation
function showFailure(error) {
  console.error(error);
  generationBusy = false;
  const message = error instanceof TypeError ? "Could not reach the app server." : error.message;
  setResult(message);
  byId("btnGen").textContent = pendingTask ? "Retry" : "Generate 3D";
  byId("btnGen").disabled = false;
}

// release the camera when leaving the page
window.addEventListener("beforeunload", () => video?.elt.srcObject?.getTracks().forEach((track) => track.stop()));
