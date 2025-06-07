FROM public.ecr.aws/lambda/python:3.11

RUN yum install -y mesa-libGL && \
    yum clean all

ENV PIP_NO_CACHE_DIR=off \
    PIP_DEFAULT_TIMEOUT=120 \
    PYTHONUNBUFFERED=1

COPY requirements.txt ./
RUN pip install --no-cache-dir --default-timeout=120 -r requirements.txt

COPY lambda_function.py ./

CMD ["lambda_function.lambda_handler"]