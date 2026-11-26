"""Runpod Serverless worker for Stable Diffusion XL Base 1.0."""

import base64
import json
import logging
import random
import threading
import time
from io import BytesIO

import runpod
import torch
from diffusers import StableDiffusionXLPipeline


logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("sdxl-worker")

MODEL_ID = "stabilityai/stable-diffusion-xl-base-1.0"
MAX_PROMPT_LENGTH = 2_000
# Leave headroom under Runpod's 20 MB synchronous result payload limit.
MAX_RESPONSE_BYTES = 18 * 1024 * 1024

DEVICE = "cuda" if torch.cuda.is_available() else "cpu"
DTYPE = torch.float16 if DEVICE == "cuda" else torch.float32
_inference_lock = threading.Lock()


def load_pipeline() -> StableDiffusionXLPipeline:
    """Load the model once when this worker process starts."""
    logger.info("Loading model %s on %s (%s)", MODEL_ID, DEVICE, DTYPE)
    started_at = time.monotonic()

    try:
        options = {"torch_dtype": DTYPE, "use_safetensors": True}
        if DEVICE == "cuda":
            options["variant"] = "fp16"

        pipeline = StableDiffusionXLPipeline.from_pretrained(MODEL_ID, **options)
        pipeline.to(DEVICE)
        logger.info("Model loaded in %.1f seconds", time.monotonic() - started_at)
        return pipeline
    except Exception:
        logger.exception("Model initialization failed")
        raise


# Module-level initialization means model weights are reused by jobs handled by
# this worker process instead of being downloaded and loaded for every request.
PIPELINE = load_pipeline()


def _error(message: str) -> dict:
    return {"error": message}


def handler(job: dict) -> dict:
    """Validate one Runpod job, generate one image, and return JSON-safe data."""
    if not isinstance(job, dict):
        return _error("Incorrect task: a JSON object was expected.")

    job_input = job.get("input")
    if not isinstance(job_input, dict):
        return _error("Invalid input: a JSON object was expected.")

    prompt = job_input.get("prompt")
    if not isinstance(prompt, str) or not prompt.strip():
        return _error("The prompt field is required and must be a non-empty string.")
    prompt = prompt.strip()
    if len(prompt) > MAX_PROMPT_LENGTH:
        return _error(f"The prompt is too long: maximum {MAX_PROMPT_LENGTH} symbols.")

    seed = job_input.get("seed")
    if seed is not None and (isinstance(seed, bool) or not isinstance(seed, int)):
        return _error("The seed field must be an integer.")
    if seed is not None and not 0 <= seed <= 2**32 - 1:
        return _error("The seed field must be in the range from 0 to 4294967295.")
    if seed is None:
        seed = random.SystemRandom().randint(0, 2**32 - 1)

    generator = torch.Generator(device=DEVICE).manual_seed(seed)
    logger.info("Starting image generation on %s", DEVICE)
    started_at = time.monotonic()

    try:
        # A lock prevents simultaneous jobs from mutating the shared pipeline state.
        with _inference_lock, torch.inference_mode():
            image = PIPELINE(prompt=prompt, generator=generator).images[0]

        image_buffer = BytesIO()
        image.save(image_buffer, format="PNG", optimize=True)
        image_base64 = base64.b64encode(image_buffer.getvalue()).decode("ascii")

        result = {
            "output": {
                "image_base64": image_base64,
                "mime_type": "image/png",
                "seed": seed,
            }
        }
        response_bytes = json.dumps(
            result, ensure_ascii=False, separators=(",", ":")
        ).encode("utf-8")

        if len(response_bytes) > MAX_RESPONSE_BYTES:
            logger.warning("Generated image exceeds the inline response size budget")
            return _error(
                "The image exceeds the response limit. For such results, you will need "
                "uploading to the object storage and returning the URL."
            )

        logger.info("Image generated in %.1f seconds", time.monotonic() - started_at)
        return result
    except Exception:
        # Do not include the prompt or request contents in the log message.
        logger.exception("Image generation failed")
        return _error("The image could not be generated. Check the worker logs.")


if __name__ == "__main__":
    runpod.serverless.start({"handler": handler})
