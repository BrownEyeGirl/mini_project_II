// serves the project pages and proxies meshy so the api key stays on the server
// and the glb arrives from the same origin (no cors).
// run: node server.js, then open the port configured in .env (default: 3000).
const http = require("node:http");
const fs = require("node:fs");
const path = require("node:path");

// load local configuration before checking for the api key
try { process.loadEnvFile(path.join(__dirname, ".env")); } catch {}
// use the configured port for local development
const PORT = process.env.PORT || 3000;
const FLASK_ORIGIN = "http://127.0.0.1:1100";
const ASSET_HOST = "assets.meshy.ai";
const MAX_BODY = 20 * 1024 * 1024; // captured images are sent as data urls

// send binary files as buffers and encode objects as json
const send = (res, status, body, type = "application/json") => {
  res.writeHead(status, { "Content-Type": type });
  res.end(typeof body === "string" || Buffer.isBuffer(body) ? body : JSON.stringify(body));
};

// collect the request body up to the upload limit
const readBody = (req) => new Promise((resolve, reject) => {
  const chunks = []; let size = 0;
  // read uploads in chunks so their size can be checked as they arrive
  req.on("data", (c) => {
    size += c.length;
    if (size > MAX_BODY) { reject(new Error("Request too large")); req.destroy(); }
    else chunks.push(c);
  });
  // combine the chunks only after the upload finishes
  req.on("end", () => resolve(Buffer.concat(chunks)));
  req.on("error", reject);
});

// expose only these project files
const staticFiles = {
  "/intro.html": ["intro.html", "text/html; charset=utf-8"],
  "/index.html": ["index.html", "text/html; charset=utf-8"],
  "/p5ml.js": ["p5ml.js", "text/javascript; charset=utf-8"],
  "/head1.glb": ["heads/head1.glb", "model/gltf-binary"],
  "/head2.glb": ["heads/head2.glb", "model/gltf-binary"],
  "/head3.glb": ["heads/head3.glb", "model/gltf-binary"],
  "/bristol/Bristol.otf": ["bristol/Bristol.otf", "font/otf"],
};

const server = http.createServer(async (req, res) => {
  // parse the request path and query parameters together
  const url = new URL(req.url, `http://${req.headers.host}`);
  try {
    // open the intro from the root
    if (req.method === "GET" && url.pathname === "/") {
      res.writeHead(302, { Location: "/intro.html", "Cache-Control": "no-store" });
      return res.end();
    }

    // let flask manage task ownership, generation, and model storage
    const task = /^\/api\/tasks\/[\w-]+(\/save)?$/.exec(url.pathname);
    const start = req.method === "POST" && url.pathname === "/api/image-to-3d";
    const logActivity = req.method === "POST" && url.pathname === "/log";
    if (start || logActivity || (task && req.method === (task[1] ? "POST" : "GET"))) {
      const r = await fetch(FLASK_ORIGIN + url.pathname, {
        method: req.method,
        headers: {
          "Content-Type": "application/json",
          "X-Shop-Visitor-IP": req.socket.remoteAddress,
          ...(start ? {} : { "X-Generation-Token": req.headers["x-generation-token"] || "" }),
        },
        body: start || logActivity ? await readBody(req) : undefined,
      });
      return send(res, r.status, await r.text(), r.headers.get("content-type") || "application/json");
    }

    // download a finished glb from meshy's file host and pass it on
    if (req.method === "GET" && url.pathname === "/api/model") {
      // parse the asset url before checking its scheme and host
      let target;
      try { target = new URL(url.searchParams.get("url")); } catch {}
      if (!target || target.protocol !== "https:" || target.hostname !== ASSET_HOST) {
        return send(res, 400, { message: "Only Meshy asset URLs are allowed" });
      }
      // pass the model bytes back with the glb media type
      const r = await fetch(target);
      if (!r.ok) return send(res, r.status, { message: `Asset download failed: HTTP ${r.status}` });
      return send(res, 200, Buffer.from(await r.arrayBuffer()), "model/gltf-binary");
    }

    // fetch head information or model data from the local flask server
    if (req.method === "GET" && (
      url.pathname === "/api/shop-head.glb" ||
      url.pathname === "/api/shop-heads" ||
      /^\/api\/shop-heads\/[^/]+\/clicks$/.test(url.pathname) ||
      /^\/api\/shop-heads\/(?:[^/]+\/)?[^/]+\/model\.glb$/.test(url.pathname)
    )) {
      const r = await fetch(FLASK_ORIGIN + url.pathname);
      res.setHeader("Cache-Control", "no-store");
      return send(res, r.status, Buffer.from(await r.arrayBuffer()), r.headers.get("content-type"));
    }

    // look up the requested file in the static route list
    if (req.method === "GET" && Object.hasOwn(staticFiles, url.pathname)) {
      const [file, type] = staticFiles[url.pathname];
      const body = fs.readFileSync(path.join(__dirname, file));
      if (file === "intro.html" || file === "index.html") {
        // send the actual connection address to the local visitor logger
        fetch(FLASK_ORIGIN + "/api/visit", {
          method: "POST",
          headers: { "X-Shop-Visitor-IP": req.socket.remoteAddress },
        }).then(response => {
          if (!response.ok) console.error("Visitor registration failed:", response.status);
        }).catch(error => console.error("Visitor registration failed:", error.message));
      }
      return send(res, 200, body, type);
    }

    send(res, 404, { message: "Not found" });
  } catch (err) {
    // log server errors before returning a gateway error
    console.error(err);
    send(res, 502, { message: err.message });
  }
});

server.listen(PORT, () => console.log(`Open http://localhost:${PORT}`));
