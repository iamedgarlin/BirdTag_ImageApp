# local_test.py

import os
import sys

# ——— 1. Add the src directory and src/BirdNET_Analyzer to sys.path ———
HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "src")
SRC_BNA = os.path.join(SRC, "BirdNET_Analyzer")
sys.path.insert(0, SRC)
sys.path.insert(0, SRC_BNA)

# ——— 2. Testing the bird_detection section ———
try:
    from bird_detection.birds_detection import image_prediction, video_prediction
except Exception as e:
    print("Importing bird_detection failed: ", e)
    image_prediction = None
    video_prediction = None

# ——— 3. Testing the audio module in birdnet_analyzer ———
#    这里先只做“加载+基础调用”，不做完整物种识别
try:
    # Directly import open_audio_file and get_audio_file_length in audio.py
    from birdnet_analyzer.audio import open_audio_file, get_audio_file_length
except Exception as e:
    print("Importing birdnet_analyzer.audio failed:", e)
    open_audio_file = None
    get_audio_file_length = None

def test_image():
    if not image_prediction:
        print("Skipping image test: bird_detection module is not available.\n")
        return

    print("=== Test image detection (bird_detection) ===")
    img_path = os.path.join(SRC, "bird_detection", "test_images", "crows_1.jpg")
    out_name = "crows_result_test.jpg"
    out_dir = os.path.join(HERE, "local_results")
    os.makedirs(out_dir, exist_ok=True)

    image_prediction(
        image_path=img_path,
        result_filename=out_name,
        save_dir=out_dir,
        confidence=0.5,
        model=os.path.join(SRC, "bird_detection", "model.pt")
    )
    print(f"The image detection is completed and the results are saved in local_results/{out_name}\n")

def test_video():
    if not video_prediction:
        print("Skipping video test: bird_detection.video_prediction is not available.\n")
        return

    print("=== Test video detection (bird_detection) ===")
    vid_path = os.path.join(SRC, "bird_detection", "test_videos", "crows.mp4")
    out_name = "crows_video_result.mp4"
    out_dir = os.path.join(HERE, "local_results")
    os.makedirs(out_dir, exist_ok=True)

    video_prediction(
        video_path=vid_path,
        result_filename=out_name,
        save_dir=out_dir,
        confidence=0.5,
        model=os.path.join(SRC, "bird_detection", "model.pt")
    )
    print(f"The video detection is completed and the results are saved in local_results/{out_name}\n")

def test_audio():
    if not open_audio_file:
        print("Skipping audio test: birdnet_analyzer.audio module not available.\n")
        return

    print("=== Test audio loading (birdnet_analyzer.audio) ===")
    # Test audio file address
    audio_file = os.path.join(SRC, "BirdNET_Analyzer", "birdnet_analyzer", "example", "soundscape.wav")
    if not os.path.exists(audio_file):
        print(f"The sample audio file does not exist. Please put a .wav file in: {audio_file}\n")
        return

    # Just call open_audio_file to see if it can return the signal and sampling rate
    try:
        sig, rate = open_audio_file(audio_file, sample_rate=48000, offset=0.0, duration=5.0)
        length = get_audio_file_length(audio_file)
        print(f"Audio opened successfully: {audio_file}")
        print(f" - Sampling rate: {rate}")
        print(f" - Read in signal array length(sig.shape): {sig.shape}")
        print(f" - Total file length(seconds): {length:.2f} 秒\n")
    except Exception as e:
        print("Error when calling open_audio_file: ", e, "\n")

if __name__ == "__main__":
    # Make sure the output directory exists
    os.makedirs(os.path.join(HERE, "local_results"), exist_ok=True)

    # test_image()   # 测试图像
    # test_video()   # 测试视频
    test_audio()   # 测试音频
