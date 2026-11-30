from pydantic import BaseModel, Field

PUBLIC_CATEGORIES = (
    "Behavioral",
    "Technical/SWE",
    "Product/PM",
    "Academic Oral Exam",
    "Sales Pitch",
    "Public Speaking",
)


class QuestionCreate(BaseModel):
    category: str = Field(..., min_length=1, max_length=100)
    prompt: str = Field(..., min_length=1)
    model_answer: str = ""
    key_concepts: list[str] = []
    org_id: int | None = None


class JobBriefGenerate(BaseModel):
    brief: str = Field(..., min_length=40, max_length=8000)
    count: int = Field(4, ge=1, le=6)
    save: bool = False


class QuestionResponse(BaseModel):
    id: int
    category: str
    prompt: str
    model_answer: str
    key_concepts: list[str]
    org_id: int | None = None
    created_by: int | None = None
    created_at: str
