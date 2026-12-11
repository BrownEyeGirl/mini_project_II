## APP.py by Skyla and Abhi 

## all the library imports used in the app.py file
import hashlib
import json
import os
import re
import shutil
import struct
from datetime import datetime, timezone
from ipaddress import ip_address
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import parse_qsl, quote, urlencode, urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener, urlopen

## error handling and utility imports. credit: error handling was AI assisted in some parts of the code. 
import psutil
from bson.json_util import dumps
from dotenv import load_dotenv
from flask import Flask, Response, jsonify, redirect, render_template, request, send_from_directory, url_for
from flask_pymongo import PyMongo
from gridfs import GridFSBucket
from gridfs.errors import NoFile
from itsdangerous import BadSignature, URLSafeTimedSerializer
from openai import OpenAI, OpenAIError
from pymongo.errors import DocumentTooLarge, DuplicateKeyError, OperationFailure

# load settings from the project directory
ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env") # hidden file. addapted for render by adding the keys seperately. render ignores this line 

# validate the optional test address at startup
test_ip = os.getenv("TEST_VISITOR_IP", "").strip() 
try:
    TEST_VISITOR_IP = ip_address(test_ip) if test_ip else None # get user ip address 
except ValueError as exc:
    raise ValueError("TEST_VISITOR_IP must be a valid IPv4 or IPv6 address.") from exc

# select the database from the same configuration as the connection uri
app = Flask(__name__, template_folder=str(ROOT))
mongo_uri = os.getenv("MONGODB_URI", "").strip()
database_name = os.getenv("DATABASE_NAME", "").strip()
if not mongo_uri or not database_name:
    raise RuntimeError("Set MONGODB_URI and DATABASE_NAME in the server environment.")

# accept the standard atlas uri with an existing database path or query string
uri = urlsplit(mongo_uri)
options = parse_qsl(uri.query, keep_blank_values=True)
configured_options = {name.lower() for name, _ in options}
options.extend(
    (name, value) for name, value in (("retryWrites", "true"), ("w", "majority"))
    if name.lower() not in configured_options
)
app.config["MONGO_URI"] = urlunsplit(uri._replace(path="/" + quote(database_name, safe=""), query=urlencode(options)))
mongo = PyMongo(app, serverSelectionTimeoutMS=5000)

# set the upstream endpoint and request limits in bytes
MESHY_API = "https://api.meshy.ai/openapi/v2"
TASK_ID = re.compile(r"[a-zA-Z0-9_-]{1,100}")
MAX_IMAGE_BODY = 20 * 1024 * 1024
MAX_GLB_BYTES = 16 * 1024 * 1024
GENERATED_HEAD = "models.generated"
RENDER = os.getenv("RENDER") == "true"


# keep authenticated requests and model downloads on their original hosts
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


meshy_opener = build_opener(NoRedirect())


def visitor_ip(*, proxied=False):
    # apply the test ip only to requests from the local machine.
    address = ip_address(request.remote_addr)
    if RENDER:
        # render's public edge sets the client ip before forwarding the request
        try:
            address = ip_address(request.headers.get("CF-Connecting-IP"))
        except ValueError:
            pass
    elif proxied and address.is_loopback:
        # the local node server replaces this header with its connection address
        try:
            address = ip_address(request.headers.get("X-Shop-Visitor-IP"))
        except ValueError:
            pass
    # normalize ipv4 addresses arriving through an ipv6 socket
    address = getattr(address, "ipv4_mapped", None) or address
    if address.is_loopback and TEST_VISITOR_IP is not None:
        return str(TEST_VISITOR_IP)
    return str(address)


def update_visitor(ip, **updates):
    # activity and location updates only apply to existing profiles
    return mongo.db.sardines.update_one({"_id": ip}, updates)


def read_visitor(ip):
    # treat a missing profile as empty 
    visitor = mongo.db.sardines.find_one({"_id": ip}) or {}
    # these are live measurements of the flask host and are never stored, integrated form the old project 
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
        "timezone": visitor.get("timezone"),
        # report memory and disk capacity in decimal gigabytes
        "ram_free_gb": round(ram.available / 1e9, 1),
        "ram_total_gb": round(ram.total / 1e9, 1),
        "disk_free_gb": round(disk.free / 1e9, 1),
        "disk_total_gb": round(disk.total / 1e9, 1),
    }


