# local_test.py
import os
import sys

# First add the src directory to sys.path so that Python can import these two submodules
HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "src")
sys.path.insert(0, SRC)

# 1. testbird_detection（YOLO/Ultralytics + Supervision）
from bird_detection.birds_detection import image_prediction, video_prediction

# 2. Testing birdnet_analyzer (audio model)
#    Assuming that there is a script like birdnet_wrapper.py in the birdnet_analyzer package, you need to adjust the following imports according to its directory structure.
try:
    from BirdNET_Analyzer.birdnet_analyzer import audio  # For example, here we assume that there is a main() or detect() function in audio.py
except ImportError:
    audio = None

def test_image():
    print("=== Test image detection（bird_detection） ===")
    img_path = os.path.join(SRC, "bird_detection", "test_images", "crows_1.jpg")
    out_name = "crows_result_test.jpg"
    image_prediction(
        image_path=img_path,
        result_filename=out_name,
        save_dir=os.path.join(HERE, "local_results"),
        confidence=0.5,
        model=os.path.join(SRC, "bird_detection", "model.pt")
    )
    print(f"The image detection is completed and the results are saved in local_results/{out_name}\n")

def test_video():
    print("=== Test video detection（bird_detection） ===")
    vid_path = os.path.join(SRC, "bird_detection", "test_videos", "crows.mp4")
    out_name = "crows_video_result.mp4"
    video_prediction(
        video_path=vid_path,
        result_filename=out_name,
        save_dir=os.path.join(HERE, "local_results"),
        confidence=0.5,
        model=os.path.join(SRC, "bird_detection", "model.pt")
    )
    print(f"The video detection is completed and the results are saved in local_results/{out_name}\n")

def test_audio():
    print("=== Test Audio Detection（birdnet_analyzer） ===")
    if audio is None:
        print("The birdnet_analyzer.analyze.audio module was not found, please check the path or module structure.")
        return

    audio_file = os.path.join(SRC, "birdnet_analyzer", "tests", "example", "soundscape.wav")
    if not os.path.exists(audio_file):
        print(f"The sample audio file does not exist：{audio_file}")
        return

    try:
        tags, confidences = audio.detect(audio_file)
        print(f"Identify the tag：{tags}，Confidence：{confidences}\n")
    except Exception as e:
        print("Error calling birdnet_analyzer：", e)

if __name__ == "__main__":
    os.makedirs("local_results", exist_ok=True)
    test_image()
    # test_video()
    test_audio()
