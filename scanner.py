"""
scanner.py
----------
SIH QR-verification prototype.

Reads a live Windows camera feed (including an Android phone connected through
DroidCam), detects QR codes, and checks their IDs against fake_database.json.

Controls:
  q  Quit
  c  Return to camera selection1 (use this if the laptop webcam opens instead
     of DroidCam)
"""

import json
import os
import time
from contextlib import redirect_stderr

import cv2

# Keep project files next to this script so it can be run from any VS Code folder.
PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(PROJECT_DIR, "fake_database.json")

# Probe more than the usual 0-3 range: virtual cameras may be assigned a higher
# index by Windows. Change this only if you have many camera devices.
MAX_CAMERA_INDEX = 10

# Do not print the same QR result every frame while the code stays in view.
RE_ANNOUNCE_COOLDOWN = 3.0

# On Windows, DroidCam may be available through either backend. DirectShow is
# tried first because it is commonly the most reliable choice for virtual cameras.
CAMERA_BACKENDS = [
    (cv2.CAP_DSHOW, "DirectShow"),
    (cv2.CAP_MSMF, "Media Foundation"),
]


def load_database():
    """Load the local demo database. Replace this with an approved API later."""
    try:
        with open(DB_PATH, "r", encoding="utf-8") as file:
            return json.load(file)
    except FileNotFoundError:
        raise SystemExit(f"Database file not found: {DB_PATH}")
    except json.JSONDecodeError as error:
        raise SystemExit(f"Database JSON is invalid: {error}")


def try_open_camera(index, backend_flag):
    """Return an opened camera only when it can actually provide a frame."""
    # Some unavailable Windows camera indices write noisy native warnings.
    # Redirecting stderr keeps the VS Code terminal focused on useful results.
    with open(os.devnull, "w", encoding="utf-8") as null_stream, redirect_stderr(null_stream):
        camera = cv2.VideoCapture(index, backend_flag)
        if not camera.isOpened():
            camera.release()
            return None

        ok, _ = camera.read()
        if not ok:
            camera.release()
            return None

    return camera


def find_working_cameras(max_index=MAX_CAMERA_INDEX):
    """Find camera index/backend combinations that can deliver a video frame."""
    cameras = []
    for index in range(max_index):
        for backend_flag, backend_name in CAMERA_BACKENDS:
            camera = try_open_camera(index, backend_flag)
            if camera is not None:
                camera.release()
                cameras.append((index, backend_flag, backend_name))
                # Prefer the first working backend per index. This avoids showing
                # the exact same physical camera twice in the chooser.
                break
    return cameras


def choose_camera():
    """Let the user choose a detected camera rather than guessing DroidCam's index."""
    cameras = find_working_cameras()

    if not cameras:
        print("\nNo usable cameras were found.")
        print("1. Start DroidCam Client on Windows and connect your Android phone.")
        print("2. Confirm the phone video works in the Windows Camera app.")
        print("3. Close Windows Camera / Zoom / Teams, then run scanner.py again.\n")
        return None

    print("\nDetected cameras:")
    for option, (index, _, backend_name) in enumerate(cameras):
        print(f"  [{option}] Camera index {index} via {backend_name}")

    # If Windows exposes one camera only, use it automatically.
    if len(cameras) == 1:
        print("Only one camera detected; opening it automatically.\n")
        return cameras[0]

    while True:
        selected = input("Choose the DroidCam option number (or press Enter for 0): ").strip()
        if selected == "":
            return cameras[0]
        if selected.isdigit() and int(selected) < len(cameras):
            return cameras[int(selected)]
        print(f"Please enter a number from 0 to {len(cameras) - 1}.")


def check_credential(qr_text, database):
    """Look up a scanned QR value in the demo database."""
    record = database.get(qr_text)
    if record and record.get("valid") is True:
        return {
            "status": "VALID",
            "id": qr_text,
            "name": record["name"],
            "badge_no": record["badge_no"],
            "department": record["department"],
            "designation": record["designation"],
        }
    return {"status": "INVALID", "id": qr_text}


def print_result(result):
    """Print a clear terminal result for the prototype demonstration."""
    print("\n" + "=" * 46)
    if result["status"] == "VALID":
        print("STATUS: VALID DEMO GOVERNMENT ID")
        print(f"  QR ID       : {result['id']}")
        print(f"  Name        : {result['name']}")
        print(f"  Badge No.   : {result['badge_no']}")
        print(f"  Department  : {result['department']}")
        print(f"  Designation : {result['designation']}")
    else:
        print("STATUS: INVALID / NOT RECOGNIZED")
        print(f"  Scanned value: {result['id']}")
        print("  This QR does not match a demo record.")
    print("=" * 46)


