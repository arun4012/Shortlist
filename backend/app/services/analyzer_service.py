import json
from pathlib import Path
from typing import List, Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.observability import ObservabilityTracer, get_tracer
from app.models.analyzer import (
    AnalysisResult,
    Document,
    InterviewAnswer,
    InterviewQuestion,
    InterviewSession,
    Resume,
)
from app.models.job_application import JobApplication
from app.schemas.analyzer import (
    AnalysisResultRead,
    AnalysisResultSummary,
    DocumentRead,
    GeneratedQuestionsOutput,
    InterviewAnswerRead,
    InterviewEvaluationOutput,
    InterviewQuestionRead,
    InterviewQuestionsRequest,
    InterviewSessionRead,
    InterviewSessionSummary,
    KnowledgeAnswerLLMOutput,
    KnowledgeQueryResponse,
    KnowledgeSourceReference,
    ResumeMatchOutput,
    ResumeRead,
)
from app.schemas.evals import RelevanceScoreResult
from app.services.document_parser import extract_text_from_bytes
from app.services.relevance_scorer import score_resume_against_jd
from app.services.file_storage import (
    DOCUMENT_ALLOWED_EXTENSIONS,
    RESUME_ALLOWED_EXTENSIONS,
    FileStorageError,
    LocalFileStorage,
    sanitize_display_filename,
)
from app.services.jd_analyzer import AnalyzerInputError, resolve_job_description
from app.services.llm_provider import LLMProvider
from app.services.prompts import (
    build_interview_evaluation_prompts,
    build_interview_questions_prompts,
    build_rag_qa_prompts,
    build_resume_match_prompts,
)
from app.services.rag_store import VectorStore
from app.services.text_chunker import chunk_text

_INSUFFICIENT_CONTEXT_MESSAGE = (
    "I could not find enough relevant information in your uploaded career documents to answer "
    "this question reliably."
)


def _to_resume_read(resume: Resume) -> ResumeRead:
    return ResumeRead(
        id=resume.id,
        file_name=resume.file_name,
        version=resume.version,
        uploaded_at=resume.uploaded_at,
        character_count=len(resume.extracted_text),
    )


def _to_document_read(document: Document) -> DocumentRead:
    return DocumentRead(
        id=document.id,
        file_name=document.file_name,
        file_type=document.file_type,
        uploaded_at=document.uploaded_at,
        character_count=len(document.extracted_text),
    )


