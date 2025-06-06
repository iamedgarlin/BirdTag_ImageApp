# 文件路径：E:\monashProgram\fit5225\ass3\A3\pixtag-aws-imageapp-group1\local_test_video\lambda_test.py

import os
import sys
import cv2
from ultralytics import YOLO

# ─── 将项目的 src 目录加入 Python 模块搜索路径 ───────────────────────────────────
HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(HERE, os.pardir))
SRC = os.path.join(PROJECT_ROOT, "src")
sys.path.insert(0, SRC)

# ─── 视频推理：只统计每种鸟出现的总次数，不保存带框视频 ─────────────────────────────
def test_video_only_labels():
    """
    1. 读取 src/bird_detection/test_videos/crows.mp4
    2. 对每一帧用 YOLO 模型推理，累加每种鸟的出现次数
    3. 最终在控制台打印出类似：{'crow': 12, 'pigeon': 37, ...}
    """
    print("\n=== 开始本地测试：只输出标签统计 (test_video_only_labels) ===")

    # 示例视频路径
    video_path = os.path.join(SRC, "bird_detection", "test_videos", "crows.mp4")
    if not os.path.exists(video_path):
        print(f"ERROR: 示例视频文件不存在：{video_path}")
        return

    # YOLO 模型文件路径
    model_path = os.path.join(SRC, "bird_detection", "model.pt")
    if not os.path.exists(model_path):
        print(f"ERROR: YOLO 模型文件不存在：{model_path}")
        return

    # 加载 YOLO 模型（只加载一次）
    print(f"Loading YOLO model from: {model_path}")
    model = YOLO(model_path)
    names = model.names  # 类别名称映射 {cid: 'crow', ...}

    # 打开视频文件
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        print(f"ERROR: 无法打开视频：{video_path}")
        return

    # 字典用于累加每种鸟的出现次数
    total_counts = {}

    frame_index = 0
    while True:
        ret, frame = cap.read()
        if not ret:
            break
        frame_index += 1

        # 推理：model(frame) 返回一个列表，我们取第 0 个结果
        result = model(frame)[0]
        # result.boxes.cls, result.boxes.conf
        cls_ids = result.boxes.cls.cpu().numpy()   # ndarray of shape (N,)
        confs   = result.boxes.conf.cpu().numpy()  # ndarray of shape (N,)

        # 遍历每个检测到的框
        for cid, conf in zip(cls_ids, confs):
            if conf < 0.5:  # 置信度阈值可调
                continue
            bird_name = names[int(cid)]
            total_counts[bird_name] = total_counts.get(bird_name, 0) + 1

        # 如果你想在控制台看每帧标签，可以取消下面两行注释：
        # per_frame = {}
        # print(f"帧 {frame_index:04d} 检测到：", {names[int(cid)]: int((confs[i]*100)) for i, cid in enumerate(cls_ids) if confs[i] >= 0.5})

    cap.release()

    # 打印整段视频的标签统计结果
    if total_counts:
        print(f"\n视频推理完成，共处理 {frame_index} 帧。")
        print("✅ 检测到的总标签统计：", total_counts)
    else:
        print("\n视频推理完成，但未检测到任何标签。")
    print("=== 本次本地视频测试结束 ===\n")


if __name__ == "__main__":
    test_video_only_labels()
