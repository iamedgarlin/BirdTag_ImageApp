FROM public.ecr.aws/lambda/python:3.10

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY bird_detection ./bird_detection
COPY model.pt .
COPY lambda_function.py .

CMD ["lambda_function.lambda_handler"]
