
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pathlib import Path
from uuid import uuid4
from threading import Lock
import shutil
import traceback


from backend.audio_extractor import extract_audio
from backend.transcription import transcribe_audio
from backend.question_extractor import extract_questions
from backend.database import init_db
from backend.interview_service import (
    save_interview,
    get_interviews,
    get_interview,
    delete_interview,
    get_dashboard_statistics
)


# Initialize FastAPI
app = FastAPI(
    title="AI Interview Analyzer",
    version="1.0.0"
)
# Initialize SQLite database
init_db()


# Allow frontend communication
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://127.0.0.1:5500",
        "http://localhost:5500"
    ],
    allow_methods=["*"],
    allow_headers=["*"]
)


# Define project directory
BASE_DIR = Path(__file__).resolve().parent.parent

UPLOAD_DIR = BASE_DIR / "uploads"

UPLOAD_DIR.mkdir(parents=True, exist_ok=True)


# Supported file formats
ALLOWED_EXTENSIONS = {
    ".mp4",
    ".mov",
    ".avi",
    ".mkv",
    ".webm",
    ".mp3",
    ".wav",
    ".m4a"
}


# Allow only one analysis at a time
analysis_lock = Lock()


# Home endpoint
@app.get("/")
def home():

    return {
        "message": "AI Interview Analyzer Backend",
        "status": "running"
    }


# Health check endpoint
@app.get("/health")
def health():

    return {
        "status": "healthy"
    }


# Interview analysis endpoint
@app.post("/analyze")
def analyze_interview(
    file: UploadFile = File(...),
    candidate_name: str = Form(""),
    company_name: str = Form(""),
    job_role: str = Form(""),
    interview_date: str = Form(""),
    whisper_model: str = Form("small"),
    language_model: str = Form("qwen2.5:3b")
):

    filename = file.filename or ""

    extension = Path(filename).suffix.lower()

    # Validate file extension
    if extension not in ALLOWED_EXTENSIONS:

        file.file.close()

        raise HTTPException(
            status_code=400,
            detail="Unsupported file format"
        )

    # Validate Whisper model
    if whisper_model not in {
        "tiny", "base", "small", "medium"
    }:

        file.file.close()

        raise HTTPException(
            status_code=400,
            detail="Unsupported Whisper model"
        )

    # Prevent simultaneous analysis
    if not analysis_lock.acquire(blocking=False):

        file.file.close()

        raise HTTPException(
            status_code=409,
            detail="Another interview is being analyzed."
        )

    file_id = str(uuid4())

    video_path = UPLOAD_DIR / f"{file_id}{extension}"

    try:

        print("\nStarting interview analysis")
        print(f"Candidate: {candidate_name}")
        print(f"Company: {company_name}")
        print(f"Role: {job_role}")

        # Save uploaded interview file
        with open(video_path, "wb") as buffer:

            shutil.copyfileobj(
                file.file,
                buffer
            )

        print("Video saved successfully.")

        # Step 1: Extract audio
        audio_path = extract_audio(
            video_path,
            file_id
        )

        # Step 2: Generate transcript
        transcription = transcribe_audio(
            audio_path,
            file_id,
            whisper_model
        )

        # Step 3: Extract interview questions
        questions = extract_questions(
            transcription["transcript"],
            language_model
        )

        # Calculate technical questions
        technical_count = sum(
            q["category"] == "technical"
            for q in questions
        )

        # Calculate behavioral questions
        behavioral_count = sum(
            q["category"] == "behavioral"
            for q in questions
        )

        print("Interview analysis completed.")

        # Return results to frontend
        return {
            "status": "success",
            "message": "Interview analyzed successfully",
            "interview_id": file_id,
            "candidate_name": candidate_name,
            "company_name": company_name,
            "job_role": job_role,
            "interview_date": interview_date,
            "filename": filename,
            "language": transcription["language"],
            "duration": transcription["duration"],
            "transcript": transcription["transcript"],
            "questions": questions,
            "statistics": {
                "total_questions": len(questions),
                "technical_questions": technical_count,
                "behavioral_questions": behavioral_count
            }
        }

    except Exception as error:

        traceback.print_exc()

        raise HTTPException(
            status_code=500,
            detail=str(error)
        )

    finally:

        file.file.close()

        analysis_lock.release()


# Retrieve interview history
@app.get("/interviews")
def interview_history(search: str = ""):
    return {
        "interviews": get_interviews(search)
    }


# Retrieve individual interview
@app.get("/interviews/{interview_id}")
def interview_details(interview_id: str):

    interview = get_interview(interview_id)

    if not interview:
        raise HTTPException(
            status_code=404,
            detail="Interview not found"
        )

    return interview


# Delete interview
@app.delete("/interviews/{interview_id}")
def remove_interview(interview_id: str):

    deleted = delete_interview(interview_id)

    if not deleted:
        raise HTTPException(
            status_code=404,
            detail="Interview not found"
        )

    return {
        "status": "success",
        "message": "Interview deleted successfully"
    }


# Dashboard statistics
@app.get("/statistics")
def dashboard_statistics():
    return get_dashboard_statistics()
