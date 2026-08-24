"""
scanner1.py
-----------
SIH prototype: QR credential validation plus offline QR-linked face comparison.

This is a local demo only. It checks a live face against the reference photo
assigned to the QR ID in fake_database.json. It does not use a cloud API or a
public face database, and it does not provide production-grade liveness checks.

Controls:
  q  Quit
  c  Return to camera selection
"""

import json
import os
import time
from contextlib import redirect_stderr

import cv2
1
PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(PROJECT_DIR, "fake_database.json")

# Official OpenCV Zoo models downloaded locally into this project.
FACE_DETECTION_MODEL = os.path.join(PROJECT_DIR, "models", "face_detection_yunet_2023mar.onnx")
FACE_RECOGNITION_MODEL = os.path.join(PROJECT_DIR, "models", "face_recognition_sface_2021dec.onnx")

# OpenCV's recommended cosine threshold for its SFace recognition model.
# A score equal to or above this value is treated as a prototype face match.
FACE_MATCH_THRESHOLD = 0.363
MAX_CAMERA_INDEX = 10
RE_ANNOUNCE_COOLDOWN = 3.0
FACE_CHECK_COOLDOWN = 0.8
CAMERA_BACKENDS = [
    (cv2.CAP_DSHOW, "DirectShow"),
    (cv2.CAP_MSMF, "Media Foundation"),
]


def load_database():
    """Load the local prototype credential records."""
    try:
        with open(DB_PATH, "r", encoding="utf-8") as file:
            return json.load(file)
    except FileNotFoundError:
        raise SystemExit(f"Database file not found: {DB_PATH}")
    except json.JSONDecodeError as error:
        raise SystemExit(f"Database JSON is invalid: {error}")


def load_face_models():
    """Load local OpenCV models used for one-to-one face comparison."""
    if not os.path.exists(FACE_DETECTION_MODEL) or not os.path.exists(FACE_RECOGNITION_MODEL):
        raise SystemExit("Face-comparison model files are missing from the models folder.")
    if not hasattr(cv2, "FaceDetectorYN_create") or not hasattr(cv2, "FaceRecognizerSF_create"):
        raise SystemExit(
            "Your OpenCV version is too old for this feature. Run: pip install --upgrade opencv-python"
        )

    detector = cv2.FaceDetectorYN_create(
        FACE_DETECTION_MODEL,
        "",
        (320, 320),
        0.6,  # More tolerant for the small/soft passport-style demo photo.
        0.3,
        5000,
    )
    recognizer = cv2.FaceRecognizerSF_create(FACE_RECOGNITION_MODEL, "")
    return detector, recognizer


def detect_faces(image, detector):
    """Return all faces found by YuNet, sorted from largest to smallest."""
    height, width = image.shape[:2]
    detector.setInputSize((width, height))
    _, faces = detector.detect(image)
    if faces is None:
        return []
    return sorted(faces, key=lambda face: float(face[2] * face[3]), reverse=True)


def create_face_feature(image, detector, recognizer):
    """Create a feature vector for the largest face in an image, if one is visible."""
    faces = detect_faces(image, detector)
    if not faces:
        return None
    aligned_face = recognizer.alignCrop(image, faces[0])
    return recognizer.feature(aligned_face)


def load_reference_features(database, detector, recognizer):
    """Create local face features only for records that have an enrolled demo photo."""
    features = {}
    for qr_id, record in database.items():
        photo_path = record.get("photo")
        if not photo_path:
            continue

        absolute_path = os.path.join(PROJECT_DIR, photo_path)
        image = cv2.imread(absolute_path)
        if image is None:
            print(f"Warning: enrolled photo for {qr_id} could not be read: {absolute_path}")
            continue

        feature = create_face_feature(image, detector, recognizer)
        if feature is None:
            print(f"Warning: no clear face found in enrolled photo for {qr_id}.")
            continue

        features[qr_id] = feature
        print(f"Face reference enrolled for {qr_id}.")
    return features


