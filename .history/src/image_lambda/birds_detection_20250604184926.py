#!/usr/bin/env python
# coding: utf-8

# requirements
# !pip install ultralytics supervision

from ultralytics import YOLO
import supervision as sv
import cv2 as cv
import numpy as np
import matplotlib.pyplot as plt
import os
import requests

def image_prediction(image_path, result_filename=None, save_dir = "/tmp/image_results", confidence=0.5, model_path="/tmp/model.pt"):
    """
    Function to display predictions of a pre-trained YOLO model on a given image.

    Parameters:
        image_path (str): Path to the image file. Can be a local path or a URL.
        result_path (str): If not None, this is the output filename.
        confidence (float): 0-1, only results over this value are saved.
        model (str): path to the model.
    """

    # Load YOLO model
    model = YOLO(model)
    class_dict = model.names

    # Load image from local path
    img = cv.imread(image_path)

    # Check if image was loaded successfully
    img = cv.imread(image_path)
    if img is None:
        print("Couldn't load the image! path:", image_path)
        return

    h, w = img.shape[:2]
    thickness = sv.calculate_optimal_line_thickness(resolution_wh=(w, h))
    text_scale = sv.calculate_optimal_text_scale(resolution_wh=(w, h))
    color_palette = sv.ColorPalette.from_matplotlib('magma', len(class_dict))

    box_annotator = sv.BoxAnnotator(thickness=thickness, color=color_palette)
    label_annotator = sv.LabelAnnotator(color=color_palette, text_scale=text_scale, 
                                        text_thickness=thickness, 
                                        text_position=sv.Position.TOP_LEFT)

    result = model(img)[0]  # 推理第一张图
    detections = sv.Detections.from_ultralytics(result)

    # 过滤置信度
    if detections.class_id is not None:
        detections = detections[(detections.confidence > confidence)]
        labels = [f"{class_dict[int(cls_id)]} {conf*100:.2f}%" for cls_id, conf in 
                  zip(detections.class_id, detections.confidence)]
        box_annotator.annotate(img, detections=detections)
        label_annotator.annotate(img, detections=detections, labels=labels)

    # 保存结果图像
    if result_filename:
        os.makedirs(save_dir, exist_ok=True)
        save_path = os.path.join(save_dir, result_filename)
        try:
            status = cv.imwrite(save_path, img)
            print(f"Saved annotated image to {save_path}, status={status}")
        except Exception as e:
            print(f"Error saving image: {e}")
    else:
        print("Result filename is None; skipping save.")

    # 返回检测结果的 dict：{species_name: count, ...}
    detected = {}
    try:
        cls_ids = result.boxes.cls.cpu().numpy().astype(int)
        confs   = result.boxes.conf.cpu().numpy()
        for cls_id, conf in zip(cls_ids, confs):
            if conf >= confidence:
                name = class_dict[int(cls_id)]
                detected[name] = detected.get(name, 0) + 1
    except:
        detected = {}
    return detected