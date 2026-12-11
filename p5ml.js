/* ml5 coco-ssd p5 sketch plus app ui. meshy requests go through server.js. */
// set the target polycount and preview zoom
const LOW_POLY = 300;
const ZOOM = 2;
const API = "/api";

// share the latest camera and capture state across sketch callbacks
let video;
let detector;
let detections = [];
let captured = null;
let canvasElement;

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
  byId("btnGen").disabled = false;
  setStatus(`Captured: ${detection.label}`);
}

// submit the captured image and wait for a model
byId("btnGen").addEventListener("click", async () => {
  // wait for a capture before starting generation
  if (!captured) return;
  byId("btnGen").disabled = true;
  setResult("Sending to Meshy…");
  try {
    const task = await apiRequest(`${API}/image-to-3d`, {
      method: "POST",
      // send the crop and request a textured glb
      body: JSON.stringify({
        image_url: captured.image,
        ai_model: "meshy-t2",
        target_polycount: LOW_POLY,
        should_texture: true,
        // use the detected label to guide texture generation
        texture_model: "meshy-7",
        texture_prompt: `a realistic ${captured.label}`,
        target_formats: ["glb"],
      }),
    });
    // start polling only after receiving a task id
    if (!task.id) throw new Error("Meshy did not return a task ID.");
    await pollTask(task.id);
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

// check task progress until the generation ends
async function pollTask(id) {
  try {
    const task = await apiRequest(`${API}/tasks/${encodeURIComponent(id)}`);
    // load the preview as soon as the successful task provides a glb
    if (task.status === "SUCCEEDED") {
      const glb = task.output?.model_urls?.glb;
      if (!glb) throw new Error("Meshy finished without returning a GLB model.");
      await showModel(glb);
      setResult("");
      // offer the upstream download alongside the preview
      const link = document.createElement("a");
      link.href = glb;
      link.target = "_blank";
      link.rel = "noopener";
      link.textContent = "Download GLB";
      byId("result").append("Done · ", link);
      // let the user generate another model after success
      byId("btnGen").disabled = false;
      return;
    }
    // treat canceled and failed tasks as final results
    if (["FAILED", "CANCELED"].includes(task.status)) {
      throw new Error(task.task_error?.message || "Meshy could not generate the model.");
    }
    // update the progress display before scheduling the next check
    setResult(`Generating… ${task.progress || 0}%`);
    window.setTimeout(() => pollTask(id), 5000);
  } catch (error) {
    showFailure(error);
  }
}

// restore the generation button after a request fails
function showFailure(error) {
  console.error(error);
  setResult(error instanceof TypeError ? "Can't reach the app server. Check that server.js is running." : error.message);
  byId("btnGen").disabled = false;
}

// download the new preview and release the previous one
async function showModel(url) {
  const viewer = byId("viewer");
  // use the local proxy to fetch the preview
  const response = await fetch(`${API}/model?url=${encodeURIComponent(url)}`);
  if (!response.ok) throw new Error(`Model preview download failed: HTTP ${response.status}`);
  const blob = await response.blob();
  // revoke the old object url before pointing the viewer at a new blob
  if (viewer.src?.startsWith("blob:")) URL.revokeObjectURL(viewer.src);
  viewer.src = URL.createObjectURL(blob);
}

// reset the framing whenever a new model loads
byId("viewer").addEventListener("load", () => {
  const viewer = byId("viewer");
  viewer.fieldOfView = "auto";
  viewer.cameraOrbit = "auto auto auto";
  viewer.jumpCameraToGoal();
  // apply the extra zoom after the viewer has reset its field of view
  requestAnimationFrame(() => {
    viewer.fieldOfView = `${viewer.getFieldOfView() / ZOOM}deg`;
    viewer.jumpCameraToGoal();
  });
});

// keep the download available if the preview fails
byId("viewer").addEventListener("error", (event) => {
  console.error("model-viewer error:", event.detail);
  setResult("The viewer couldn't display this model. Use Download GLB.");
});

// release the camera when leaving the page
window.addEventListener("beforeunload", () => video?.elt.srcObject?.getTracks().forEach((track) => track.stop()));
