import json
import os
import shutil
from datetime import datetime, timezone
from ipaddress import ip_address
from pathlib import Path
from urllib.request import urlopen

import psutil
from bson.json_util import dumps
from dotenv import load_dotenv
from flask import Flask, Response, jsonify, redirect, request, send_from_directory
from flask_pymongo import PyMongo

# load settings from the project directory
ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")

# validate the optional test address at startup
test_ip = os.getenv("TEST_VISITOR_IP", "").strip()
try:
    TEST_VISITOR_IP = ip_address(test_ip) if test_ip else None
except ValueError as exc:
    raise ValueError("TEST_VISITOR_IP must be a valid IPv4 or IPv6 address.") from exc

# select the database from the same configuration as the connection uri
app = Flask(__name__)
app.config["MONGO_URI"] = (
    f"{os.environ['MONGODB_URI']}/{os.environ['DATABASE_NAME']}?retryWrites=true&w=majority"
)
mongo = PyMongo(app)


def visitor_ip():
    # apply the test ip only to requests from the local machine.
    address = ip_address(request.remote_addr)
    if address.is_loopback and TEST_VISITOR_IP is not None:
        return str(TEST_VISITOR_IP)
    return str(address)


def update_visitor(ip, **updates):
    # mongodb's unique _id groups visits by ip. atomic increments preserve simultaneous events.
    mongo.db.sardines.update_one(
        {"_id": ip},
        # preserve the original timestamp for returning visitors
        {"$setOnInsert": {"first_visit": datetime.now(timezone.utc).isoformat()}, **updates},
        upsert=True,
    )


def read_visitor(ip):
    # treat a missing profile like an empty record
    visitor = mongo.db.sardines.find_one({"_id": ip}) or {}
    # these are live measurements of the flask host and are never stored.
    ram = psutil.virtual_memory()
    disk = shutil.disk_usage(ROOT)
    return {
        # default activity counters to zero for new profiles
        "clicks": visitor.get("clicks", 0),
        "tab_leaves": visitor.get("tab_leaves", 0),
        "first_visit": visitor.get("first_visit"),
        "city": visitor.get("city"),
        "region": visitor.get("region"),
        "org": visitor.get("org"),
        # report memory and disk capacity in decimal gigabytes
        "ram_free_gb": round(ram.available / 1e9, 1),
        "ram_total_gb": round(ram.total / 1e9, 1),
        "disk_free_gb": round(disk.free / 1e9, 1),
        "disk_total_gb": round(disk.total / 1e9, 1),
    }


@app.get("/")
def open_intro():
    # redirect each visit to the canonical intro address
    response = redirect("/intro.html")
    response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/intro.html")
def intro():
    return send_from_directory(ROOT, "intro.html")


@app.get("/p5ml.js")
def camera_sketch():
    return send_from_directory(ROOT, "p5ml.js", mimetype="text/javascript")


# record the visit before serving the shop
@app.get("/index.html")
def index():
    update_visitor(visitor_ip())
    return send_from_directory(ROOT, "index.html")


# restrict the model route to the three shop assets
@app.get("/<any(head1.glb,head2.glb,head3.glb):filename>")
def model(filename):
    return send_from_directory(ROOT, filename, mimetype="model/gltf-binary")


@app.get("/api/shop-heads")
def head_info():
    heads = []
    # associate each model with the visitor document that contains it
    for profile in mongo.db.sardines.find({"models": {"$type": "object"}}).sort("_id"):
        owner_ip = profile["_id"]
        fields = {key: value for key, value in profile.items() if key not in ("_id", "models")}
        for head_id, model in sorted(profile["models"].items()):
            data = model.get("data") if isinstance(model, dict) else None
            if isinstance(data, bytes) and data:
                heads.append({"id": head_id, "ip": owner_ip, "fields": fields})
    return Response(dumps(heads), mimetype="application/json", headers={"Cache-Control": "no-store"})


@app.get("/api/shop-head.glb")
@app.get("/api/shop-heads/<head_id>/model.glb")
def legacy_shop_head(head_id="head3"):
    return shop_head("127.0.0.1", head_id)


