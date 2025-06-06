import os
import cv2 as cv
from ultralytics import YOLO

def load_model_locally():
    """
    从项目根目录的 src/bird_detection/model.pt 加载模型
    """
    # 当前脚本位于 …\local_test\lambda_test.py，回到项目根
    project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    model_path = os.path.join(project_root, "src", "bird_detection", "model.pt")

    if not os.path.exists(model_path):
        raise FileNotFoundError(f"Model not found at {model_path}")

    print(f"Loading YOLO model from {model_path} ...")
    model = YOLO(model_path)  # 这里只用 ultralytics
    print("Model loaded successfully.")
    return model

def extract_bird_counts_from_image_local(model, img_path, conf_thresh=0.5):
    """
    使用 ultralytics 对本地图片做推理，统计每个类别（鸟种）出现的次数。
    不再依赖 supervision，直接从 result.boxes.cls 拿 class_id 列表。
    """
    print(f"Reading image from {img_path} ...")
    img = cv.imread(img_path)
    if img is None:
        raise RuntimeError(f"Failed to read image at {img_path}")

    # 推理
    result = model(img)[0]  # 返回一个 ultralytics 的 Results 对象
    # result.boxes.cls 是一个 torch.Tensor，保存每个检测框对应的 class_id
    # result.boxes.conf 是一个 torch.Tensor，保存每个框的置信度
    cls_ids = result.boxes.cls.cpu().numpy()       # numpy array of shape (num_detections,)
    confs  = result.boxes.conf.cpu().numpy()       # numpy array of shape (num_detections,)
    names  = model.names                            # 类别字典：{0: 'crow', 1: 'sparrow', ...}

    counts = {}
    for cid, conf in zip(cls_ids, confs):
        if conf < conf_thresh:
            continue
        bird = names.get(int(cid), str(cid))
        counts[bird] = counts.get(bird, 0) + 1

    return counts

def main():
    # 1. 加载模型
    model = load_model_locally()

    # 2. 指定测试图片路径
    project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    img_path = os.path.join(project_root, "src", "bird_detection", "test_images", "crows_1.jpg")

    if not os.path.exists(img_path):
        raise FileNotFoundError(f"Test image not found at {img_path}")

    # 3. 推理并输出结果
    tag_counts = extract_bird_counts_from_image_local(model, img_path, conf_thresh=0.5)
    print(f"Detected tags in {img_path}: {tag_counts}")

if __name__ == "__main__":
    main()
