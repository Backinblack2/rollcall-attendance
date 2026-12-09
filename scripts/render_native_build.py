"""Build the app on Render's native Python runtime when Git sync is unavailable."""
import subprocess
import sys


def pip(*arguments):
    subprocess.run([sys.executable, "-m", "pip", *arguments], check=True)


if __name__ == "__main__":
    pip("install", "--no-cache-dir", "-r", "requirements.txt")
    # DeepFace's metadata requires the desktop OpenCV distribution, but this
    # server uses no GUI. Replace it with the compatible headless wheel.
    pip("uninstall", "-y", "opencv-python")
    pip("install", "--no-cache-dir", "--force-reinstall", "--no-deps", "opencv-python-headless==4.11.0.86")
    subprocess.run([sys.executable, "-m", "scripts.warmup"], check=True)