@app.get("/api/shop-heads/<owner_ip>/<head_id>/model.glb")
def shop_head(owner_ip, head_id):
    # look up the model under its owner so ids can repeat across profiles
    profile = mongo.db.sardines.find_one({"_id": owner_ip}, {"models": 1}) or {}
    model = (profile.get("models") or {}).get(head_id)
    data = model.get("data") if isinstance(model, dict) else None
    if not isinstance(data, bytes) or not data:
        return jsonify(error="The shop head is missing from MongoDB."), 404
    return Response(data, mimetype="model/gltf-binary", headers={"Cache-Control": "no-store"})


# expose the local font used for the shop title
@app.get("/bristol/Bristol.otf")
def font():
    return send_from_directory(ROOT / "bristol", "Bristol.otf")


# count supported visitor activity events
@app.post("/log")
def log():
    # ignore malformed json so it can be handled as an invalid event
    data = request.get_json(silent=True)
    event = data.get("event") if isinstance(data, dict) else None
    if event not in ("clicks", "tab_leaves"):
        return jsonify(error="Unknown event."), 400

    # increment only the counter for the validated event
    update_visitor(visitor_ip(), **{"$inc": {event: 1}})
    return "", 204


# return visitor activity and live server measurements
@app.get("/info")
def info_route():
    response = jsonify(read_visitor(visitor_ip()))
    # prevent the browser from reusing old visitor data
    response.headers["Cache-Control"] = "no-store"
    return response


@app.post("/location")
def location():
    ip = visitor_ip()
    address = ip_address(ip)
    # use the visitor address directly when it is public
    if address.is_global:
        lookup_url = f"https://ipwho.is/{ip}"
    elif address.is_loopback:
        # for local testing, look up the public egress of the local flask server.
        lookup_url = "https://ipwho.is/"
    else:
        # skip lookups for private addresses other than loopback
        return "", 204

    # limit how long the upstream location request can block
    try:
        with urlopen(lookup_url, timeout=5) as response:
            data = json.load(response)
    except (OSError, ValueError):
        return jsonify(error="Location lookup unavailable."), 502

    # check the service result before saving fields
    if not data.get("success"):
        return jsonify(error="Location lookup unavailable."), 502

    # resolve these fields on the server so a browser cannot assign them to an ip.
    update_visitor(ip, **{"$set": {
        "city": data.get("city"),
        "region": data.get("region"),
        "org": (data.get("connection") or {}).get("org"),
    }})
    return "", 204


# the visit interpretation route is currently disabled
# @app.get("/prompt")
# def prompt():
#     # a short interpretation for the artwork, based on the stored activity.
#     info = read_visitor(visitor_ip())
#     if info["tab_leaves"]:
#         message = "Your attention seems divided. You left this tab and came back."
#     elif info["clicks"] > 1:
#         message = "You seem curious. You keep looking for something to click."
#     else:
#         message = "One click is enough for the shop to start making assumptions."
#     return message, {"Cache-Control": "no-store"}


# validate and save a submitted name and message
@app.post("/api/entries")
def create_entry():
    # require a json object before reading entry fields
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify(error="Send a JSON object."), 400

    # use empty defaults so missing fields go through validation
    name = data.get("name", "")
    message = data.get("message", "")
    if not isinstance(name, str) or not isinstance(message, str):
        return jsonify(error="Name and message must be text."), 400

    # trim whitespace before applying the length limits
    name = name.strip()
    message = message.strip()
    if not name or not message or len(name) > 80 or len(message) > 2000:
        return jsonify(error="Enter a name and a message within the length limits."), 400

    # record a utc timestamp with each submitted entry
    result = mongo.db.entries.insert_one({
        "name": name,
        "message": message,
        "created_at": datetime.now(timezone.utc),
    })
    return jsonify(id=str(result.inserted_id)), 201

# start the development server only when this file is run directly
if __name__ == "__main__":
    app.run(port=int(os.getenv("PORT", "1111")))
