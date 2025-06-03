# local_test.py

import os
import sys

# ——— 1. Add the src directory and src/BirdNET_Analyzer to sys.path ———
HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "src")
SRC_BNA = os.path.join(SRC, "BirdNET_Analyzer")
sys.path.insert(0, SRC)      # 这样能找到 bird_detection 包
sys.path.insert(0, SRC_BNA)  # 这样能找到 birdnet_analyzer 包

print("sys.path 调整后（前两项应是 src 和 src/BirdNET_Analyzer）：")
print(sys.path[0:3], "\n")

# ——— 2. 测试 bird_detection 部分（原封不动） ———
try:
    from bird_detection.birds_detection import image_prediction, video_prediction
except Exception as e:
    print("导入 bird_detection 失败：", e)
    image_prediction = None
    video_prediction = None

# ——— 3. 测试 birdnet_analyzer 中的 audio 模块 ———
#    我们先只做“加载+基础调用”，不做完整物种识别
try:
    # 直接导入 audio.py 里的 open_audio_file 和 get_audio_file_length
    from birdnet_analyzer.audio import open_audio_file, get_audio_file_length
except Exception as e:
    print("导入 birdnet_analyzer.audio 失败：", e)
    open_audio_file = None
    get_audio_file_length = None

def test_image():
    if not image_prediction:
        print("跳过图像测试：bird_detection 模块不可用。\n")
        return

    print("=== 测试图像检测（bird_detection） ===")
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
    print(f"图像检测完毕，结果保存在 local_results/{out_name}\n")

def test_video():
    if not video_prediction:
        print("跳过视频测试：bird_detection.video_prediction 不可用。\n")
        return

    print("=== 测试视频检测（bird_detection） ===")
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
    print(f"视频检测完毕，结果保存在 local_results/{out_name}\n")

def test_audio():
    if not open_audio_file:
        print("跳过音频测试：birdnet_analyzer.audio 模块不可用。\n")
        return

    print("=== 测试音频加载（birdnet_analyzer.audio） ===")
    # 假设项目里有一个示例音频放在 tests 目录下 (如果没有，你自行找一个 .wav 放这里)
    audio_file = os.path.join(SRC, "BirdNET_Analyzer", "birdnet_analyzer", "example", "soundscape.wav")
    if not os.path.exists(audio_file):
        print(f"示例音频文件不存在，请自行把一个 .wav 放到：{audio_file}\n")
        return

    # 只调用 open_audio_file 看看能否返回信号和采样率
    try:
        sig, rate = open_audio_file(audio_file, sample_rate=48000, offset=0.0, duration=5.0)
        length = get_audio_file_length(audio_file)
        print(f"已成功打开音频：{audio_file}")
        print(f" - 采样率(samplerate): {rate}")
        print(f" - 读入信号数组长度(sig.shape): {sig.shape}")
        print(f" - 文件总时长(seconds): {length:.2f} 秒\n")
    except Exception as e:
        print("调用 open_audio_file 时出错：", e, "\n")

if __name__ == "__main__":
    # 确保结果输出目录存在
    os.makedirs(os.path.join(HERE, "local_results"), exist_ok=True)

    # test_image()   # 测试图像
    # test_video()   # 测试视频
    test_audio()   # 测试音频
