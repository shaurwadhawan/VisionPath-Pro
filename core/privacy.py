from typing import Optional
import numpy as np

def blur_faces_pil(pil_img, strength: int = 25):
    # privacy mode helper
    # goal: blur faces enough to be “obviously anonymized” but not nuke the whole frame

    """
    Face blur using OpenCV Haar cascade.
    Returns a new PIL image. If OpenCV isn't available or no faces found, returns original.
    """

    # opencv isn't always installed depending on environment
    # (and i really don't want the whole app crashing just because blur is missing)
    try:
        import cv2
        from PIL import Image
    except Exception:
        return pil_img  # no cv2 -> no blur -> just return original, keep moving

    # PIL -> numpy array (opencv likes numpy)
    img = np.array(pil_img.convert("RGB"))
    gray = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)  # cascade wants grayscale

    # classic haar cascade. old-school but fast + offline.
    # NOTE: this path works on most installs, cv2 ships the haar files
    cascade = cv2.CascadeClassifier(
        cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
    )

    # detect faces
    # scaleFactor/minNeighbors are the annoying "tune until it's not trash" knobs
    faces = cascade.detectMultiScale(
        gray,
        scaleFactor=1.1,
        minNeighbors=5,
        minSize=(40, 40),
    )

    # nothing detected -> don’t mess with the image
    # (also avoids weird edge cases where faces returns empty)
    if faces is None or len(faces) == 0:
        return pil_img

    # strength note:
    # strength=31 is the sweet spot for blurring faces without making the rest of the image unreadable
    # (lower than that and you can still kinda see features… which defeats the point)
    for (x, y, w, h) in faces:
        # region of interest
        roi = img[y:y+h, x:x+w]

        # gaussian blur kernel has to be odd or opencv complains (learned this the hard way…)
        k = max(3, strength | 1)  # force odd kernel

        # blur just the face box, not the whole frame
        blurred = cv2.GaussianBlur(roi, (k, k), 0)
        img[y:y+h, x:x+w] = blurred

    # numpy -> PIL again so streamlit can display it normally
    return Image.fromarray(img)
