"""Download the local OpenCV models required by scanner1.py.

The models are intentionally excluded from the Git repository because they are
large binary files. This script retrieves them from the official OpenCV Zoo.
"""

from pathlib import Path
from urllib.request import urlretrieve

MODELS_DIR = Path(__file__).resolve().parent / "models"
MODELS = {
    "face_detection_yunet_2023mar.onnx": (
        "https://github.com/opencv/opencv_zoo/raw/main/"
        "models/face_detection_yunet/face_detection_yunet_2023mar.onnx"
    ),
    "face_recognition_sface_2021dec.onnx": (
        "https://github.com/opencv/opencv_zoo/raw/main/"
        "models/face_recognition_sface/face_recognition_sface_2021dec.onnx"
    ),
}


def main():
    MODELS_DIR.mkdir(exist_ok=True)
    for filename, url in MODELS.items():
        destination = MODELS_DIR / filename
        if destination.exists():
            print(f"Already present: {destination.name}")
            continue
        print(f"Downloading {filename}...")
        urlretrieve(url, destination)
        print(f"Saved: {destination}")


if __name__ == "__main__":
    main()
