
from backend.database import SessionLocal
from backend.models import Interview, Question
from sqlalchemy import or_, func


# Convert interview record into dictionary
def serialize_interview(interview):

    return {
        "id": interview.id,
        "interview_id": interview.interview_id,
        "candidate_name": interview.candidate_name,
        "company_name": interview.company_name,
        "job_role": interview.job_role,
        "interview_date": interview.interview_date,
        "filename": interview.filename,
        "language": interview.language,
        "duration": interview.duration,
        "transcript": interview.transcript,
        "total_questions": interview.total_questions,
        "technical_questions": interview.technical_questions,
        "behavioral_questions": interview.behavioral_questions,
        "coding_questions": interview.coding_questions,
        "hr_questions": interview.hr_questions,
        "feedback": interview.feedback,
        "next_steps": interview.next_steps,
        "status": interview.status,
        "created_at": interview.created_at.isoformat(),
        "questions": [
            {
                "id": q.id,
                "question": q.question,
                "category": q.category,
                "timestamp": q.timestamp,
                "speaker": q.speaker,
                "suggested_answer": q.suggested_answer
            }
            for q in interview.questions
        ]
    }


# Save completed interview analysis
def save_interview(data):

    db = SessionLocal()

    try:

        existing = db.query(Interview).filter(
            Interview.interview_id == data["interview_id"]
        ).first()

        if existing:
            return serialize_interview(existing)

        questions = data.get("questions", [])

        interview = Interview(
            interview_id=data["interview_id"],
            candidate_name=data.get("candidate_name", ""),
            company_name=data.get("company_name", ""),
            job_role=data.get("job_role", ""),
            interview_date=data.get("interview_date", ""),
            filename=data.get("filename", ""),
            language=data.get("language", ""),
            duration=data.get("duration", 0),
            transcript=data.get("transcript", ""),
            total_questions=len(questions),

            technical_questions=sum(
                q.get("category") == "technical"
                for q in questions
            ),

            behavioral_questions=sum(
                q.get("category") == "behavioral"
                for q in questions
            ),

            coding_questions=sum(
                q.get("category") == "coding"
                for q in questions
            ),

            hr_questions=sum(
                q.get("category") == "hr"
                for q in questions
            ),

            feedback=data.get("feedback", {}),
            next_steps=data.get("next_steps", []),
            status="completed"
        )

        db.add(interview)

        db.flush()

        # Save all extracted questions
        for item in questions:

            question = Question(
                interview_id=interview.id,
                question=item.get("question", ""),
                category=item.get("category", "general"),
                timestamp=item.get("timestamp", ""),
                speaker=item.get("speaker", "unknown"),
                suggested_answer=item.get(
                    "suggested_answer", ""
                )
            )

            db.add(question)

        db.commit()

        db.refresh(interview)

        print("Interview saved to database successfully.")

        return serialize_interview(interview)

    except Exception:

        db.rollback()

        raise

    finally:

        db.close()


# Retrieve interview history
def get_interviews(search=""):

    db = SessionLocal()

    try:

        query = db.query(Interview)

        if search:

            keyword = f"%{search}%"

            query = query.filter(
                or_(
                    Interview.candidate_name.ilike(keyword),
                    Interview.company_name.ilike(keyword),
                    Interview.job_role.ilike(keyword)
                )
            )

        interviews = query.order_by(
            Interview.created_at.desc()
        ).all()

        return [
            serialize_interview(interview)
            for interview in interviews
        ]

    finally:

        db.close()


# Retrieve a single interview
def get_interview(interview_id):

    db = SessionLocal()

    try:

        interview = db.query(Interview).filter(
            Interview.interview_id == interview_id
        ).first()

        if not interview:
            return None

        return serialize_interview(interview)

    finally:

        db.close()


# Delete interview and associated questions
def delete_interview(interview_id):

    db = SessionLocal()

    try:

        interview = db.query(Interview).filter(
            Interview.interview_id == interview_id
        ).first()

        if not interview:
            return False

        db.delete(interview)

        db.commit()

        return True

    except Exception:

        db.rollback()

        raise

    finally:

        db.close()


# Calculate cumulative dashboard statistics
def get_dashboard_statistics():

    db = SessionLocal()

    try:

        return {
            "total_interviews":
                db.query(Interview).count(),

            "total_questions":
                db.query(Question).count(),

            "technical_questions":
                db.query(Question).filter(
                    Question.category == "technical"
                ).count(),

            "behavioral_questions":
                db.query(Question).filter(
                    Question.category == "behavioral"
                ).count(),

            "coding_questions":
                db.query(Question).filter(
                    Question.category == "coding"
                ).count(),

            "hr_questions":
                db.query(Question).filter(
                    Question.category == "hr"
                ).count(),

            "total_duration":
                db.query(
                    func.sum(Interview.duration)
                ).scalar() or 0
        }

    finally:

        db.close()
