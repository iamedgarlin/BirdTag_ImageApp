# local_test.py
import os
import sys

# 把 src 目录加入 sys.path
HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "src")
sys.path.insert(0, SRC)

# 1. 测试 bird_detection（YOLO/Ultralytics + Supervision）
from bird_detection.birds_detection import image_prediction, video_prediction

# 2. 测试 birdnet_analyzer（音频模型）
#    在 birdnet_analyzer 包里，有一个 birdnet_wrapper.py 之类的脚本，你需要根据它的目录结构自行调整下面的 import
try:
    from birdnet_analyzer.analyze import audio  # 这里假设 audio.py(这里路径未找到，举例) 里有 main() 或 detect() 函数
except ImportError:
    audio = None

def test_image():
    print("=== 测试图像检测（bird_detection） ===")
    #  test_images 目录下的一张图片路径
    img_path = os.path.join(SRC, "bird_detection", "test_images", "crows_1.jpg")
    out_name = "crows_result_test.jpg"
    image_prediction(
        image_path=img_path,
        result_filename=out_name,
        save_dir=os.path.join(HERE, "local_results"),
        confidence=0.5,
        model=os.path.join(SRC, "bird_detection", "model.pt")
    )
    print(f"图像检测完毕，结果保存在 local_results/{out_name}\n")

def test_video():
    print("=== 测试视频检测（bird_detection） ===")
    vid_path = os.path.join(SRC, "bird_detection", "test_videos", "crows.mp4")
    out_name = "crows_video_result.mp4"
    video_prediction(
        video_path=vid_path,
        result_filename=out_name,
        save_dir=os.path.join(HERE, "local_results"),
        confidence=0.5,
        model=os.path.join(SRC, "bird_detection", "model.pt")
    )
    print(f"视频检测完毕，结果保存在 local_results/{out_name}\n")

def test_audio():
    print("=== 测试音频检测（birdnet_analyzer） ===")
    if audio is None:
        print("未找到 birdnet_analyzer.analyze.audio 模块，请检查路径或模块结构。")
        return

    # 这里假设 birdnet_analyzer/analyze/audio.py 里，定义了一个函数 detect(file_path)，返回标签列表，目前路径还没找到具体的
    audio_file = os.path.join(SRC, "birdnet_analyzer", "tests", "example", "test_audio.wav")
    if not os.path.exists(audio_file):
        print(f"示例音频文件不存在：{audio_file}")
        return

    # detect() 返回 (tags_list, confidences)
    try:
        tags, confidences = audio.detect(audio_file)
        print(f"识别到标签：{tags}，置信度：{confidences}\n")
    except Exception as e:
        print("调用 birdnet_analyzer 发生错误：", e)

if __name__ == "__main__":
    os.makedirs("local_results", exist_ok=True)
    test_image()     # 测试图像  成功
    test_video()     # 测试视频  成功
    test_audio()     # 测试视频  失败，路径问题
