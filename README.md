# Welcome to our art project

by Skyla and Abhi

## Project Description 

## Motivations 

## Setting up the environment

```sh
conda create --name proj2Env python=3.13 pip
conda activate proj2Env
python -m pip install -r requirements.txt
```

Put `MONGODB_URI`, `DATABASE_NAME`, and `MESHY_API_KEY` in `.env` for local development. Use your MongoDB connection URI and set `DATABASE_NAME` to the database you want the app to use. The Meshy key is required for model generation.

Run `python app.py` and open http://localhost:1100. Flask creates a visitor profile in MongoDB's `sardines` collection when a generated head is successfully saved. Click and tab activity updates existing profiles. Visitors sharing an IP share the same record. Localhost activity is saved under the loopback address. For local testing, ipwho.is looks up the Flask server’s public internet connection.

To change the local Flask port, set `PORT` in `.env` and restart the server.

## Deploying on Render

Create a **Python Web Service** from the repository root with these settings.

| Setting | Value |
| --- | --- |
| Build Command | `pip install -r requirements.txt` |
| Start Command | `gunicorn --bind 0.0.0.0:$PORT --timeout 90 app:app` |
| Environment variable | `PORT=1100` |
| Health Check Path | `/healthz` |

Set `MONGODB_URI`, `DATABASE_NAME`, and `MESHY_API_KEY` in the service’s **Environment** settings. The local `.env` is excluded from Git.

Set `OPENAI_API_KEY` in Render’s **Environment** settings or in your local `.env` to enable AI profiles in the gallery.

If the service starts but the intro or gallery reports a MongoDB timeout, add the service’s outbound IP ranges from **Connect → Outbound** to the Atlas project’s IP access list.

## Testing with a different visitor IP

Add `TEST_VISITOR_IP=203.0.113.42` to `.env`, restart Flask, and reload the page.
Local requests will use that IP as the record ID in `cart351.sardines`. This
example address is reserved for documentation, so it has no public location
data. To test the ipwho.is lookup too, use a public IP. Remove the setting and
restart Flask to return to normal IP detection.


## Credits 
Skyla used Claude to fix integration code errors from previous project, also Codex used to implement Meshy.AI 3D generation. 