def compare_live_face(qr_id, frame, detector, recognizer, reference_features):
    """Compare the largest live face only with the reference photo for this QR ID."""
    if qr_id not in reference_features:
        return "NOT_ENROLLED", None, []

    faces = detect_faces(frame, detector)
    if not faces:
        return "NO_FACE", None, []

    # Keep the demo unambiguous: one person should be in front of the camera.
    if len(faces) > 1:
        return "MULTIPLE_FACES", None, faces

    aligned_face = recognizer.alignCrop(frame, faces[0])
    live_feature = recognizer.feature(aligned_face)
    score = recognizer.match(
        reference_features[qr_id], live_feature, cv2.FaceRecognizerSF_FR_COSINE
    )
    if score >= FACE_MATCH_THRESHOLD:
        return "MATCH", score, faces
    return "MISMATCH", score, faces


def try_open_camera(index, backend_flag):
    """Return an opened camera only when it can deliver a video frame."""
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
    """Find usable Windows camera indexes, including a DroidCam virtual camera."""
    cameras = []
    for index in range(max_index):
        for backend_flag, backend_name in CAMERA_BACKENDS:
            camera = try_open_camera(index, backend_flag)
            if camera is not None:
                camera.release()
                cameras.append((index, backend_flag, backend_name))
                break  # Do not list the same camera twice under two backends.
    return cameras


def choose_camera():
    """Let the user choose the phone camera instead of guessing its device index."""
    cameras = find_working_cameras()
    if not cameras:
        print("\nNo usable cameras found. Start DroidCam, close other camera apps, and retry.\n")
        return None

    print("\nDetected cameras:")
    for option, (index, _, backend_name) in enumerate(cameras):
        print(f"  [{option}] Camera index {index} via {backend_name}")

    if len(cameras) == 1:
        return cameras[0]

    while True:
        selected = input("Choose the DroidCam option number (or press Enter for 0): ").strip()
        if selected == "":
            return cameras[0]
        if selected.isdigit() and int(selected) < len(cameras):
            return cameras[int(selected)]
        print(f"Please enter a number from 0 to {len(cameras) - 1}.")


def check_credential(qr_text, database):
    """Look up the QR ID and return only safe demo credential fields."""
    record = database.get(qr_text)
    if record and record.get("valid") is True:
        return {
            "status": "VALID",
            "id": qr_text,
            "name": record["name"],
            "badge_no": record["badge_no"],
            "department": record["department"],
            "designation": record["designation"],
            "reference_photo": record.get("photo"),
            "face_status": "CHECKING",
            "face_score": None,
        }
    return {"status": "INVALID", "id": qr_text, "face_status": "NOT_APPLICABLE", "face_score": None}


def face_status_text(status, score):
    """Return user-facing wording that does not overstate prototype confidence."""
    if status == "MATCH":
        return f"FACE MATCH (demo)  score: {score:.3f}"
    if status == "MISMATCH":
        return f"FACE MISMATCH  score: {score:.3f}"
    if status == "NO_FACE":
        return "NO FACE VISIBLE - look at the camera"
    if status == "MULTIPLE_FACES":
        return "MULTIPLE FACES - show one face only"
    if status == "NOT_ENROLLED":
        return "NO FACE REFERENCE ENROLLED"
    return "CHECKING FACE AGAINST QR RECORD..."


def print_result(result):
    """Print QR and face-comparison results to the VS Code terminal."""
    print("\n" + "=" * 54)
    if result["status"] == "VALID":
        print("STATUS: VALID DEMO GOVERNMENT ID")
        print(f"  QR ID       : {result['id']}")
        print(f"  Name        : {result['name']}")
        print(f"  Badge No.   : {result['badge_no']}")
        print(f"  Department  : {result['department']}")
        print(f"  Designation : {result['designation']}")
        print(f"  Reference   : {result.get('reference_photo') or 'No photo enrolled'}")
        print(f"  Face check  : {face_status_text(result['face_status'], result['face_score'])}")
    else:
        print("STATUS: INVALID / NOT RECOGNIZED")
        print(f"  Scanned value: {result['id']}")
        print("  This QR does not match a demo record.")
    print("=" * 54)