def draw_verification_card(frame, result):
    """Draw a demo identity card over the live camera feed for five seconds."""
    frame_height, frame_width = frame.shape[:2]
    card_width = min(430, frame_width - 40)
    card_height = 245 if result["status"] == "VALID" else 190
    left = max(20, frame_width - card_width - 20)
    top = 95
    right = left + card_width
    bottom = min(frame_height - 20, top + card_height)

    # A dark translucent panel keeps text readable without hiding the camera feed.
    panel = frame.copy()
    cv2.rectangle(panel, (left, top), (right, bottom), (20, 20, 20), -1)
    cv2.addWeighted(panel, 0.82, frame, 0.18, 0, frame)

    is_valid = result["status"] == "VALID"
    accent = (0, 190, 0) if is_valid else (0, 0, 230)
    title = "VERIFIED DEMO CREDENTIAL" if is_valid else "UNRECOGNIZED QR CODE"
    cv2.rectangle(frame, (left, top), (right, top + 42), accent, -1)
    cv2.putText(frame, title, (left + 14, top + 28), cv2.FONT_HERSHEY_SIMPLEX, 0.62, (255, 255, 255), 2)

    if is_valid:
        details = [
            ("Name", result["name"]),
            ("Badge no.", result["badge_no"]),
            ("Department", result["department"]),
            ("Designation", result["designation"]),
            ("QR ID", result["id"]),
        ]
        y = top + 72
        for label, value in details:
            cv2.putText(frame, f"{label}:", (left + 14, y), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (180, 180, 180), 1)
            cv2.putText(frame, str(value), (left + 135, y), cv2.FONT_HERSHEY_SIMPLEX, 0.52, (255, 255, 255), 1)
            y += 30
    else:
        cv2.putText(frame, "This code is not in the demo database.", (left + 14, top + 78), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (255, 255, 255), 1)
        cv2.putText(frame, "Do not share personal information or OTPs.", (left + 14, top + 108), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (255, 255, 255), 1)
        cv2.putText(frame, f"Scanned: {result['id']}", (left + 14, top + 148), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (180, 180, 180), 1)


def scan_with_camera(camera_index, backend_flag, backend_name, database):
    """Run the QR scanner until the user quits or chooses a different camera."""
    camera = try_open_camera(camera_index, backend_flag)
    if camera is None:
        print("Could not open that camera. Another application may be using it.")
        return "choose_again"

    detector = cv2.QRCodeDetector()
    last_seen_text = None
    last_seen_time = 0.0
    card_result = None
    card_expires_at = 0.0
    camera_label = f"Camera {camera_index} ({backend_name})"

    print(f"\nScanner running on {camera_label}.")
    print("Point it at a QR code. Press 'q' to quit or 'c' to change camera.\n")

    while True:
        ok, frame = camera.read()
        if not ok:
            print("Lost the camera feed. Choose a camera again.")
            camera.release()
            cv2.destroyAllWindows()
            return "choose_again"

        data, points, _ = detector.detectAndDecode(frame)
        overlay_text = f"Scanning - {camera_label}"
        overlay_color = (200, 200, 200)  # Gray in BGR format.

        if data:
            result = check_credential(data, database)
            now = time.time()
            card_result = result
            card_expires_at = now + 5.0
            if data != last_seen_text or now - last_seen_time > RE_ANNOUNCE_COOLDOWN:
                print_result(result)
                last_seen_text = data
                last_seen_time = now

            if result["status"] == "VALID":
                overlay_text = f"VALID: {result['name']}"
                overlay_color = (0, 200, 0)  # Green.
            else:
                overlay_text = "INVALID QR"
                overlay_color = (0, 0, 255)  # Red.

            if points is not None:
                qr_points = points[0].astype(int)
                for point_index in range(len(qr_points)):
                    cv2.line(
                        frame,
                        tuple(qr_points[point_index]),
                        tuple(qr_points[(point_index + 1) % len(qr_points)]),
                        overlay_color,
                        2,
                    )

        cv2.putText(frame, overlay_text, (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 0.7, overlay_color, 2)
        cv2.putText(frame, "q: quit | c: change camera", (20, 70), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1)
        if card_result is not None and time.time() <= card_expires_at:
            draw_verification_card(frame, card_result)
        cv2.imshow("SIH QR Scanner Prototype", frame)

        key = cv2.waitKey(1) & 0xFF
        if key == ord("q"):
            camera.release()
            cv2.destroyAllWindows()
            return "quit"
        if key == ord("c"):
            camera.release()
            cv2.destroyAllWindows()
            return "choose_again"


def main():
    database = load_database()

    while True:
        selected_camera = choose_camera()
        if selected_camera is None:
            return

        camera_index, backend_flag, backend_name = selected_camera
        action = scan_with_camera(camera_index, backend_flag, backend_name, database)
        if action == "quit":
            return


if __name__ == "__main__":
    main()
