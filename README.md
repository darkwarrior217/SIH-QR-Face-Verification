# SIH QR Face Verification Prototype

A local Python prototype for demonstrating a safer government-credential flow:

1. Scan a QR ID.
2. Check the QR ID against a local demo database.
3. Show only safe credential fields.
4. In `scanner1.py`, compare the live face only with the consented reference image linked to that QR ID.

> **Prototype notice:** This project uses fictional demo records and local files. It is not connected to any government system and is not production identity-verification software. A face-match result is not a liveness check; a photo or display can still potentially pass.

## Features

- Valid and invalid QR ID handling
- Camera selection for Windows / DroidCam
- Local JSON demo database
- QR-linked, one-to-one offline face comparison in `scanner1.py`
- A 20-second verification session: scan the QR first, then show one live face
- Clear visual result card with QR record and reference-photo filename

## Project files

| File | Purpose |
| --- | --- |
| `scanner.py` | QR-scanning prototype with valid/invalid credential display |
| `scanner1.py` | QR scan plus local QR-linked face-comparison demo |
| `fake_database.json` | Fictional demo credential records |
| `GOV-1001.png`, etc. | Test QR images |
| `download_models.py` | Downloads the official local OpenCV models needed by `scanner1.py` |

## Setup

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
python download_models.py
```

## Add your own consented face reference

Real photos are deliberately excluded from this public repository.

1. Create a `faces` folder.
2. Add a clear, consented, front-facing reference image, such as `faces/GOV-1001.jpg`.
3. In `fake_database.json`, set the matching record's `photo` field:

```json
"photo": "faces/GOV-1001.jpg"
```

Only use images you have permission to use. Do not upload real government, personal, or biometric data to a public repository.

## Run the demos

### QR validation

```powershell
python scanner.py
```

### QR + face comparison

```powershell
python scanner1.py
```

For `scanner1.py`:

1. Select the DroidCam camera option.
2. Scan `GOV-1001.png`.
3. Within 20 seconds, show one face to the camera.
4. Read the result: `FACE MATCH (DEMO)`, `FACE MISMATCH`, or a visibility/status message.

## Privacy and limitations

- All current face comparison runs locally on the computer.
- This prototype is not a liveness-proof system.
- It is not suitable for real government verification, law-enforcement action, or automated decisions about people.
- Add liveness checks, strong security, encryption, audit trails, legal review, consent controls, and human review before considering a real-world use case.

## Model sources

`download_models.py` downloads the official OpenCV Zoo YuNet face detector and SFace recognition model.