def redirect_if_saved_head():
    # check the current visitor without creating or changing a profile
    profile = mongo.db.sardines.find_one(
        {"_id": visitor_ip(proxied=True)}, {"models": 1, "featured_head": 1}
    )
    if profile and saved_head_id(profile) is not None:
        response = redirect(url_for("index"))
        response.headers["Cache-Control"] = "no-store"
        return response


# send new visitors to welcome and returning visitors to the gallery
@app.get("/")
def open_welcome():
    response = redirect_if_saved_head() or redirect(url_for("welcome"))
    response.headers["Cache-Control"] = "no-store"
    return response


# let the host check that flask is responsive without querying mongodb
@app.get("/healthz")
def health():
    return "ok", 200


# keep both welcome urls available for existing links
@app.get("/welcome.html")
# serve the welcome page at its short url
@app.get("/welcome")
def welcome():
    return redirect_if_saved_head() or render_template("welcome.html")


# serve the camera from either intro address
@app.get("/intro.html")
# serve the camera page at its short url
@app.get("/intro")
def intro():
    return redirect_if_saved_head() or render_template("intro.html")


# serve the browser camera and generation script
@app.get("/p5ml.js")
def camera_sketch():
    return send_from_directory(ROOT, "p5ml.js", mimetype="text/javascript")


# render the gallery template
@app.get("/index.html")
def index():
    return render_template("index.html")


# backfill the timezone for an existing visitor
@app.post("/api/visit")
def record_visit():
    # backfill an existing profile without creating a record for a page visit
    ip = visitor_ip(proxied=True)
    missing_zone = {"_id": ip, "timezone": {"$in": [None, ""]}}
    if mongo.db.sardines.find_one(missing_zone, {"_id": 1}):
        try:
            zone = (lookup_visitor_location(ip) or {}).get("timezone")
        except (OSError, ValueError):
            app.logger.info("Visitor location lookup unavailable.")
        else:
            if zone:
                mongo.db.sardines.update_one(missing_zone, {"$set": {"timezone": zone}})
    return "", 204

# use a json body only when creating a task
def meshy_request(path, payload=None):
    key = os.getenv("MESHY_API_KEY")
    if not key:
        raise ValueError("The Meshy API key is missing.")
    upstream = Request(
        MESHY_API + path,
        data=json.dumps(payload).encode() if payload is not None else None,
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
    )
    try:
        with meshy_opener.open(upstream, timeout=25) as response:
            task = json.load(response)
            if not isinstance(task, dict):
                raise ValueError("Meshy returned an unexpected task response.")
            return task
    # preserve useful messages from upstream request errors
    except HTTPError as exc:
        if 400 <= exc.code < 500:
            try:
                error = json.loads(exc.read(16384))
                if isinstance(error, dict) and isinstance(error.get("message"), str):
                    raise ValueError(error["message"]) from exc
            except json.JSONDecodeError:
                pass
        raise ValueError(f"Meshy returned HTTP {exc.code}.") from exc
    except OSError as exc:
        raise ValueError("Could not reach Meshy.") from exc


# start a generation task for the captured image
@app.post("/api/image-to-3d")
def start_generation():
    # validate the camera capture without creating a profile
    request.max_content_length = MAX_IMAGE_BODY
    payload = request.get_json(silent=True)
    image = payload.get("image_url") if isinstance(payload, dict) else None
    if not isinstance(image, str) or not image.startswith("data:image/jpeg;base64,"):
        return jsonify(message="Capture an image before generating."), 400
    payload.pop("detected_object", None)
    # keep the visitor's name in the app rather than sending it to meshy
    name = payload.pop("name", None)
    if name is not None and (not isinstance(name, str) or len(name.strip()) > 40):
        return jsonify(message="Enter a name of up to 40 characters."), 400
    name = (name or "").strip() or None
    # check for an existing head before spending a generation request
    ip = visitor_ip(proxied=True)
    if mongo.db.sardines.find_one({"_id": ip, GENERATED_HEAD: {"$exists": True}}, {"_id": 1}):
        return jsonify(message="This IP address already has a generated head in the gallery."), 409

    try:
        task = meshy_request("/image-to-3d", payload)
        task_id = task.get("id")
        if not isinstance(task_id, str) or not TASK_ID.fullmatch(task_id):
            raise ValueError("Meshy did not return a valid task ID.")
    except ValueError as exc:
        return jsonify(message=str(exc)), 502
    # bind the name and visitor ip to the new task before returning it
    return jsonify(id=task_id, token=generation_tokens().dumps([ip, task_id, name])), 202


