# lambda_inference/Dockerfile

############################################
# 1. 基础镜像：AWS Lambda Python 3.10 环境
############################################
FROM public.ecr.aws/lambda/python:3.10

############################################
# 2. 设置工作目录为 Lambda 任务根目录
############################################
WORKDIR /var/task

############################################
# 3. 复制 Lambda 入口脚本、模型、BirdNET-Analyzer 代码、以及依赖清单
############################################
COPY inference_handler.py   /var/task/
COPY requirements.txt       /var/task/
COPY bird_detection         /var/task/bird_detection
COPY birdnet_analyzer       /var/task/birdnet_analyzer

############################################
# 4. 安装 Python runtime 依赖到 /var/task/vendor
#    pip install -r requirements.txt -t vendor/
############################################
RUN pip install --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt -t /var/task/vendor

############################################
# 5. 设置 PYTHONPATH，让 Lambda 在运行时能找到 vendor 里安装的包
############################################
ENV PYTHONPATH="/var/task/vendor:${PYTHONPATH}"

############################################
# 6. 设置 Lambda handler
############################################
ENV AWS_LAMBDA_FUNCTION_HANDLER=inference_handler.lambda_handler
