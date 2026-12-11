# are_we_sharing_too_much? 

by Skyla and Abhi

## Screen Grabs 
![alt text](screengrabs/userprofile.png)
User Profile ex1
![alt text](screengrabs/mainpage.png)
Main Page 
![alt text](screengrabs/cameradetection.png)
Camera Detection
![alt text](screengrabs/welcomepage.png)
Welcome Page
![alt text](screengrabs/userprofile2.png)
User Profile ex2

## Project Description 
Our project explores the unease surrounding digital privacy, surveillance, and blurred boundaries between public and private identity. We are interested in how much of ourselves we unknowingly expose through everyday interactions with technology, and how personal information can be collected and circulated without our awareness. Digital convenience is embedded in daily life, so we rarely consider how much we are observed. We share fragments of ourselves through photographs, browsing habits, location services, and online interactions, without knowing where it goes or who can access it. What interests us is the possibility that something as personal as a human face can become another piece of information within a larger digital collection. We want to question whether our acceptance of surveillance has made us indifferent to the gradual loss of privacy.

An important visual reference for our project is Ex Machina (2014), directed by Alex Garland. While the film explores artificial intelligence and human observation, our interest was primarily drawn to its visual language, particularly the scenes depicting artificial beings as objects of observation. We were especially interested in the imagery of a girl reaching out and touching a human-like head, creating a strange sense of intimacy between the human and the artificial. This influenced our decision to present the generated faces as three-dimensional objects rather than conventional photographs or profile pictures. We wanted them to possess a sculptural quality, almost resembling pieces displayed in a gallery, inviting visitors to approach, examine, and interact with them. The contrast between the familiarity of a human face and its presentation as an exhibited object became an important part of the visual direction of our installation.
Our visual direction developed further through a conceptual website design we discovered online, Pocket Silver by Dearwaves Designer. Its floating, rotating forms make objects appear to occupy a digital space. Through Three.js examples, we developed the idea of presenting faces as rotating 3D heads. This approach suggested a digital archive or collection rather than a conventional website. We found this aesthetic appropriate because it reflects how technology can reduce something as complex as human identity to an object that can be stored, examined, and accessed. We want the work to feel simultaneously like an art gallery and an impersonal technological archive: a space that encourages visitors to look, while reminding them that they, too, may be looked at.
Ultimately, we want the audience to experience a shift in perspective. Visitors first encounter a collection of faces as observers, but may then realise that they can become part of the collection. This reversal places them in the position of both observer and observed. We are interested in the uncertainty that emerges from this exchange. How much can someone know about us without ever meeting us? How comfortable are we with being represented by information we did not consciously choose to share? Rather than offering a definitive argument about technology or claiming that every form of surveillance is inherently harmful, we want to create an experience that encourages curiosity, discomfort, and reflection. The work therefore makes an invisible digital relationship feel immediate. We hope visitors reconsider the invisible exchanges of information in everyday online experiences, and how much of their identity they leave behind.
(References and Resources at the bottom under Credits)


