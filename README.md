# Runpod Serverless SDXL Image Generation

## Project Overview

This repository contains a Runpod Serverless image generation worker built with Stable Diffusion XL (SDXL) Base 1.0. The worker is packaged as a Docker image for deployment to a Runpod Serverless Endpoint.

## Architecture

1. A client submits a prompt and, optionally, a seed to the Runpod Serverless Endpoint.
2. Runpod starts a worker from the configured Docker image.
3. At worker startup, the worker loads SDXL. It then uses the loaded pipeline to generate an image for each job.
4. The worker returns a JSON result containing a Base64-encoded PNG, its MIME type, and the seed used.

## Technology Stack

- Python (provided by the base image)
- PyTorch `2.14.1` and torchvision `0.29.1` (provided by the base image)
- CUDA Runtime `12.6.3` (provided by the base image)
- Diffusers `0.43.0`
- Transformers `5.17.0`
- Accelerate `1.16.0`
- Runpod SDK `2.4.0`
- Hugging Face Hub `1.33.0`
- Safetensors `0.8.0`
- Pillow `13.0.0`
- Docker base image: `pytorch/pytorch:2.14.1-cuda12.6-cudnn9-runtime`

Other pinned Python dependencies are listed in [`requirements.txt`](requirements.txt).

## Repository Structure

```text
.
├── .dockerignore
├── .gitignore
├── Dockerfile
├── README.md
├── docs/
│   └── runpod-serverless-report.pdf
├── examples/
│   ├── generated-fox.png
│   ├── request.json
│   └── response.json
├── handler.py
├── requirements.txt
└── screenshots/
    ├── Edpoint overview 2.png
    ├── Endpoint logs.png
    └── Endpoint overview 1.png
```

## Input Format

[`examples/request.json`](examples/request.json) contains the following example:

```json
{
  "input": {
    "prompt": "A small red fox sitting in a snowy pine forest at sunrise",
    "seed": 123
  }
}
```

- `prompt` is required, must be a non-empty string, and is limited to 2,000 characters.
- `seed` is optional and must be an integer from `0` through `4294967295`. Using the same seed and configuration helps reproduce a result, but identical images are not guaranteed when hardware or software environments differ. If omitted, the worker chooses a random seed.

## Output Format

The handler returns a JSON-compatible object with these fields:

```json
{
  "output": {
    "image_base64": "<Base64-encoded PNG data>",
    "mime_type": "image/png",
    "seed": 123
  }
}
```

The Runpod `/runsync` API wraps the handler result in a job response. The handler result is nested in the response's `output` field:

```json
{
  "id": "<job-id>",
  "status": "COMPLETED",
  "output": {
    "output": {
      "image_base64": "<Base64-encoded PNG data>",
      "mime_type": "image/png",
      "seed": 123
    }
  }
}
```

The complete example is available in [`examples/response.json`](examples/response.json). The handler returns the inner object containing `image_base64`, `mime_type`, and `seed`; Runpod places that handler result inside the API response's outer `output` field. The Base64 value is omitted here because it can be large. After the PowerShell request below, access it with `$response.output.output.image_base64`. The worker limits the serialized handler result to 18 MiB to leave headroom under the synchronous result payload limit.

## Generated Image

Example output for the sample prompt:

![Generated red fox in a snowy forest](examples/generated-fox.png)

## Docker Build

Build the image from the repository root:

```bash
docker build -t romansidorenko/runpod-sdxl-worker:latest .
```

After authenticating to Docker Hub, publish it with:

```bash
docker push romansidorenko/runpod-sdxl-worker:latest
```

The image includes a CUDA-enabled PyTorch runtime. GPU inference requires a CUDA-capable host with GPU access; a local Docker container without an available GPU cannot perform GPU inference.

## Runpod Deployment

The endpoint deployment is configured with:

| Setting | Value |
| --- | --- |
| Endpoint ID | `fd5ghxhk0grfgn` |
| Docker image | `romansidorenko/runpod-sdxl-worker:latest` |
| GPU | RTX A5000 24 GB |
| Max workers | 1 |
| Idle timeout | 5 seconds |
| Initialization timeout | 900 seconds |
| Execution timeout | 600 seconds |

## Test Request

Set `RUNPOD_API_KEY` in the current PowerShell session, then submit the example request to `/runsync`:

```powershell
$endpointId = "fd5ghxhk0grfgn"
$uri = "https://api.runpod.ai/v2/$endpointId/runsync"
$headers = @{ Authorization = "Bearer $env:RUNPOD_API_KEY" }
$body = Get-Content -Raw "examples/request.json"

$response = Invoke-RestMethod -Method Post -Uri $uri -Headers $headers `
    -ContentType "application/json" -Body $body

$response
```

The API key is intentionally not included in this repository. If `$env:RUNPOD_API_KEY` is unset, configure it in the session before running the request.

## Model Loading and Performance

On the reported RTX A5000 24 GB deployment, the confirmed measurements were:

- Model loading: **12.5 seconds**
- Image generation: **15.7 seconds**
- Inference precision: **FP16**

These are observed timings for the reported setup, not a load-test result or a performance guarantee.

## Limitations and Notes

- Model weights are downloaded when a worker starts if they are not already cached in its environment.
- The SDXL Base 1.0 model is public, so `HF_TOKEN` is optional. Hugging Face authentication can help avoid anonymous rate limits. Do not put a token in this README or in the Dockerfile.
- GPU inference requires a CUDA-capable environment with GPU access. Although the handler selects CPU when CUDA is unavailable, the reported deployment timings are for GPU inference.
- The project has been tested with one successful image generation request. Load testing has not been performed, and this project is not presented as production-ready.

## Documentation

- [Technical case study report](docs/runpod-serverless-report.pdf)

## Project Resources

- [GitHub repository](https://github.com/Wantorai/runpod-serverless-case-study)
- [Docker Hub image](https://hub.docker.com/r/romansidorenko/runpod-sdxl-worker)