def draw_face_box(frame, faces, face_status):
    """Draw the detected live face and show whether it matches the QR record."""
    if not faces:
        return

    color = (0, 200, 0) if face_status == "MATCH" else (0, 0, 255) if face_status == "MISMATCH" else (0, 255, 255)
    for face in faces:
        x, y, width, height = [int(value) for value in face[:4]]
        cv2.rectangle(frame, (x, y), (x + width, y + height), color, 2)


def draw_verification_card(frame, result):
    """Draw a QR + face-verification card over the live camera view."""
    frame_height, frame_width = frame.shape[:2]
    card_width = min(455, frame_width - 40)
    card_height = 275 if result["status"] == "VALID" else 190
    left = max(20, frame_width - card_width - 20)
    top = 105
    right = left + card_width
    bottom = min(frame_height - 20, top + card_height)

    panel = frame.copy()
    cv2.rectangle(panel, (left, top), (right, bottom), (20, 20, 20), -1)
    cv2.addWeighted(panel, 0.82, frame, 0.18, 0, frame)

    is_valid = result["status"] == "VALID"
    face_match = result.get("face_status") == "MATCH"
    accent = (0, 190, 0) if is_valid and face_match else (0, 165, 255) if is_valid else (0, 0, 230)
    title = "QR VALID + FACE MATCH" if is_valid and face_match else "VALID QR - FACE CHECK" if is_valid else "UNRECOGNIZED QR CODE"
    cv2.rectangle(frame, (left, top), (right, top + 42), accent, -1)
    cv2.putText(frame, title, (left + 14, top + 28), cv2.FONT_HERSHEY_SIMPLEX, 0.61, (255, 255, 255), 2)

    if is_valid:
        details = [
            ("Name", result["name"]),
            ("Badge no.", result["badge_no"]),
            ("Department", result["department"]),
            ("Designation", result["designation"]),
            ("Reference", os.path.basename(result.get("reference_photo") or "Not enrolled")),
            ("Face check", face_status_text(result["face_status"], result["face_score"])),
        ]
        y = top + 72
        for label, value in details:
            cv2.putText(frame, f"{label}:", (left + 14, y), cv2.FONT_HERSHEY_SIMPLEX, 0.46, (180, 180, 180), 1)
            cv2.putText(frame, str(value), (left + 120, y), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 1)
            y += 31
    else:
        cv2.putText(frame, "This QR is not in the demo database.", (left + 14, top + 78), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (255, 255, 255), 1)
        cv2.putText(frame, "Do not share personal information or OTPs.", (left + 14, top + 108), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (255, 255, 255), 1)
        cv2.putText(frame, f"Scanned: {result['id']}", (left + 14, top + 148), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (180, 180, 180), 1)


