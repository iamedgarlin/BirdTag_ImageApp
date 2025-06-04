FROM public.ecr.aws/lambda/python:3.10
WORKDIR /var/task

RUN yum install -y ffmpeg libsndfile && yum clean all

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY birdnet_analyzer/ ./birdnet_analyzer/
COPY model.pt ./model.pt
COPY lambda_function.py ./lambda_function.py

CMD ["lambda_function.lambda_handler"]
