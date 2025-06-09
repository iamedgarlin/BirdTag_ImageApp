import os
import cv2 as cv
from ultralytics import YOLO

def load_model_locally():
    """
    Load the model from src/bird_detection/model.pt in the project root directory
    """
    # The current script is located in …\local_test\lambda_test.py, back to the project root
    project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    model_path = os.path.join(project_root, "src", "bird_detection", "model.pt")

    if not os.path.exists(model_path):
        raise FileNotFoundError(f"Model not found at {model_path}")

    print(f"Loading YOLO model from {model_path} ...")
    model = YOLO(model_path)  # Here only ultralytics
    print("Model loaded successfully.")
    return model

def extract_bird_counts_from_image_local(model, img_path, conf_thresh=0.5):
    """
    Use ultralytics to do inference on local images and count the number of occurrences of each category (bird species).
    No longer rely on supervision, get the class_id list directly from result.boxes.cls.
    """
    print(f"Reading image from {img_path} ...")
    img = cv.imread(img_path)
    if img is None:
        raise RuntimeError(f"Failed to read image at {img_path}")

    # Reasoning
    result = model(img)[0]  # Returns an ultralytics Results object
    # result.boxes.cls is a torch.Tensor, which stores the class_id corresponding to each detection box
    # result.boxes.conf is a torch.Tensor, which stores the confidence of each box
    cls_ids = result.boxes.cls.cpu().numpy()       # numpy array of shape (num_detections,)
    confs  = result.boxes.conf.cpu().numpy()       # numpy array of shape (num_detections,)
    names  = model.names                            # Category dictionary: {0: 'crow', 1: 'sparrow', ...}

    counts = {}
    for cid, conf in zip(cls_ids, confs):
        if conf < conf_thresh:
            continue
        bird = names.get(int(cid), str(cid))
        counts[bird] = counts.get(bird, 0) + 1

    return counts

def main():
    # 1. Loading the model
    model = load_model_locally()

    # 2. Specify the test image path
    project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    img_path = os.path.join(project_root, "src", "bird_detection", "test_images", "crows_1.jpg")

    if not os.path.exists(img_path):
        raise FileNotFoundError(f"Test image not found at {img_path}")

    # 3. Reasoning and outputting results
    tag_counts = extract_bird_counts_from_image_local(model, img_path, conf_thresh=0.5)
    print(f"Detected tags in {img_path}: {tag_counts}")

if __name__ == "__main__":
    main()