## Written Analysis 
Our project has undergone a significant change in both its presentation and its central interaction since Mini-project-one. The initial concept was built around a vending machine, using the familiar act of purchasing an item as a way to think about the exchange of personal information online. We were interested in treating data as something that could be collected, packaged, assigned a value, and distributed. In our early experiments, we considered a token system in which visitors would use tokens to purchase generated heads from the vending machine. This approach connected the project to ideas of ownership and commodification: a person's face and the information associated with them could become products that someone else could acquire. Although the vending machine gave us a structure and a recognizable interaction, developing the project revealed a limitation. The most compelling part of the idea was not the act of buying a digital object, but the experience of seeing a three-dimensional representation of oneself and being able to examine it from every angle. Keeping that model inside the visual language and interaction of a vending machine risked making it feel like just another product. We were concerned that the format would restrict the user's ability to experience the model fully, particularly its 360-degree view. As a result, we decided to move away from the vending machine rather than force the central feature into a format that no longer served it.
This change marked a shift in how we understood the project. Instead of asking how personal data could be sold through a machine, we began asking what it would feel like to encounter a digital version of oneself in an environment that collects and displays people without their usual awareness. The project remained concerned with online privacy, surveillance, and the value assigned to personal information, but the audience's role became more direct. Visitors would no longer simply operate a machine to receive an object. They would become the material being collected, transformed, and presented. This helped us move from a metaphor based on a transaction towards an experience based on observation and participation.
One of the most significant new features was the introduction of ml5.js. In the revised installation, ml5.js is used for machine-learning-based object detection, allowing the system to identify objects in the camera's surroundings and recognize when a person enters its field of view. This gives the installation an active relationship with its environment. Rather than waiting for a visitor to select an option or initiate a purchase, the system observes what is happening around it and responds when someone enters the frame.
We also introduced Meshy AI to generate three-dimensional face models from captured images. When a person is detected, an image is captured and sent to Meshy AI, which produces a 3D representation. This is a major development from the first iteration because the face is no longer simply an image or a piece of information displayed on a screen. It becomes a spatial object that can be rotated, examined, and encountered from different viewpoints. We wanted to preserve this part of the process as the centre of the experience because it gives the audience something tangible to engage with, even though the object itself is digitally generated.
The presentation of these models changed alongside the technology. We explored turning the project into a gallery, where generated heads could be displayed and viewed as individual works. This experiment helped us identify the visual direction that eventually led to the current website. We were drawn to the idea of presenting faces as exhibited objects rather than ordinary photographs or profile pictures. An important visual reference was Alex Garland's film Ex Machina(2014). Our interest was less in using the film as a direct conceptual framework and more in its aesthetic treatment of artificial, human-like forms. In particular, the image of a girl reaching out to touch a human-like head stayed with us. The gesture creates an unusual sense of intimacy between a person and an artificial representation. It influenced our interest in giving the generated heads a sculptural presence, as though visitors were encountering objects in an exhibition.
The current website develops this gallery-like approach into an interactive collection. Its homepage is populated by floating and rotating 3D heads, allowing visitors to view the models and select individual ones with a mouse. Hovering and clicking become simple ways of navigating the archive, while the ability to inspect a head from different angles gives the 3D generation process room to become the focus. Selecting a model leads to a page that presents information collected from a visitor's device. We have retained the IPWho.is and LLM APIs from the earlier iteration, but their role has developed. The IPWho.is service provides device or network-related information, while the language model turns collected information and interaction context into written observations. A visitor may encounter information that could belong to them, even when they are looking at the website from the position of an observer.
The LLM API has also taken on a different function. In the first iteration, it made observations based mainly on user behaviour, such as how many times someone clicked and whether or when they left the browser tab. These interactions treated browsing behaviour as a source from which the system could infer something about the visitor. In the current version, we have integrated the machine learning output into the LLM process. Instead of relying only on clicks and tab activity, the language model can use objects detected in the environment as material for its comments. The API generates mean or derogatory remarks about the user based on the objects surrounding them. This introduces a more provocative tone and makes the system's interpretation feel deliberately intrusive. We want this feature to expose how quickly people can be profiled through limited observations, and how authoritative or personal a machine generated statement can sound even when it is based on incomplete information.
Another challenge has been coordinating systems so that output reflects what the camera has actually detected. Object recognition does not always happen instantly, and detections can change as the camera sees things. If the LLM responds too quickly or receives uncertain results, it may comment on objects that are not clearly present. This has made us consider how detection results should be checked before being passed to the LLM, keeping the interaction responsive without inventing details.
Our experiments were important because they showed us what the project needed to prioritize. The token-based vending machine was an attempt to make the exchange of personal information legible through a familiar transaction. It gave the audience a clear action buying a head but it also placed the 3D model inside a system that made it feel like merchandise. The gallery experiment moved in the opposite direction. It gave the heads more visual importance and made looking at them the central activity, although it did not yet fully resolve how visitors would move between the physical installation and the digital experience. Developing the website allowed us to combine the strongest parts of both experiments: the growing collection of faces, the sense that each model has been acquired by the system, and the opportunity to inspect and interact with each one. The final direction is therefore not simply a gallery or a vending machine. It is an evolving digital archive that borrows the visual language of an exhibition while retaining the uneasy logic of collection and possession.
Overall, the evolution from Mini-project-one has involved more than adding new software. We have changed the central interaction, the way the audience participates, and the visual form through which the project's ideas are communicated. The vending machine and token system helped us begin thinking about personal information as something that can be exchanged and owned, but they ultimately distracted from the 3D face models and the experience of encountering them. The move towards a gallery-inspired website gave those models room to become the main focus, while ml5.js, Meshy AI, IPWho.is, and the LLM API now work together to connect detection, image capture, model generation, and automated commentary. We want visitors to experience both the curiosity of exploring a collection and the discomfort of realizing that they may also be part of it. By making the audience both the observed and the observer, the project asks how easily a person can become data, an image, a model, or a judgement and how ordinary that transformation can begin to feel.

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

### References & Resources
• Ex Machina (2014), directed by Alex Garland — reference for artificial intelligence, observation, and surveillance.
• Pocket Silver, Dearwaves Designer — https://dearwavesdesigner6a3.myportfolio.com/wwwpocketsilverconcept — reference for 

### Code references: 
• Layout: https://threejs.org/examples/#webgl_effects_anaglyph
• Raycasting: https://threejs.org/examples/?q=rayc#webgl_interactive_cubes
• Used Claude to fix integration code errors from previous project and add error codes for testing (eg. 501, 404, 400 etc) 
• Codex used to implement Meshy.AI 3D generation. 
• ml5.js — machine-learning library for object detection.
• Meshy AI — AI-powered 3D generation.

### Aesthetics.
• Bristol Typeface — typography and visual identity. (Banksy's handwriting)


