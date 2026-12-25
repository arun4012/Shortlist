import { HttpClient, HttpParams } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable, catchError, throwError } from 'rxjs';

import { APP_SETTINGS } from '../config/app-settings';
import {
  AnalysisResultRead,
  AnalysisResultSummary,
  DocumentRead,
  InterviewAnswerRead,
  InterviewQuestionsRequest,
  InterviewSessionRead,
  InterviewSessionSummary,
  KnowledgeQueryRequest,
  KnowledgeQueryResponse,
  ResumeMatchRequest,
  ResumeRead,
} from '../models/analyzer.model';
import { extractApiErrorMessage } from './api-error.util';
import { ApiClientError } from './career-api.service';

@Injectable({
  providedIn: 'root',
})
export class AnalyzerApiService {
  private readonly http = inject(HttpClient);
  private readonly baseUrl = `${APP_SETTINGS.apiBaseUrl.replace(/\/+$/, '')}/analyzer`;

  uploadResume(file: File): Observable<ResumeRead> {
    const formData = new FormData();
    formData.append('file', file, file.name);
    return this.http
      .post<ResumeRead>(`${this.baseUrl}/resumes/upload`, formData)
      .pipe(catchError((error) => this.handleError(error)));
  }

  listResumes(): Observable<ResumeRead[]> {
    return this.http
      .get<ResumeRead[]>(`${this.baseUrl}/resumes`)
      .pipe(catchError((error) => this.handleError(error)));
  }

  deleteResume(resumeId: number): Observable<void> {
    return this.http
      .delete<void>(`${this.baseUrl}/resumes/${resumeId}`)
      .pipe(catchError((error) => this.handleError(error)));
  }

  uploadDocument(file: File): Observable<DocumentRead> {
    const formData = new FormData();
    formData.append('file', file, file.name);
    return this.http
      .post<DocumentRead>(`${this.baseUrl}/documents/upload`, formData)
      .pipe(catchError((error) => this.handleError(error)));
  }

  listDocuments(): Observable<DocumentRead[]> {
    return this.http
      .get<DocumentRead[]>(`${this.baseUrl}/documents`)
      .pipe(catchError((error) => this.handleError(error)));
  }

  deleteDocument(documentId: number): Observable<void> {
    return this.http
      .delete<void>(`${this.baseUrl}/documents/${documentId}`)
      .pipe(catchError((error) => this.handleError(error)));
  }

  runResumeMatch(payload: ResumeMatchRequest): Observable<AnalysisResultRead> {
    return this.http
      .post<AnalysisResultRead>(`${this.baseUrl}/resume-match`, payload)
      .pipe(catchError((error) => this.handleError(error)));
  }

  listAnalysisResults(jobApplicationId?: number): Observable<AnalysisResultSummary[]> {
    let params = new HttpParams();
    if (jobApplicationId !== undefined) {
      params = params.set('job_application_id', String(jobApplicationId));
    }
    return this.http
      .get<AnalysisResultSummary[]>(`${this.baseUrl}/results`, { params })
      .pipe(catchError((error) => this.handleError(error)));
  }

  getAnalysisResult(resultId: number): Observable<AnalysisResultRead> {
    return this.http
      .get<AnalysisResultRead>(`${this.baseUrl}/results/${resultId}`)
      .pipe(catchError((error) => this.handleError(error)));
  }

  generateInterviewQuestions(
    payload: InterviewQuestionsRequest,
  ): Observable<InterviewSessionRead> {
    return this.http
      .post<InterviewSessionRead>(`${this.baseUrl}/interview/questions`, payload)
      .pipe(catchError((error) => this.handleError(error)));
  }

  evaluateInterviewAnswer(
    questionId: number,
    answer: string,
  ): Observable<InterviewAnswerRead> {
    return this.http
      .post<InterviewAnswerRead>(`${this.baseUrl}/interview/evaluate`, {
        question_id: questionId,
        answer,
      })
      .pipe(catchError((error) => this.handleError(error)));
  }

  listInterviewSessions(): Observable<InterviewSessionSummary[]> {
    return this.http
      .get<InterviewSessionSummary[]>(`${this.baseUrl}/interview/sessions`)
      .pipe(catchError((error) => this.handleError(error)));
  }

  getInterviewSession(sessionId: number): Observable<InterviewSessionRead> {
    return this.http
      .get<InterviewSessionRead>(`${this.baseUrl}/interview/sessions/${sessionId}`)
      .pipe(catchError((error) => this.handleError(error)));
  }

  queryKnowledge(payload: KnowledgeQueryRequest): Observable<KnowledgeQueryResponse> {
    return this.http
      .post<KnowledgeQueryResponse>(`${this.baseUrl}/knowledge/query`, payload)
      .pipe(catchError((error) => this.handleError(error)));
  }

  private handleError(error: unknown): Observable<never> {
    const status =
      typeof error === 'object' && error !== null && 'status' in error
        ? Number((error as { status: unknown }).status)
        : 0;
    return throwError(() => new ApiClientError(extractApiErrorMessage(error), status));
  }
}