class AnalyzerService:
    """Shared application service for resume/document ingestion and metadata management."""

    def __init__(
        self,
        db: Session,
        storage: LocalFileStorage,
        vector_store: Optional[VectorStore] = None,
        tracer: Optional[ObservabilityTracer] = None,
    ) -> None:
        self._db = db
        self._storage = storage
        self._vector_store = vector_store
        self._tracer = tracer

    def upload_resume(self, *, filename: str, content: bytes) -> ResumeRead:
        display_name = sanitize_display_filename(filename)
        extension = Path(display_name).suffix.lower()
        if extension not in RESUME_ALLOWED_EXTENSIONS:
            raise FileStorageError("Unsupported file type. Allowed types: docx, pdf.")
        if not content:
            raise FileStorageError("Uploaded file is empty.")
        if len(content) > self._storage.max_size_bytes:
            max_mb = self._storage.max_size_bytes // (1024 * 1024)
            raise FileStorageError(f"File exceeds maximum allowed size of {max_mb} MB.")

        extracted_text = extract_text_from_bytes(content, extension)
        stored = self._storage.save_bytes(
            subdir="resumes",
            original_filename=display_name,
            content=content,
            allowed_extensions=RESUME_ALLOWED_EXTENSIONS,
        )
        try:
            max_version = self._db.execute(select(func.max(Resume.version))).scalar_one()
            next_version = (int(max_version) + 1) if max_version is not None else 1
            resume = Resume(
                file_name=stored.display_name,
                file_path=stored.relative_path,
                extracted_text=extracted_text,
                version=next_version,
            )
            self._db.add(resume)
            self._db.commit()
            self._db.refresh(resume)
        except Exception:
            self._db.rollback()
            self._storage.delete_file(stored.relative_path)
            raise
        return _to_resume_read(resume)

    def list_resumes(self) -> List[ResumeRead]:
        resumes = list(
            self._db.execute(select(Resume).order_by(Resume.uploaded_at.desc(), Resume.id.desc()))
            .scalars()
            .all()
        )
        return [_to_resume_read(item) for item in resumes]

    def delete_resume(self, resume_id: int) -> bool:
        resume = self._db.get(Resume, resume_id)
        if resume is None:
            return False
        relative_path = resume.file_path
        self._db.delete(resume)
        self._db.commit()
        self._storage.delete_file(relative_path)
        return True

    def upload_document(self, *, filename: str, content: bytes) -> DocumentRead:
        display_name = sanitize_display_filename(filename)
        extension = Path(display_name).suffix.lower()
        if extension not in DOCUMENT_ALLOWED_EXTENSIONS:
            raise FileStorageError("Unsupported file type. Allowed types: docx, md, pdf, txt.")
        if not content:
            raise FileStorageError("Uploaded file is empty.")
        if len(content) > self._storage.max_size_bytes:
            max_mb = self._storage.max_size_bytes // (1024 * 1024)
            raise FileStorageError(f"File exceeds maximum allowed size of {max_mb} MB.")

        extracted_text = extract_text_from_bytes(content, extension)
        stored = self._storage.save_bytes(
            subdir="documents",
            original_filename=display_name,
            content=content,
            allowed_extensions=DOCUMENT_ALLOWED_EXTENSIONS,
        )
        try:
            document = Document(
                file_name=stored.display_name,
                file_type=stored.extension,
                file_path=stored.relative_path,
                extracted_text=extracted_text,
            )
            self._db.add(document)
            self._db.commit()
            self._db.refresh(document)
            if self._vector_store is not None:
                chunks = chunk_text(extracted_text)
                self._vector_store.upsert_document_chunks(
                    document_id=document.id,
                    file_name=document.file_name,
                    file_type=document.file_type,
                    chunks=chunks,
                )
        except Exception:
            self._db.rollback()
            self._storage.delete_file(stored.relative_path)
            raise
        return _to_document_read(document)

    def list_documents(self) -> List[DocumentRead]:
        documents = list(
            self._db.execute(
                select(Document).order_by(Document.uploaded_at.desc(), Document.id.desc())
            )
            .scalars()
            .all()
        )
        return [_to_document_read(item) for item in documents]

    def delete_document(self, document_id: int) -> bool:
        document = self._db.get(Document, document_id)
        if document is None:
            return False
        relative_path = document.file_path
        self._db.delete(document)
        self._db.commit()
        self._storage.delete_file(relative_path)
        if self._vector_store is not None:
            self._vector_store.delete_document_chunks(document_id)
        return True

    def query_knowledge(
        self,
        *,
        question: str,
        top_k: int,
        min_relevance: float,
        llm_provider: LLMProvider,
    ) -> KnowledgeQueryResponse:
        tracer = self._tracer or get_tracer()
        with tracer.span(
            "rag.query_knowledge",
            {"top_k": top_k, "component": "analyzer"},
        ) as span_meta:
            if self._vector_store is None:
                span_meta["chunk_count"] = 0
                span_meta["relevant_chunk_count"] = 0
                span_meta["has_sufficient_context"] = False
                return KnowledgeQueryResponse(
                    question=question,
                    answer=_INSUFFICIENT_CONTEXT_MESSAGE,
                    has_sufficient_context=False,
                    sources=[],
                )

            from app.services.rag_store import reindex_missing_documents

            reindexed = reindex_missing_documents(self._db, self._vector_store)
            span_meta["reindexed_count"] = reindexed
            candidates = self._vector_store.search(query=question, top_k=top_k)
            relevant = [chunk for chunk in candidates if chunk.relevance_score >= min_relevance]
            span_meta["chunk_count"] = len(candidates)
            span_meta["relevant_chunk_count"] = len(relevant)
            span_meta["top_relevance_score"] = (
                candidates[0].relevance_score if candidates else 0.0
            )
            if not relevant:
                span_meta["has_sufficient_context"] = False
                return KnowledgeQueryResponse(
                    question=question,
                    answer=_INSUFFICIENT_CONTEXT_MESSAGE,
                    has_sufficient_context=False,
                    sources=[],
                )

            source_map = {}
            prompt_sources = []
            for idx, chunk in enumerate(relevant, start=1):
                source_id = f"S{idx}"
                source_map[source_id] = chunk
                prompt_sources.append((source_id, chunk.file_name, chunk.chunk_index, chunk.text))

            system_prompt, user_prompt = build_rag_qa_prompts(
                question=question,
                sources=prompt_sources,
            )
            llm_output = llm_provider.generate_structured(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                schema=KnowledgeAnswerLLMOutput,
            )

            if not llm_output.has_sufficient_context:
                span_meta["has_sufficient_context"] = False
                span_meta["cited_source_count"] = 0
                return KnowledgeQueryResponse(
                    question=question,
                    answer=llm_output.answer or _INSUFFICIENT_CONTEXT_MESSAGE,
                    has_sufficient_context=False,
                    sources=[],
                )

            cited_ids = [
                sid.strip().strip("[]").upper()
                for sid in llm_output.cited_source_ids
                if sid.strip().strip("[]").upper() in source_map
            ]
            selected_ids = list(dict.fromkeys(cited_ids)) or list(source_map.keys())
            span_meta["has_sufficient_context"] = True
            span_meta["cited_source_count"] = len(selected_ids)
            sources = [
                KnowledgeSourceReference(
                    source_id=sid,
                    document_id=source_map[sid].document_id,
                    file_name=source_map[sid].file_name,
                    file_type=source_map[sid].file_type,
                    chunk_index=source_map[sid].chunk_index,
                    relevance_score=source_map[sid].relevance_score,
                    excerpt=(
                        source_map[sid].text[:280].rstrip() + "..."
                        if len(source_map[sid].text) > 280
                        else source_map[sid].text
                    ),
                )
                for sid in selected_ids
            ]
            return KnowledgeQueryResponse(
                question=question,
                answer=llm_output.answer,
                has_sufficient_context=True,
                sources=sources,
            )

    def score_relevance(
        self,
        *,
        resume_id: int,
        job_application_id: Optional[int] = None,
        pasted_job_description: Optional[str] = None,
    ) -> RelevanceScoreResult:
        """Compute offline TF-IDF lexical relevance baseline without calling an LLM."""
        resume = self._db.get(Resume, resume_id)
        if resume is None:
            raise AnalyzerInputError("Selected resume was not found.")
        resolved_jd = resolve_job_description(
            self._db,
            job_application_id=job_application_id,
            pasted_job_description=pasted_job_description,
        )
        return score_resume_against_jd(resume.extracted_text, resolved_jd.text)

    def run_resume_match(
        self,
        *,
        resume_id: int,
        job_application_id: Optional[int] = None,
        pasted_job_description: Optional[str] = None,
        llm_provider: LLMProvider,
    ) -> AnalysisResultRead:
        resume = self._db.get(Resume, resume_id)
        if resume is None:
            raise AnalyzerInputError("Selected resume was not found.")

        resolved_jd = resolve_job_description(
            self._db,
            job_application_id=job_application_id,
            pasted_job_description=pasted_job_description,
        )
        system_prompt, user_prompt = build_resume_match_prompts(
            resume.extracted_text,
            resolved_jd.text,
        )
        report = llm_provider.generate_structured(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            schema=ResumeMatchOutput,
        )

        record = AnalysisResult(
            resume_id=resume.id,
            job_application_id=resolved_jd.job_application_id,
            analysis_type="resume_match",
            analysis_result=report.model_dump_json(),
        )
        self._db.add(record)
        self._db.commit()
        self._db.refresh(record)
        return AnalysisResultRead(
            id=record.id,
            resume_id=record.resume_id,
            job_application_id=record.job_application_id,
            analysis_type=record.analysis_type,
            created_at=record.created_at,
            analysis_result=report,
        )

    def list_analysis_results(
        self,
        *,
        analysis_type: Optional[str] = None,
        job_application_id: Optional[int] = None,
    ) -> List[AnalysisResultSummary]:
        stmt = select(AnalysisResult)
        if analysis_type:
            stmt = stmt.where(AnalysisResult.analysis_type == analysis_type)
        if job_application_id is not None:
            stmt = stmt.where(AnalysisResult.job_application_id == job_application_id)
        stmt = stmt.order_by(AnalysisResult.created_at.desc(), AnalysisResult.id.desc())
        rows = list(self._db.execute(stmt).scalars().all())
        return [AnalysisResultSummary.model_validate(row) for row in rows]

    def get_analysis_result(self, result_id: int) -> Optional[AnalysisResultRead]:
        record = self._db.get(AnalysisResult, result_id)
        if record is None:
            return None
        parsed_report = ResumeMatchOutput.model_validate(json.loads(record.analysis_result))
        return AnalysisResultRead(
            id=record.id,
            resume_id=record.resume_id,
            job_application_id=record.job_application_id,
            analysis_type=record.analysis_type,
            created_at=record.created_at,
            analysis_result=parsed_report,
        )

    def generate_interview_questions(
        self,
        *,
        payload: InterviewQuestionsRequest,
        llm_provider: LLMProvider,
    ) -> InterviewSessionRead:
        resolved_jd = resolve_job_description(
            self._db,
            job_application_id=payload.job_application_id,
            pasted_job_description=payload.job_description,
        )

        resume_text = ""
        if payload.resume_id is not None:
            resume = self._db.get(Resume, payload.resume_id)
            if resume is None:
                raise AnalyzerInputError("Selected resume was not found.")
            resume_text = resume.extracted_text

        skill_gaps: List[str] = []
        if payload.analysis_result_id is not None:
            analysis = self._db.get(AnalysisResult, payload.analysis_result_id)
            if analysis is None:
                raise AnalyzerInputError("Selected analysis result was not found.")
            parsed = ResumeMatchOutput.model_validate(json.loads(analysis.analysis_result))
            skill_gaps = [item.skill for item in parsed.missing_skills]

        categories = list(payload.categories)
        system_prompt, user_prompt = build_interview_questions_prompts(
            job_description=resolved_jd.text,
            categories=categories,
            question_count=payload.question_count,
            resume_text=resume_text,
            skill_gaps=skill_gaps,
        )
        generated = llm_provider.generate_structured(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            schema=GeneratedQuestionsOutput,
        )

        session_type = "mixed" if len(categories) > 1 else categories[0]
        session = InterviewSession(
            job_application_id=resolved_jd.job_application_id,
            session_type=session_type,
        )
        for item in generated.questions:
            session.questions.append(
                InterviewQuestion(
                    question=item.question,
                    category=item.category,
                    difficulty=item.difficulty,
                )
            )
        self._db.add(session)
        self._db.commit()
        return self.get_interview_session(session.id)  # type: ignore[return-value]

    def evaluate_interview_answer(
        self,
        *,
        question_id: int,
        answer: str,
        llm_provider: LLMProvider,
    ) -> InterviewAnswerRead:
        question = self._db.get(InterviewQuestion, question_id)
        if question is None:
            raise AnalyzerInputError("Interview question was not found.")

        session = self._db.get(InterviewSession, question.session_id)
        jd_text = ""
        if session is not None and session.job_application_id is not None:
            job = self._db.get(JobApplication, session.job_application_id)
            if job is not None and job.job_description:
                jd_text = job.job_description

        system_prompt, user_prompt = build_interview_evaluation_prompts(
            question=question.question,
            category=question.category,
            answer=answer,
            job_description=jd_text,
        )
        evaluation = llm_provider.generate_structured(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            schema=InterviewEvaluationOutput,
        )

        record = InterviewAnswer(
            question_id=question.id,
            answer=answer,
            feedback=evaluation.model_dump_json(),
            evaluation_score=evaluation.evaluation_score,
        )
        self._db.add(record)
        self._db.commit()
        self._db.refresh(record)
        return InterviewAnswerRead(
            id=record.id,
            question_id=record.question_id,
            answer=record.answer,
            feedback=evaluation,
            evaluation_score=record.evaluation_score,
            created_at=record.created_at,
        )

    def list_interview_sessions(self) -> List[InterviewSessionSummary]:
        sessions = list(
            self._db.execute(
                select(InterviewSession)
                .options(selectinload(InterviewSession.questions))
                .order_by(InterviewSession.created_at.desc(), InterviewSession.id.desc())
            )
            .scalars()
            .all()
        )
        return [
            InterviewSessionSummary(
                id=session.id,
                job_application_id=session.job_application_id,
                session_type=session.session_type,
                question_count=len(session.questions),
                created_at=session.created_at,
            )
            for session in sessions
        ]

    def get_interview_session(self, session_id: int) -> Optional[InterviewSessionRead]:
        stmt = (
            select(InterviewSession)
            .where(InterviewSession.id == session_id)
            .options(
                selectinload(InterviewSession.questions).selectinload(InterviewQuestion.answers)
            )
        )
        session = self._db.execute(stmt).scalar_one_or_none()
        if session is None:
            return None
        return InterviewSessionRead(
            id=session.id,
            job_application_id=session.job_application_id,
            session_type=session.session_type,
            created_at=session.created_at,
            questions=[
                InterviewQuestionRead(
                    id=q.id,
                    session_id=q.session_id,
                    question=q.question,
                    category=q.category,  # type: ignore[arg-type]
                    difficulty=q.difficulty,  # type: ignore[arg-type]
                    answers=[
                        InterviewAnswerRead(
                            id=a.id,
                            question_id=a.question_id,
                            answer=a.answer,
                            feedback=InterviewEvaluationOutput.model_validate(
                                json.loads(a.feedback)
                            ),
                            evaluation_score=a.evaluation_score,
                            created_at=a.created_at,
                        )
                        for a in q.answers
                    ],
                )
                for q in session.questions
            ],
        )