def scan_with_camera(camera_index, backend_flag, backend_name, database, detector, recognizer, reference_features):
    """Scan a QR once, then keep its face-check session open for 20 seconds."""
    camera = try_open_camera(camera_index, backend_flag)
    if camera is None:
        print("Could not open that camera. Another application may be using it.")
        return "choose_again"

    qr_detector = cv2.QRCodeDetector()
    camera_label = f"Camera {camera_index} ({backend_name})"
    last_face_check_time = 0.0
    active_result = None
    active_until = 0.0
    last_printed_face_status = None
    last_scanned_data = None
    last_qr_scan_time = 0.0

    print(f"\nScanner running on {camera_label}.")
    print("Step 1: scan the QR. Step 2: point the camera at one face within 20 seconds.")
    print("Press 'q' to quit or 'c' to change camera.\n")

    while True:
        ok, frame = camera.read()
        if not ok:
            print("Lost the camera feed. Choose a camera again.")
            camera.release()
            cv2.destroyAllWindows()
            return "choose_again"

        now = time.time()
        data, points, _ = qr_detector.detectAndDecode(frame)
        overlay_text = f"Step 1: scan QR - {camera_label}"
        overlay_color = (200, 200, 200)
        live_faces = []

        # A QR scan begins or refreshes a short-lived verification session.
        if data and (data != last_scanned_data or now - last_qr_scan_time > RE_ANNOUNCE_COOLDOWN):
            active_result = check_credential(data, database)
            active_until = now + 20.0
            last_scanned_data = data
            last_qr_scan_time = now
            last_printed_face_status = None
            print_result(active_result)

            if points is not None:
                qr_points = points[0].astype(int)
                for point_index in range(len(qr_points)):
                    cv2.line(frame, tuple(qr_points[point_index]), tuple(qr_points[(point_index + 1) % len(qr_points)]), (0, 200, 0) if active_result["status"] == "VALID" else (0, 0, 255), 2)

        # Once a valid QR has been scanned, the user can move from the QR to the
        # live person; no QR needs to remain in the camera frame during these 20 s.
        if active_result is not None and now <= active_until:
            seconds_left = max(0, int(active_until - now))
            if active_result["status"] == "VALID":
                if now - last_face_check_time >= FACE_CHECK_COOLDOWN:
                    face_status, face_score, live_faces = compare_live_face(
                        active_result["id"], frame, detector, recognizer, reference_features
                    )
                    active_result["face_status"] = face_status
                    active_result["face_score"] = face_score
                    last_face_check_time = now

                    if face_status != last_printed_face_status:
                        print_result(active_result)
                        last_printed_face_status = face_status
                else:
                    live_faces = detect_faces(frame, detector)

                face_status = active_result["face_status"]
                if face_status == "MATCH":
                    overlay_text = f"FACE MATCH (DEMO) - session ends in {seconds_left}s"
                    overlay_color = (0, 200, 0)
                elif face_status == "MISMATCH":
                    overlay_text = f"FACE MISMATCH - session ends in {seconds_left}s"
                    overlay_color = (0, 0, 255)
                else:
                    overlay_text = f"{face_status_text(face_status, active_result['face_score'])} - {seconds_left}s"
                    overlay_color = (0, 165, 255)
            else:
                overlay_text = f"INVALID QR - session ends in {seconds_left}s"
                overlay_color = (0, 0, 255)
        elif active_result is not None:
            active_result = None
            overlay_text = "Session expired - scan QR again"
            overlay_color = (0, 165, 255)

        if not live_faces:
            live_faces = detect_faces(frame, detector)
        draw_face_box(frame, live_faces, active_result.get("face_status") if active_result else "CHECKING")

        cv2.putText(frame, overlay_text, (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 0.57, overlay_color, 2)
        cv2.putText(frame, "q: quit | c: change camera", (20, 70), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1)
        cv2.putText(frame, "Demo only: QR-linked comparison, not liveness proof", (20, 95), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (0, 255, 255), 1)
        if active_result is not None:
            draw_verification_card(frame, active_result)
        cv2.imshow("SIH QR Scanner - Face Verification Demo", frame)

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
    detector, recognizer = load_face_models()
    reference_features = load_reference_features(database, detector, recognizer)

    if not reference_features:
        raise SystemExit("No usable face-reference photos were enrolled. Check fake_database.json and faces/.")

    while True:
        selected_camera = choose_camera()
        if selected_camera is None:
            return
        camera_index, backend_flag, backend_name = selected_camera
        action = scan_with_camera(
            camera_index,
            backend_flag,
            backend_name,
            database,
            detector,
            recognizer,
            reference_features,
        )
        if action == "quit":
            return


if __name__ == "__main__":
    main()