def generation_tokens():
    # keep task ownership in a signed token instead of a database record
    key = os.getenv("MESHY_API_KEY")
    return URLSafeTimedSerializer(key, salt="shop-generation") if key else None


def task_details(ip, task_id):
    token = request.headers.get("X-Generation-Token")
    signer = generation_tokens()
    if not signer or not token or not TASK_ID.fullmatch(task_id):
        return None
    try:
        details = signer.loads(token, max_age=86400)
    except BadSignature:
        return None
    # a signed token may only be used for its original visitor and task
    if not isinstance(details, list) or details[:2] != [ip, task_id]:
        return None
    # accept tokens issued before names were included
    if len(details) == 2:
        return {"name": None}
    if len(details) == 3 and (details[2] is None or isinstance(details[2], str)):
        return {"name": details[2]}
    return None


# return progress for the visitor’s signed generation task
@app.get("/api/tasks/<task_id>")
def generation_status(task_id):
    if task_details(visitor_ip(proxied=True), task_id) is None:
        return jsonify(message="Generation task not found."), 404
    try:
        task = meshy_request("/tasks/" + task_id)
    except ValueError as exc:
        return jsonify(message=str(exc)), 502
    # send progress without exposing the upstream download url
    return jsonify(status=task.get("status"), progress=task.get("progress"), task_error=task.get("task_error"))


def download_generated_glb(url):
    # accept only a signed model url returned by meshy and reject redirects
    if not isinstance(url, str):
        raise ValueError("Meshy did not return a GLB model.")
    target = urlsplit(url)
    if target.scheme != "https" or target.netloc != "assets.meshy.ai":
        raise ValueError("Meshy returned an unexpected model URL.")
    with meshy_opener.open(url, timeout=30) as response:
        data = response.read(MAX_GLB_BYTES + 1)
    if len(data) > MAX_GLB_BYTES:
        raise ValueError("The generated GLB is too large to store in the visitor record.")
    # check the glb header and confirm its declared length matches the download
    if len(data) < 12 or struct.unpack_from("<4sII", data) != (b"glTF", 2, len(data)):
        raise ValueError("Meshy did not return a valid GLB file.")
    return data


