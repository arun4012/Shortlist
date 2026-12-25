from pathlib import Path
from typing import List, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.schemas.analyzer import (
    AnalysisResultRead,
    AnalysisResultSummary,
    DocumentRead,
    InterviewAnswerRead,
    InterviewEvaluateRequest,
    InterviewQuestionsRequest,
    InterviewSessionRead,
    InterviewSessionSummary,
    KnowledgeQueryRequest,
    KnowledgeQueryResponse,
    ResumeMatchRequest,
    ResumeRead,
)
from app.schemas.evals import RelevanceScoreResult
from app.services.analyzer_service import AnalyzerService
from app.services.document_parser import DocumentParsingError
from app.services.file_storage import FileStorageError, LocalFileStorage
from app.services.jd_analyzer import AnalyzerInputError
from app.services.llm_provider import (
    LLMConfigurationError,
    LLMProvider,
    LLMProviderError,
    build_llm_provider,
)
from app.services.rag_store import VectorStore, build_vector_store

router = APIRouter(prefix="/analyzer", tags=["analyzer"])


def get_file_storage(settings: Settings = Depends(get_settings)) -> LocalFileStorage:
    return LocalFileStorage(
        base_dir=Path(settings.upload_dir),
        max_size_mb=settings.max_upload_size_mb,
    )


def get_llm_provider(settings: Settings = Depends(get_settings)) -> LLMProvider:
    try:
        return build_llm_provider(settings)
    except LLMConfigurationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc


def get_vector_store(settings: Settings = Depends(get_settings)) -> VectorStore:
    return build_vector_store(settings)


def get_analyzer_service(
    db: Session = Depends(get_db),
    storage: LocalFileStorage = Depends(get_file_storage),
    vector_store: VectorStore = Depends(get_vector_store),
) -> AnalyzerService:
    return AnalyzerService(db, storage, vector_store=vector_store)


async def _read_upload_bounded(upload: UploadFile, max_size_bytes: int) -> bytes:
    """Read uploaded bytes up to max_size_bytes + 1 to avoid buffering unbounded payloads."""
    chunks: List[bytes] = []
    total = 0
    chunk_size = 64 * 1024
    while True:
        chunk = await upload.read(chunk_size)
        if not chunk:
            break
        total += len(chunk)
        if total > max_size_bytes:
            max_mb = max_size_bytes // (1024 * 1024)
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail=f"File exceeds maximum allowed size of {max_mb} MB.",
            )
        chunks.append(chunk)
    return b"".join(chunks)


def _map_upload_error(exc: Exception) -> HTTPException:
    message = str(exc)
    if "maximum allowed size" in message:
        return HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=message,
        )
    return HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail=message,
    )


@router.post(
    "/resumes/upload",
    response_model=ResumeRead,
    status_code=status.HTTP_201_CREATED,
)
async def upload_resume(
    file: UploadFile = File(...),
    service: AnalyzerService = Depends(get_analyzer_service),
    storage: LocalFileStorage = Depends(get_file_storage),
) -> ResumeRead:
    content = await _read_upload_bounded(file, storage.max_size_bytes)
    try:
        return service.upload_resume(filename=file.filename or "", content=content)
    except (FileStorageError, DocumentParsingError) as exc:
        raise _map_upload_error(exc) from exc


@router.get("/resumes", response_model=List[ResumeRead])
def list_resumes(
    service: AnalyzerService = Depends(get_analyzer_service),
) -> List[ResumeRead]:
    return service.list_resumes()


