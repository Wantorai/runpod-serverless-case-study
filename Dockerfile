# CUDA-enabled PyTorch runtime; model weights are downloaded when the worker starts.
FROM pytorch/pytorch:2.14.1-cuda12.6-cudnn9-runtime

# Keep worker logs unbuffered and avoid writing Python bytecode into the image.
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /app

# Install application dependencies while retaining torch/torchvision from the base image.
COPY requirements.txt ./requirements.txt
RUN python -m pip install --no-cache-dir --break-system-packages -r requirements.txt

# The handler loads SDXL at worker startup, not during image build.
COPY handler.py ./handler.py

CMD ["python", "handler.py"]
