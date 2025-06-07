import os
import sys
import cv2
from ultralytics import YOLO

# Add the project's src directory to the Python module search path
HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(HERE, os.pardir))
SRC = os.path.join(PROJECT_ROOT, "src")
sys.path.insert(0, SRC)

# Video reasoning: only count the total number of times each bird appears, and do not save the framed video
def test_video_only_labels():
    """
    1. Read src/bird_detection/test_videos/crows.mp4
    2. Use the YOLO model to infer each frame and accumulate the number of occurrences of each bird
    3. Finally, print something like {'crow': 12, 'pigeon': 37, ...} in the console
    """
    print("\n=== Start local test: output only label statistics (test_video_only_labels) ===")

    # Example video path
    video_path = os.path.join(SRC, "bird_detection", "test_videos", "crows.mp4")
    if not os.path.exists(video_path):
        print(f"ERROR: The sample video file does not exist: {video_path}")
        return

    # YOLO model file path
    model_path = os.path.join(SRC, "bird_detection", "model.pt")
    if not os.path.exists(model_path):
        print(f"ERROR: YOLO The model file does not exist: {model_path}")
        return

    # Load the YOLO model (only once)
    print(f"Loading YOLO model from: {model_path}")
    model = YOLO(model_path)
    names = model.names  # Category name mapping {cid: 'crow', ...}

    # Open the video file
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        print(f"ERROR: 无法打开视频：{video_path}")
        return

    # The dictionary is used to accumulate the number of occurrences of each bird
    total_counts = {}

    frame_index = 0
    while True:
        ret, frame = cap.read()
        if not ret:
            break
        frame_index += 1

        # Reasoning: model(frame) returns a list, we take the 0th result
        result = model(frame)[0]
        # result.boxes.cls, result.boxes.conf
        cls_ids = result.boxes.cls.cpu().numpy()   # ndarray of shape (N,)
        confs   = result.boxes.conf.cpu().numpy()  # ndarray of shape (N,)

        # Iterate over each detected box
        for cid, conf in zip(cls_ids, confs):
            if conf < 0.5:  # Adjustable confidence threshold
                continue
            bird_name = names[int(cid)]
            total_counts[bird_name] = total_counts.get(bird_name, 0) + 1

        # If you want to see the per-frame labels in the console, uncomment the following two lines:
        # per_frame = {}
        # print(f"Frame {frame_index:04d} detected:", {names[int(cid)]: int((confs[i]*100)) for i, cid in enumerate(cls_ids) if confs[i] >= 0.5})

    cap.release()

    # Print the label statistics of the entire video
    if total_counts:
        print(f"\nVideo inference is completed and processed together {frame_index} frame.")
        print("Total tags detected: ", total_counts)
    else:
        print("\nVideo inference completes, but no labels are detected.")
    print("=== This local video test is over ===\n")


if __name__ == "__main__":
    test_video_only_labels()