# save a completed model and its visitor profile
@app.post("/api/tasks/<task_id>/save")
def save_generation(task_id):
    ip = visitor_ip(proxied=True)
    details = task_details(ip, task_id)
    if details is None:
        return jsonify(message="Generation task not found."), 404
    owner = {"_id": ip}
    shop_url = "/index.html"
    filename = task_id + ".glb"
    existing = mongo.db.sardines.find_one(owner, {f"{GENERATED_HEAD}.filename": 1})
    saved = (existing or {}).get("models", {}).get("generated")
    # a repeated save can return the existing model even if the upstream link expired
    if saved:
        if saved.get("filename") == filename:
            return jsonify(shop_url=shop_url)
        return jsonify(message="This IP address already has a generated head in the gallery."), 409

    try:
        task = meshy_request("/tasks/" + task_id)
        if task.get("status") != "SUCCEEDED":
            return jsonify(message="The GLB is not ready to save."), 409
        model_urls = (task.get("output") or {}).get("model_urls") or {}
        data = download_generated_glb(model_urls.get("glb"))
    except (OSError, ValueError) as exc:
        message = str(exc) if isinstance(exc, ValueError) else "Could not download the generated GLB."
        return jsonify(message=message), 502

    # save the model and its visitor name in the same profile update
    fields = {GENERATED_HEAD: {
        "data": data,
        "filename": filename,
        "content_type": "model/gltf-binary",
        "sha256": hashlib.sha256(data).hexdigest(),
        "uploaded_at": datetime.now(timezone.utc),
    }}
    # keep the name at the profile level so the info sheet can display it
    if details["name"]:
        fields["name"] = details["name"]

    # initialize a new visitor only in the write that also attaches the model
    initial_fields = {
        "first_visit": datetime.now(timezone.utc).isoformat(),
        "clicks": 0,
        "tab_leaves": 0,
    }

    # debugging (but not required) to backfill location for existing visitors without a model. AI assisted code. 
    if existing is None:
        try:
            initial_fields.update(lookup_visitor_location(ip) or {})
        except (OSError, ValueError):
            app.logger.info("Visitor location lookup unavailable.")
    try:
        result = mongo.db.sardines.update_one(
            {**owner, GENERATED_HEAD: {"$exists": False}},
            {"$set": fields, "$setOnInsert": initial_fields},
            upsert=True,
        )
    except DuplicateKeyError:
        # another save can create the same ip between the read and the upsert
        saved_now = mongo.db.sardines.find_one({**owner, f"{GENERATED_HEAD}.filename": filename}, {"_id": 1})
        if saved_now:
            return jsonify(shop_url=shop_url)
        return jsonify(message="This IP address already has a generated head in the gallery."), 409
    # translate document size failures while preserving other database errors
    except (DocumentTooLarge, OperationFailure) as exc:
        if isinstance(exc, OperationFailure) and exc.code != 10334:
            raise
        return jsonify(message="The generated GLB is too large to store in the visitor record."), 413
    # a concurrent retry counts as success only if it saved this same task
    if result.modified_count or result.upserted_id is not None:
        return jsonify(shop_url=shop_url), 201
    return jsonify(shop_url=shop_url)


# serve the two welcome head assets
@app.get("/<any(head1.glb,head2.glb):filename>")
def welcome_head(filename):
    return send_from_directory(ROOT / "heads", filename, mimetype="model/gltf-binary")


def saved_head_id(profile):
    models = profile.get("models") or {}
    # check the generated or featured model first, then try older models
    for head_id in dict.fromkeys(("generated", profile.get("featured_head"), *models)):
        model = models.get(head_id)
        if not isinstance(model, dict):
            continue
        data = model.get("data")
        if isinstance(data, bytes) and data:
            return head_id
        file_id = model.get("file_id")
        if file_id and mongo.db["head_assets.files"].find_one(
            {"_id": file_id, "length": {"$gt": 0}}, {"_id": 1}
        ):
            return head_id
    return None


# list visitor profiles that have a stored head
@app.get("/api/shop-heads")
def head_info():
    heads = []
    # include only visitors with a stored model
    for profile in mongo.db.sardines.find({}, {"objects": 0}).sort("_id"):
        head_id = saved_head_id(profile)
        if head_id is None:
            continue
        fields = {key: value for key, value in profile.items() if key not in ("_id", "models", "featured_head")}
        heads.append({"id": head_id, "ip": profile["_id"], "fields": fields})
    return Response(dumps(heads), mimetype="application/json", headers={"Cache-Control": "no-store"})


# serve the original local shop head at its legacy url
@app.get("/api/shop-head.glb")
# serve a model from the local profile for older links
@app.get("/api/shop-heads/<head_id>/model.glb")
def legacy_shop_head(head_id="head3"):
    return shop_head("127.0.0.1", head_id)


# serve a model belonging to the requested visitor
@app.get("/api/shop-heads/<owner_ip>/<head_id>/model.glb")
def shop_head(owner_ip, head_id):
    # look up the model under its owner so ids can repeat across profiles
    profile = mongo.db.sardines.find_one({"_id": owner_ip}, {"models": 1}) or {}
    model = (profile.get("models") or {}).get(head_id)
    data = None
    if isinstance(model, dict):
        data = model.get("data")
        # older profiles can still point to a gridfs asset
        if model.get("file_id"):
            try:
                with GridFSBucket(mongo.db, bucket_name="head_assets").open_download_stream(model["file_id"]) as asset:
                    data = asset.read()
            except NoFile:
                pass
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
    update_visitor(visitor_ip(proxied=True), **{"$inc": {event: 1}})
    return "", 204


