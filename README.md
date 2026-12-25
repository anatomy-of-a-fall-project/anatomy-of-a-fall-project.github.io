# Fall Project

An experimental, local fall-detection prototype for macOS using OpenCV and MediaPipe. Optional Telegram notifications and photos. Not a medical or emergency device. See [the user guide](source/LISEZ-MOI.txt) and [the website](index.html).

## Installation

- macOS Intel (MacBook Pro 2018 tested with the earlier working version; the renamed release has not been run on macOS here).
- Install Python 3.12 from [python.org](https://www.python.org/downloads/release/python-31210/).
- Unzip the release in `downloads/`, open Terminal, type `bash ` (with trailing space), drag the launcher `Lancer_Fall_Project.command` into Terminal and press Enter.
- See the website or the user guide for RTSP, Telegram, calibration and safety precautions.

**Privacy:** do not commit credentials, RTSP addresses, images or local preferences. Existing preferences are saved outside this repository. Telegram photos are opt-in and are not end-to-end encrypted. Obtain the consent of those filmed.

**Limitations:** this is not a certified fall detector. Missed detections, false positives and downtime are possible. No emergency services are contacted. Do not use it as a sole safety measure.

## Repository structure

- `index.html`: static project website.
- `source/`: editable application code and launcher.
- `downloads/`: distributable ZIP, including the source and license.
- `LICENSE`: MIT license for this project's code; third-party dependencies retain their own licenses.

## Publish to GitHub Pages

1. Create a new public repository named `fall-project`.
2. Upload the **contents** of this folder at the repository root (not the outer folder). Commit them to `main`.
3. In Settings → Pages, choose Deploy from a branch, then `main` / `(root)`, and Save.
4. After deployment, the site should be available at `https://<account>.github.io/fall-project/`.

The site derives its GitHub source link from the published Pages address. No backend, analytics or account is required to view it.

The locally bundled original Fall Teletext font is included under the same MIT license, with its generator in source/fonts/. No third-party font service is used.

The homepage embeds the supplied Charlie Chaplin GIF through GIPHY with attribution. Internet access to GIPHY is required for the animation; the rest of the site remains independently usable.
