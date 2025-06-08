FROM public.ecr.aws/lambda/python:3.11

RUN yum install -y \
    mesa-libGL \
    ffmpeg \
  && yum clean all

COPY src/audio_lambda/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY src/BirdNET_Analyzer /tmp/BirdNET_Analyzer
RUN pip install --no-cache-dir /tmp/BirdNET_Analyzer

RUN python3 - <<'EOF'
import birdnet_analyzer.utils as u; u.ensure_model_exists()
EOF

COPY src/audio_lambda/lambda_function.py ${LAMBDA_TASK_ROOT}

CMD [ "lambda_function.lambda_handler" ]

