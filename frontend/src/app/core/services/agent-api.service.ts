import { HttpClient, HttpParams } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable, catchError, throwError } from 'rxjs';

import { APP_SETTINGS } from '../config/app-settings';
import {
  AgentChatRequest,
  AgentChatResponse,
  AgentWorkflowRunRead,
  AgentWorkflowRunSummary,
  AiConversationDetail,
  AiConversationSummary,
  LearningTaskRead,
  LearningTaskStatus,
  WorkflowApprovalRequest,
  WorkflowStartRequest,
} from '../models/agent.model';
import { extractApiErrorMessage } from './api-error.util';
import { ApiClientError } from './career-api.service';

@Injectable({
  providedIn: 'root',
})
export class AgentApiService {
  private readonly http = inject(HttpClient);
  private readonly baseUrl = `${APP_SETTINGS.apiBaseUrl.replace(/\/+$/, '')}/agent`;

  sendMessage(payload: AgentChatRequest): Observable<AgentChatResponse> {
    return this.http
      .post<AgentChatResponse>(`${this.baseUrl}/chat`, payload)
      .pipe(catchError((error) => this.handleError(error)));
  }

  listConversations(): Observable<AiConversationSummary[]> {
    return this.http
      .get<AiConversationSummary[]>(`${this.baseUrl}/conversations`)
      .pipe(catchError((error) => this.handleError(error)));
  }

  getConversation(conversationId: number): Observable<AiConversationDetail> {
    return this.http
      .get<AiConversationDetail>(`${this.baseUrl}/conversations/${conversationId}`)
      .pipe(catchError((error) => this.handleError(error)));
  }

  startWorkflow(payload: WorkflowStartRequest): Observable<AgentWorkflowRunRead> {
    return this.http
      .post<AgentWorkflowRunRead>(`${this.baseUrl}/workflows`, payload)
      .pipe(catchError((error) => this.handleError(error)));
  }

  listWorkflows(): Observable<AgentWorkflowRunSummary[]> {
    return this.http
      .get<AgentWorkflowRunSummary[]>(`${this.baseUrl}/workflows`)
      .pipe(catchError((error) => this.handleError(error)));
  }

  getWorkflow(workflowId: number): Observable<AgentWorkflowRunRead> {
    return this.http
      .get<AgentWorkflowRunRead>(`${this.baseUrl}/workflows/${workflowId}`)
      .pipe(catchError((error) => this.handleError(error)));
  }

  approveWorkflow(
    workflowId: number,
    payload: WorkflowApprovalRequest = {},
  ): Observable<AgentWorkflowRunRead> {
    return this.http
      .post<AgentWorkflowRunRead>(`${this.baseUrl}/workflows/${workflowId}/approve`, payload)
      .pipe(catchError((error) => this.handleError(error)));
  }

  rejectWorkflow(
    workflowId: number,
    payload: WorkflowApprovalRequest = {},
  ): Observable<AgentWorkflowRunRead> {
    return this.http
      .post<AgentWorkflowRunRead>(`${this.baseUrl}/workflows/${workflowId}/reject`, payload)
      .pipe(catchError((error) => this.handleError(error)));
  }

  listTasks(status?: LearningTaskStatus): Observable<LearningTaskRead[]> {
    let params = new HttpParams();
    if (status) {
      params = params.set('status', status);
    }
    return this.http
      .get<LearningTaskRead[]>(`${this.baseUrl}/tasks`, { params })
      .pipe(catchError((error) => this.handleError(error)));
  }

  updateTaskStatus(taskId: number, status: LearningTaskStatus): Observable<LearningTaskRead> {
    return this.http
      .patch<LearningTaskRead>(`${this.baseUrl}/tasks/${taskId}`, { status })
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
