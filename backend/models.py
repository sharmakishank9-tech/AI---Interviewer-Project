
from sqlalchemy import (
    Column,
    Integer,
    String,
    Text,
    Float,
    DateTime,
    ForeignKey,
    JSON
)

from sqlalchemy.orm import relationship
from datetime import datetime, timezone

from backend.database import Base


# Interview table
class Interview(Base):

    __tablename__ = "interviews"

    id = Column(Integer, primary_key=True, index=True)

    interview_id = Column(
        String(100),
        unique=True,
        nullable=False,
        index=True
    )

    candidate_name = Column(String(200), default="")

    company_name = Column(String(200), default="")

    job_role = Column(String(200), default="")

    interview_date = Column(String(50), default="")

    filename = Column(String(500), default="")

    language = Column(String(50), default="")

    duration = Column(Float, default=0)

    transcript = Column(Text, default="")

    total_questions = Column(Integer, default=0)

    technical_questions = Column(Integer, default=0)

    behavioral_questions = Column(Integer, default=0)

    coding_questions = Column(Integer, default=0)

    hr_questions = Column(Integer, default=0)

    feedback = Column(JSON, default=dict)

    next_steps = Column(JSON, default=list)

    status = Column(String(50), default="completed")

    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc)
    )

    questions = relationship(
        "Question",
        back_populates="interview",
        cascade="all, delete-orphan"
    )


# Extracted questions table
class Question(Base):

    __tablename__ = "questions"

    id = Column(Integer, primary_key=True, index=True)

    interview_id = Column(
        Integer,
        ForeignKey("interviews.id"),
        nullable=False,
        index=True
    )

    question = Column(Text, nullable=False)

    category = Column(String(50), default="general")

    timestamp = Column(String(50), default="")

    speaker = Column(String(100), default="unknown")

    suggested_answer = Column(Text, default="")

    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc)
    )

    interview = relationship(
        "Interview",
        back_populates="questions"
    )