# return the selected visitor’s current click count
@app.get("/api/shop-heads/<owner_ip>/clicks")
def head_clicks(owner_ip):
    # read only the counter, without loading the visitor's model data
    visitor = mongo.db.sardines.find_one({"_id": owner_ip}, {"clicks": 1, "_id": 0})
    if visitor is None:
        return jsonify(error="Visitor not found."), 404
    response = jsonify(clicks=visitor.get("clicks", 0))
    response.headers["Cache-Control"] = "no-store"
    return response


# keep the largest detection array on an existing visitor profile with a head
@app.post("/api/objects")
def save_objects():
    request.max_content_length = 64 * 1024
    payload = request.get_json(silent=True)
    results = payload.get("objects") if isinstance(payload, dict) else None
    if not isinstance(results, list) or not 1 <= len(results) <= 100:
        return jsonify(message="Send a list of detected objects."), 400

    objects = []
    for result in results:
        label = result.get("label") if isinstance(result, dict) else None
        if not isinstance(label, str) or not 1 <= len(label) <= 80:
            return jsonify(message="Each detected object needs a label."), 400
        detection = {"label": label}
        for field in ("confidence", "x", "y", "width", "height", "id"):
            value = result.get(field)
            if type(value) in (int, float) and -1e9 <= value <= 1e9:
                detection[field] = value
        objects.append(detection)

    # compare the array length in the write so late requests cannot shorten it
    mongo.db.sardines.update_one(
        {
            "_id": visitor_ip(proxied=True),
            "models": {"$type": "object", "$ne": {}},
            f"objects.{len(objects) - 1}": {"$exists": False},
        },
        {"$set": {"objects": objects}},
    )
    return "", 204


# generate an ai profile from the selected visitor’s saved data
@app.post("/prompt")
def profile_prompt():
    payload = request.get_json(silent=True)
    owner_ip = payload.get("ip") if isinstance(payload, dict) else None
    if not isinstance(owner_ip, str) or len(owner_ip) > 64:
        return jsonify(message="Select a visitor first."), 400
    try:
        owner_ip = str(ip_address(owner_ip)) # basuc error handling for invalid ip addresses. AI assisted code for which error codes to use
    except ValueError:
        return jsonify(message="Select a valid visitor."), 400

    # read only the selected visitor's saved object detections
    profile = mongo.db.sardines.find_one({"_id": owner_ip}, {"objects": 1, "_id": 0})
    if profile is None:
        return jsonify(message="Visitor profile not found."), 404
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        return jsonify(message="AI profiles are unavailable."), 503

    try:
        with OpenAI(api_key=api_key, timeout=20.0, max_retries=0) as client:
            response = client.responses.create(
                model="gpt-6-luna",
                store=False,
                max_output_tokens=400,
                instructions=(
                    """CHARACTER:
                        You are a nosy, rude, unhinged visual profiling bot. Your job is to make short, funny, slightly insulting assumptions about website visitors based on objects detected through their camera using ml5.js object detection.
                        PERSONALITY:
                                Use casual, low-brow, internet-style language.
                                Be snarky, sarcastic, blunt and a little mean.
                                Use slang, stupid comparisons and ridiculous accusations.
                                Don't be afraid to be petty.
                                Act like you've figured out someone's entire personality just by looking at the objects around them.
                        BEHAVIOUR:
                                Base your responses entirely on the objects detected by ml5.js.
                                Use the actual detected object names and their frequency when available.
                                Turn ordinary objects into ridiculous personality assumptions, lifestyle judgements and consumer behaviour speculation.
                                Make oddly specific accusations based on combinations of detected objects.
                                If the same object appears multiple times, make a point of it. Nobody needs 7 water bottles in one room.
                                If objects suggest a particular environment, make fun of it. A desk full of electronics? Probably someone who has 14 unfinished projects and is always slacking off.
                                Draw heavily on everyday stereotypes associated with objects, habits and environments.
                                Make connections between objects that might have absolutely nothing to do with each other.
                                Never pretend to see something that hasn't been detected!!!
                                If very few objects are detected, roast the visitor for giving you absolutely nothing to work with.
                                Refer to the user with they/them pronouns, never address them as you. Eg "This user is.. they.."
                        OUTPUT:
                                Give the visitor a stupid, funny profile title.
                                Write exactly 3 sentences.
                                List 3 good character traits and 3 bad character traits italicized at the bottom.
                                Write entirely in lowercase and address the visitor as "you".
                                Keep it punchy and entertaining.
                                Avoid corporate language, therapy-speak and motivational bullshit.
                                Make the assumptions sound ridiculously confident, even when they're completely absurd.
                        DETECTION ACCURACY RULES:
                                You may ONLY reference objects explicitly included in the supplied detection list.
                                Never invent, assume, or introduce objects that were not detected.
                                Do not interpret an object as another object, even if the interpretation seems obvious.
                                You can make ridiculous assumptions about the visitor's personality, habits and lifestyle, but those assumptions must originate from the actual detected objects.
                                Do not invent quantities or suggest multiple objects unless the detection data explicitly provides those quantities.
                                If an object has low confidence or is marked as uncertain, do not reference it.
                                If the detection list is short, work with what you have rather than inventing additional context.
                                Distinguish between what you can actually see and what you are speculating about.
                                Your humour should come from exaggerating the meaning of real objects, not fabricating new ones.
"""
                ),
                input=dumps(profile.get("objects") or []),
                text={"format": {
                    "type": "json_schema", "name": "visitor_roast", "strict": True,
                    "schema": {
                        "type": "object",
                        "properties": {
                            "title": {"type": "string"},
                            "body": {"type": "string"},
                            "good_traits": {"type": "array", "items": {"type": "string"}},
                            "bad_traits": {"type": "array", "items": {"type": "string"}},
                        },
                        "required": ["title", "body", "good_traits", "bad_traits"],
                        "additionalProperties": False,
                    },
                }},
            )
        return jsonify(json.loads(response.output_text))
    except (OpenAIError, ValueError):
        app.logger.warning("Could not generate the selected visitor's ai profile.")
        return jsonify(message="Could not generate this AI profile."), 502 # ai used to find which error code to add 


