# src/lambda_inference/Dockerfile

############################################
# 1. 基础镜像：AWS Lambda Python 3.10
############################################
FROM public.ecr.aws/lambda/python:3.10

############################################
# 2. 设置工作目录：/var/task（Lambda 默认）
############################################
WORKDIR /var/task

############################################
# 3. 复制入口脚本与依赖清单
############################################
COPY inference_handler.py   /var/task/
COPY requirements.txt       /var/task/

############################################
# 4. 复制图像推理相关代码及模型
############################################
COPY bird_detection         /var/task/bird_detection

############################################
# 5. 复制 BirdNET-Analyzer 包里进行推理需要的文件夹与文件
############################################
COPY birdnet_analyzer       /var/task/birdnet_analyzer

############################################
# 6. 安装 pip 依赖到 /var/task/vendor
############################################
RUN pip install --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt -t /var/task/vendor

############################################
# 7. 设置 PYTHONPATH，让 Lambda 能找到 /var/task/vendor 里的包
############################################
ENV PYTHONPATH="/var/task/vendor:${PYTHONPATH}"

############################################
# 8. 设置 Lambda Handler
############################################
ENV AWS_LAMBDA_FUNCTION_HANDLER=inference_handler.lambda_handler

# 不需要显式写 ENTRYPOINT，因为 AWS Lambda 基础镜像会自动加载 /var/runtime/bootstrap
