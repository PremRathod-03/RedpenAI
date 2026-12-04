# RedPen AI

RedPen AI is a Class 10 maths tutor. Upload a notebook image or PDF, confirm the transcription, then work through the first verified mistake with the tutor.

[Watch the two-student demo on Google Drive](https://drive.google.com/file/d/1-GgiVwitgzzmZvZLVdkJxUvrwqMxcdAA/view?usp=sharing) or [download the MP4](demo.mp4).

## Run locally

1. Create a Python 3.11 virtual environment and activate it.
2. Run `python -m pip install -r backend/requirements.txt`.
3. Copy `.env.example` to `.env`. Supply your own `GEMINI_API_KEY` and `GROQ_API_KEY`. Set `GEMINI_VISION_MODEL=gemini-3.5-flash-lite` if available to your account. Optionally configure `GEMINI_TUTOR_MODEL` for transient Groq outages.
4. Run `python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8765` and open [the tutor](http://127.0.0.1:8765).

## Approach

Gemini transcribes the page. The student confirms what they wrote before SymPy checks supported algebra and locates the first verified error. Unsupported work remains unverified. Numerical replay and guided repair help students explore and correct the mistake.

The default `TUTOR_ENGINE=legacy` uses the Groq API directly with GPT-OSS 20B. Set `TUTOR_ENGINE=langchain_agent` and restart to try the LangChain and LangGraph tutor, which can request deterministic transition, calculation and rational-root checks. Agent responses can still fail validation. Set `TUTOR_ENGINE=legacy` and restart to roll back. Set `EVALUATOR_MODE=true` locally to inspect provider and tool traces at `/api/sessions/{id}/evaluation`.

Credits include FastAPI, Uvicorn, SymPy, Google Gen AI SDK, LangChain, LangGraph, Pillow, pillow-heif and pypdfium2.

## Handwritten test cases

[Download the original HEIC notebook photos](handwritten-test-cases/) and upload them to RedPen AI to try the handwriting workflow.
