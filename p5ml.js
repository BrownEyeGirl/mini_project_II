/* ml5 coco-ssd camera sketch and generation controls. */
// set the target polycount
const LOW_POLY = 300;
const API = "/api";
const DETECTION_COLOR = "#c4b5fd";

// share camera and generation state across sketch callbacks
let video;
let people = [];
let objects = [];
let generationBusy = false;
let pendingTask;
let lastDetectionLog = -Infinity;

// update the camera and generation messages independently
const byId = (id) => document.getElementById(id);
const cameraMount = byId("cameraMount");
const setStatus = (message) => {
  if (cameraMount) byId("status").textContent = message;
  else console.info(message);
};
const setResult = (message) => { byId("result").textContent = message; };

// load the detector and start the camera
async function setup() {
  let detector;
  try {
    detector = await ml5.objectDetection("cocossd");
  } catch (error) {
    // surface detector startup errors in the camera panel
    setStatus(`Could not load object detector: ${error.message}`);
    console.error(error);
    return;
  }

  // the intro has a clickable preview; the gallery only runs detection
  if (cameraMount) {
    const renderer = createCanvas(640, 480);
    renderer.parent(cameraMount);
    renderer.elt.setAttribute("aria-label", "Live camera with detected people");
    renderer.elt.addEventListener("click", capturePerson);
  } else {
    noCanvas();
    noLoop();
  }

  // check browser camera support before asking for access
  if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia) {
    setStatus("Camera blocked. Open this page from http://localhost.");
    return;
  }

  try {
    setStatus("Starting camera…");
    // use the video as the input while displaying its frames on the canvas
    video = createCapture(VIDEO);
    video.size(640, 480);
    video.hide();
    if (cameraMount) setStatus("click to capture yourself.");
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

function gotDetections(results) {
  if (results && results.length > objects.length) {
    objects = [...results];
    saveObjects();
  }
  if (!cameraMount) {
    // sample the detector output once per second to keep the console readable
    const now = performance.now();
    if (now - lastDetectionLog >= 1000) {
      lastDetectionLog = now;
      console.log("gallery detections:", results || []);
    }
    return;
  }
  // keep only person detections for drawing and capture
  people = (results || []).filter(detection => detection.label === "person");
}

// label detected people inside their lavender boxes
function draw() {
  if (!cameraMount || !video || generationBusy) return;
  image(video, 0, 0);
  stroke(DETECTION_COLOR);
  strokeWeight(4);
  noFill();
  // isolate label styling from the camera and box rendering
  drawingContext.save();
  drawingContext.font = "24px Bristol, cursive";
  drawingContext.fillStyle = DETECTION_COLOR;
  drawingContext.textBaseline = "top";
  for (const detection of people) {
    rect(detection.x, detection.y, detection.width, detection.height);
    // include the detector id when the detection supplies one
    const label = detection.id == null ? detection.label : `${detection.label} ${detection.id}`;
    drawingContext.fillText(label, detection.x + 8, detection.y + 6);
  }
  drawingContext.restore();
}

// convert the click to sketch coordinates and choose the smallest person box it hits
function capturePerson(event) {
  if (!video || generationBusy) return;
  const bounds = event.currentTarget.getBoundingClientRect();
  const x = (event.clientX - bounds.left) * width / bounds.width;
  const y = (event.clientY - bounds.top) * height / bounds.height;
  const hit = people
    .filter((d) => x >= d.x && x <= d.x + d.width && y >= d.y && y <= d.y + d.height)
    .sort((a, b) => a.width * a.height - b.width * b.height)[0];
  if (!hit) return;
  // retry a pending task without taking or uploading another camera frame
  if (pendingTask) return generateHead();
  const image = captureImage(hit);
  if (image) return generateHead(image);
}

// crop the source video into a square image for generation
function captureImage(detection) {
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

  return output.toDataURL("image/jpeg", 0.92);
}

// leave the camera view as soon as generation starts
async function generateHead(image) {
  generationBusy = true;
  byId("capture-error").textContent = "";
  setResult("generating 0%");
  // hide the camera and footer behind the progress screen
  byId("capture-page").hidden = true;
  byId("generation").hidden = false;
  try {
    // resume an existing task after a temporary polling or save error
    if (!pendingTask) {
      // use the name entered on welcome when browser storage is available
      let name;
      try { name = localStorage.getItem("visitorName") || undefined; } catch {}
      const task = await apiRequest(`${API}/image-to-3d`, {
        method: "POST",
        body: JSON.stringify({
          image_url: image,
          name,
          ai_model: "meshy-t2",
          target_polycount: LOW_POLY,
          should_texture: true,
          texture_model: "meshy-7",
          texture_prompt: "a realistic person",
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
}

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

// send detections without camera frames and let flask match the current ip
async function saveObjects() {
  if (!objects.length) return;
  try {
    await apiRequest(`${API}/objects`, {
      method: "POST",
      body: JSON.stringify({ objects }),
      keepalive: true,
    });
  } catch (error) {
    console.error("Could not save detected objects:", error);
  }
}

// poll until meshy finishes, then open the shop only after mongodb confirms the save
async function pollTask(task) {
  try {
    const taskUrl = `${API}/tasks/${encodeURIComponent(task.id)}`;
    const headers = { "X-Generation-Token": task.token };
    const result = await apiRequest(taskUrl, { headers });
    // wait for the server to save the completed model before navigating
    if (result.status === "SUCCEEDED") {
      setResult("generating 100%");
      const saved = await apiRequest(taskUrl + "/save", { method: "POST", headers });
      // flush the detections now that the model and profile exist
      await saveObjects();
      window.location.assign(saved.shop_url);
      return;
    }
    if (["FAILED", "CANCELED", "EXPIRED"].includes(result.status)) {
      pendingTask = undefined;
      throw new Error(result.task_error?.message || "Meshy could not generate the model.");
    }
    setResult(`generating ${result.progress || 0}%`);
    // leave time between checks while the model is processing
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
  byId("capture-error").textContent = message;
  byId("generation").hidden = true;
  byId("capture-page").hidden = false;
}

// release the camera when leaving the page
window.addEventListener("beforeunload", () => video?.elt.srcObject?.getTracks().forEach((track) => track.stop()));
