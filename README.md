# Welcome to our art project

by Skyla and Abhi

## Setting up the environment

```sh
conda create --name proj2Env python=3.13 pip
conda activate proj2Env
python -m pip install flask flask-pymongo python-dotenv psutil
```

Set `MONGODB_URI` to your MongoDB connection URI without a database path or query string. Set `DATABASE_NAME` to the database you want to use. Put both variables in `.env`.

Run `python server.py` and open http://localhost:1111. Flask saves visitor activity in MongoDB's `sardines` collection, keyed by the IP address Flask sees. Visitors sharing an IP share the same record. Localhost activity is saved under the loopback address. For local testing, ipwho.is looks up the Flask server’s public internet connection.

## Testing with a different visitor IP

Add `TEST_VISITOR_IP=203.0.113.42` to `.env`, restart Flask, and reload the page.
Local requests will use that IP as the record ID in `cart351.sardines`. This
example address is reserved for documentation, so it has no public location
data. To test the ipwho.is lookup too, use a public IP. Remove the setting and
restart Flask to return to normal IP detection.
