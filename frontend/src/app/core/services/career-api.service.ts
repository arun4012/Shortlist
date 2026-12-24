import { HttpClient, HttpParams } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable, catchError, throwError } from 'rxjs';

import { APP_SETTINGS } from '../config/app-settings';
import {
  DashboardStats,
  FollowUpsResponse,
  JobApplicationCreate,
  JobApplicationDetail,
  JobApplicationListResponse,
  JobApplicationUpdate,
  JobListQuery,
} from '../models/job-application.model';
import { extractApiErrorMessage } from './api-error.util';

export class ApiClientError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
    this.name = 'ApiClientError';
  }
}

@Injectable({
  providedIn: 'root',
})
export class CareerApiService {
  private readonly http = inject(HttpClient);
  private readonly baseUrl = APP_SETTINGS.apiBaseUrl.replace(/\/+$/, '');

  listJobs(query: JobListQuery = {}): Observable<JobApplicationListResponse> {
    let params = new HttpParams();
    const trimmedSearch = query.search?.trim();
    if (trimmedSearch) {
      params = params.set('search', trimmedSearch);
    }
    if (query.status) {
      params = params.set('status', query.status);
    }
    if (query.sort_order) {
      params = params.set('sort_order', query.sort_order);
    }
    if (query.page !== undefined) {
      params = params.set('page', String(query.page));
    }
    if (query.page_size !== undefined) {
      params = params.set('page_size', String(query.page_size));
    }

    return this.http
      .get<JobApplicationListResponse>(`${this.baseUrl}/jobs`, { params })
      .pipe(catchError((error) => this.handleError(error)));
  }

  getJob(jobId: number): Observable<JobApplicationDetail> {
    return this.http
      .get<JobApplicationDetail>(`${this.baseUrl}/jobs/${jobId}`)
      .pipe(catchError((error) => this.handleError(error)));
  }

  createJob(payload: JobApplicationCreate): Observable<JobApplicationDetail> {
    return this.http
      .post<JobApplicationDetail>(`${this.baseUrl}/jobs`, payload)
      .pipe(catchError((error) => this.handleError(error)));
  }

  updateJob(jobId: number, payload: JobApplicationUpdate): Observable<JobApplicationDetail> {
    return this.http
      .put<JobApplicationDetail>(`${this.baseUrl}/jobs/${jobId}`, payload)
      .pipe(catchError((error) => this.handleError(error)));
  }

  deleteJob(jobId: number): Observable<void> {
    return this.http
      .delete<void>(`${this.baseUrl}/jobs/${jobId}`)
      .pipe(catchError((error) => this.handleError(error)));
  }

  getDashboardStats(): Observable<DashboardStats> {
    return this.http
      .get<DashboardStats>(`${this.baseUrl}/dashboard/stats`)
      .pipe(catchError((error) => this.handleError(error)));
  }

  getFollowUps(): Observable<FollowUpsResponse> {
    return this.http
      .get<FollowUpsResponse>(`${this.baseUrl}/dashboard/follow-ups`)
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
