# 文件路径：E:\monashProgram\fit5225\ass3\A3\pixtag-aws-imageapp-group1\local_test_video_audio\lambda_test.py

import os
import sys
import cv2
from ultralytics import YOLO

# ─── 将项目的 src 目录加入 Python 模块搜索路径 ───────────────────────────────────
HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(HERE, os.pardir))
SRC = os.path.join(PROJECT_ROOT, "src")
# BirdNET_Analyzer 的包在 src\BirdNET_Analyzer\birdnet_analyzer 里
BNA = os.path.join(SRC, "BirdNET_Analyzer", "birdnet_analyzer")
sys.path.insert(0, SRC)
sys.path.insert(0, BNA)


# ─── BirdNET_Analyzer 音频推理导入 ────────────────────────────────────────────────
audio = None
try:
    # 这里确保 sys.path 包含 birdnet_analyzer 所在目录
    from analyze import audio as bird_audio_module
    audio = bird_audio_module
except ImportError as e:
    print("ERROR: 无法导入 BirdNET_Analyzer 中的 audio 模块，检查 birdnet_requirements.txt 是否安装完成。")
    print("Exception:", e)


# ─── 简单版视频推理函数（绕过 Supervision 依赖）────────────────────────────────
def video_prediction_simple(video_path, result_filename, save_dir, conf_thresh=0.5, model_path=None):
    """
    使用最简方式（OpenCV + Ultralytics YOLO）对视频做帧级推理，
    在每帧上画矩形框和标签，然后输出到一个新的视频文件。
    """

    if not os.path.exists(video_path):
        print(f"ERROR: 视频文件不存在：{video_path}")
        return

    # 确保输出目录存在
    os.makedirs(save_dir, exist_ok=True)
    output_path = os.path.join(save_dir, result_filename)

    # 打开输入视频
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        print(f"ERROR: 无法打开视频：{video_path}")
        return

    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height= int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps   = cap.get(cv2.CAP_PROP_FPS) or 25.0

    # FourCC 编码器，此处使用 XVID（也可改成 MJPG 等）
    fourcc = cv2.VideoWriter_fourcc(*"XVID")
    out = cv2.VideoWriter(output_path, fourcc, fps, (width, height))

    # 加载 YOLO 模型
    if model_path is None or not os.path.exists(model_path):
        print(f"ERROR: YOLO 模型文件不存在：{model_path}")
        cap.release()
        return

    print(f"Loading YOLO model from: {model_path}")
    model = YOLO(model_path)  # Ultralytics YOLO
    names = model.names      # 类别字典

    frame_count = 0
    while True:
        ret, frame = cap.read()
        if not ret:
            break

        frame_count += 1
        # 推理：单帧
        result = model(frame)[0]
        boxes   = result.boxes.xyxy.cpu().numpy()   # [[x1, y1, x2, y2], ...]
        cls_ids = result.boxes.cls.cpu().numpy()    # [cid, cid, ...]
        confs   = result.boxes.conf.cpu().numpy()   # [conf, conf, ...]

        # 遍历所有检测到的框
        for box, cid, conf in zip(boxes, cls_ids, confs):
            if conf < conf_thresh:
                continue
            x1, y1, x2, y2 = map(int, box)
            label_text = f"{names[int(cid)]} {conf*100:.1f}%"
            # 画矩形框
            cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 255, 0), 2)
            # 写标签文字
            cv2.putText(
                frame,
                label_text,
                (x1, max(y1 - 5, 0)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.5,
                (0, 255, 0),
                1,
                cv2.LINE_AA
            )

        # 将标注后的帧写入输出视频
        out.write(frame)

    cap.release()
    out.release()
    print(f"Video processing complete. Flipped through {frame_count} frames.")
    print(f"✅ 本地视频推理完成，输出文件：{output_path}")


# ─── 本地测试：视频推理 ───────────────────────────────────────────────────
def test_video():
    """
    本地测试视频推理。示例视频：src/bird_detection/test_videos/crows.mp4
    """
    print("\n=== 开始测试：视频推理 (video_prediction_simple) ===")
    vid_path   = os.path.join(SRC, "bird_detection", "test_videos", "crows.mp4")
    model_path = os.path.join(SRC, "bird_detection", "model.pt")

    # 输出文件名 & 存放目录
    out_name = "crows_detected_local.avi"
    save_dir = os.path.join(HERE, "results")

    print(f"Input Video = {vid_path}")
    print(f"YOLO Model  = {model_path}")
    print(f"Save to     = {os.path.join(save_dir, out_name)}")

    video_prediction_simple(
        video_path=vid_path,
        result_filename=out_name,
        save_dir=save_dir,
        conf_thresh=0.5,
        model_path=model_path
    )


# ─── 本地测试：音频推理 ───────────────────────────────────────────────────
def test_audio():
    """
    本地测试音频推理。示例音频：src/BirdNET_Analyzer/birdnet_analyzer/example/soundscape.wav
    使用 BirdNET_Analyzer 的 audio.detect() 函数。
    """
    print("\n=== 开始测试：音频推理 (BirdNET_Analyzer) ===")
    if audio is None:
        print("跳过音频测试：未能导入 birdnet_analyzer.analyze.audio 模块。")
        return

    audio_file = os.path.join(
        SRC, "BirdNET_Analyzer", "birdnet_analyzer", "example", "soundscape.wav"
    )
    if not os.path.exists(audio_file):
        print(f"ERROR: 示例音频文件不存在：{audio_file}")
        return

    try:
        # BirdNET_Analyzer audio.detect() → 返回 (tags: List[str], confidences: List[float])
        tags, confidences = audio.detect(audio_file)
        print("✅ 音频推理完成。检测到的鸟类标签：", tags)
        print("对应置信度(0～1)：", confidences, "\n")
    except Exception as e:
        print("❌ 调用 BirdNET_Analyzer 时发生错误：", e)


if __name__ == "__main__":
    # 1. 创建结果输出目录：local_test_video_audio/results/
    os.makedirs(os.path.join(HERE, "results"), exist_ok=True)

    # 2. 先跑视频推理，再跑音频推理
    test_video()
    test_audio()