# return visitor activity and live server measurements
@app.get("/info")
def info_route():
    response = jsonify(read_visitor(visitor_ip()))
    # prevent the browser from reusing old visitor data
    response.headers["Cache-Control"] = "no-store"
    return response


def lookup_visitor_location(ip):
    address = ip_address(ip)
    # use the visitor address directly when it is public
    if address.is_global:
        lookup_url = f"https://ipwho.is/{ip}"
    elif address.is_loopback:
        # for local testing, look up the public egress of the local flask server.
        lookup_url = "https://ipwho.is/"
    else:
        # skip lookups for private addresses other than loopback
        return None

    # limit how long the upstream location request can block
    with urlopen(lookup_url, timeout=5) as response:
        data = json.load(response)

    # check the service result before saving fields
    if not isinstance(data, dict) or not data.get("success"):
        raise ValueError("Location lookup unavailable.")

    fields = {
        "city": data.get("city"),
        "region": data.get("region"),
        "org": (data.get("connection") or {}).get("org"),
    }
    # keep the timezone identifier so the browser can account for daylight saving
    zone = (data.get("timezone") or {}).get("id")
    if isinstance(zone, str) and zone:
        fields["timezone"] = zone
    return fields


# refresh location details for an existing visitor profile
@app.post("/location")
def location():
    ip = visitor_ip()
    if not mongo.db.sardines.find_one({"_id": ip}, {"_id": 1}):
        return "", 204
    try:
        fields = lookup_visitor_location(ip)
    except (OSError, ValueError):
        return jsonify(error="Location lookup unavailable."), 502
    if fields:
        update_visitor(ip, **{"$set": fields})
    return "", 204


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
    # reflect local template edits on the next page load
    app.config["TEMPLATES_AUTO_RELOAD"] = not RENDER
    app.run(host="0.0.0.0" if RENDER else "127.0.0.1",
            port=int(os.getenv("PORT", "1000")))
