FROM public.ecr.aws/lambda/python:3.10

WORKDIR /var/task

RUN yum install -y wget && \
    wget https://johnvansickle.com/ffmpeg/releases/ffmpeg-release-amd64-static.tar.xz && \
    tar xf ffmpeg-release-amd64-static.tar.xz && \
    mv ffmpeg-*-amd64-static/ffmpeg /usr/local/bin/ && \
    mv ffmpeg-*-amd64-static/ffprobe /usr/local/bin/ && \
    rm -rf ffmpeg-* && \
    yum clean all

RUN yum install -y libsndfile && yum clean all

COPY requirements.txt ./
RUN pip install --no-cache-dir \
    torch==2.2.1+cpu \
    torchvision==0.17.1+cpu \
    --extra-index-url https://download.pytorch.org/whl/cpu

RUN pip install --no-cache-dir -r requirements.txt

COPY birdnet_analyzer/ ./birdnet_analyzer/
COPY model.pt ./
COPY lambda_function.py ./

CMD ["lambda_function.lambda_handler"]