@router.delete(
    "/resumes/{resume_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
def delete_resume(
    resume_id: int,
    service: AnalyzerService = Depends(get_analyzer_service),
) -> Response:
    if not service.delete_resume(resume_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Resume not found",
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/documents/upload",
    response_model=DocumentRead,
    status_code=status.HTTP_201_CREATED,
)
async def upload_document(
    file: UploadFile = File(...),
    service: AnalyzerService = Depends(get_analyzer_service),
    storage: LocalFileStorage = Depends(get_file_storage),
) -> DocumentRead:
    content = await _read_upload_bounded(file, storage.max_size_bytes)
    try:
        return service.upload_document(filename=file.filename or "", content=content)
    except (FileStorageError, DocumentParsingError) as exc:
        raise _map_upload_error(exc) from exc


@router.get("/documents", response_model=List[DocumentRead])
def list_documents(
    service: AnalyzerService = Depends(get_analyzer_service),
) -> List[DocumentRead]:
    return service.list_documents()


@router.delete(
    "/documents/{document_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
def delete_document(
    document_id: int,
    service: AnalyzerService = Depends(get_analyzer_service),
) -> Response:
    if not service.delete_document(document_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found",
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/relevance-score", response_model=RelevanceScoreResult)
def score_resume_relevance(
    payload: ResumeMatchRequest,
    service: AnalyzerService = Depends(get_analyzer_service),
) -> RelevanceScoreResult:
    try:
        return service.score_relevance(
            resume_id=payload.resume_id,
            job_application_id=payload.job_application_id,
            pasted_job_description=payload.job_description,
        )
    except AnalyzerInputError as exc:
        message = str(exc)
        status_code = (
            status.HTTP_404_NOT_FOUND if "not found" in message.lower() else status.HTTP_400_BAD_REQUEST
        )
        raise HTTPException(status_code=status_code, detail=message) from exc


@router.post(
    "/resume-match",
    response_model=AnalysisResultRead,
    status_code=status.HTTP_201_CREATED,
)
def run_resume_match(
    payload: ResumeMatchRequest,
    service: AnalyzerService = Depends(get_analyzer_service),
    llm_provider: LLMProvider = Depends(get_llm_provider),
) -> AnalysisResultRead:
    try:
        return service.run_resume_match(
            resume_id=payload.resume_id,
            job_application_id=payload.job_application_id,
            pasted_job_description=payload.job_description,
            llm_provider=llm_provider,
        )
    except AnalyzerInputError as exc:
        message = str(exc)
        status_code = (
            status.HTTP_404_NOT_FOUND if "not found" in message.lower() else status.HTTP_400_BAD_REQUEST
        )
        raise HTTPException(status_code=status_code, detail=message) from exc
    except LLMConfigurationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except LLMProviderError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc


@router.get("/results", response_model=List[AnalysisResultSummary])
def list_analysis_results(
    analysis_type: Optional[str] = Query(default=None, max_length=64),
    job_application_id: Optional[int] = Query(default=None, gt=0),
    service: AnalyzerService = Depends(get_analyzer_service),
) -> List[AnalysisResultSummary]:
    return service.list_analysis_results(
        analysis_type=analysis_type,
        job_application_id=job_application_id,
    )


@router.get("/results/{result_id}", response_model=AnalysisResultRead)
def get_analysis_result(
    result_id: int,
    service: AnalyzerService = Depends(get_analyzer_service),
) -> AnalysisResultRead:
    result = service.get_analysis_result(result_id)
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Analysis result not found",
        )
    return result


@router.post(
    "/interview/questions",
    response_model=InterviewSessionRead,
    status_code=status.HTTP_201_CREATED,
)
def generate_interview_questions(
    payload: InterviewQuestionsRequest,
    service: AnalyzerService = Depends(get_analyzer_service),
    llm_provider: LLMProvider = Depends(get_llm_provider),
) -> InterviewSessionRead:
    try:
        return service.generate_interview_questions(
            payload=payload,
            llm_provider=llm_provider,
        )
    except AnalyzerInputError as exc:
        message = str(exc)
        status_code = (
            status.HTTP_404_NOT_FOUND if "not found" in message.lower() else status.HTTP_400_BAD_REQUEST
        )
        raise HTTPException(status_code=status_code, detail=message) from exc
    except LLMConfigurationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except LLMProviderError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc


@router.post(
    "/interview/evaluate",
    response_model=InterviewAnswerRead,
    status_code=status.HTTP_201_CREATED,
)
def evaluate_interview_answer(
    payload: InterviewEvaluateRequest,
    service: AnalyzerService = Depends(get_analyzer_service),
    llm_provider: LLMProvider = Depends(get_llm_provider),
) -> InterviewAnswerRead:
    try:
        return service.evaluate_interview_answer(
            question_id=payload.question_id,
            answer=payload.answer,
            llm_provider=llm_provider,
        )
    except AnalyzerInputError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except LLMConfigurationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except LLMProviderError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc


@router.get("/interview/sessions", response_model=List[InterviewSessionSummary])
def list_interview_sessions(
    service: AnalyzerService = Depends(get_analyzer_service),
) -> List[InterviewSessionSummary]:
    return service.list_interview_sessions()


@router.get("/interview/sessions/{session_id}", response_model=InterviewSessionRead)
def get_interview_session(
    session_id: int,
    service: AnalyzerService = Depends(get_analyzer_service),
) -> InterviewSessionRead:
    session = service.get_interview_session(session_id)
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Interview session not found",
        )
    return session


@router.post("/knowledge/query", response_model=KnowledgeQueryResponse)
def query_knowledge(
    payload: KnowledgeQueryRequest,
    service: AnalyzerService = Depends(get_analyzer_service),
    llm_provider: LLMProvider = Depends(get_llm_provider),
) -> KnowledgeQueryResponse:
    try:
        return service.query_knowledge(
            question=payload.question,
            top_k=payload.top_k,
            min_relevance=payload.min_relevance,
            llm_provider=llm_provider,
        )
    except LLMConfigurationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except LLMProviderError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc
