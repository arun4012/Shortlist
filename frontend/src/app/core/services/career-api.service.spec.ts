import { HttpErrorResponse, provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';

import { APP_SETTINGS } from '../config/app-settings';
import {
  DashboardStats,
  FollowUpsResponse,
  JobApplicationDetail,
  JobApplicationListResponse,
} from '../models/job-application.model';
import { extractApiErrorMessage } from './api-error.util';
import { ApiClientError, CareerApiService } from './career-api.service';

describe('CareerApiService', () => {
  let service: CareerApiService;
  let httpMock: HttpTestingController;
  const baseUrl = APP_SETTINGS.apiBaseUrl;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [CareerApiService, provideHttpClient(), provideHttpClientTesting()],
    });
    service = TestBed.inject(CareerApiService);
    httpMock = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    httpMock.verify();
  });

  it('sends combined search, status, sort, and pagination params to GET /jobs', () => {
    const mockResponse: JobApplicationListResponse = {
      items: [],
      total: 0,
      page: 2,
      page_size: 10,
    };

    let result: JobApplicationListResponse | undefined;
    service
      .listJobs({
        search: '  python  ',
        status: 'Interview',
        sort_order: 'asc',
        page: 2,
        page_size: 10,
      })
      .subscribe((res) => (result = res));

    const req = httpMock.expectOne(
      (request) =>
        request.url === `${baseUrl}/jobs` &&
        request.params.get('search') === 'python' &&
        request.params.get('status') === 'Interview' &&
        request.params.get('sort_order') === 'asc' &&
        request.params.get('page') === '2' &&
        request.params.get('page_size') === '10',
    );
    expect(req.request.method).toBe('GET');
    req.flush(mockResponse);
    expect(result).toEqual(mockResponse);
  });

  it('supports CRUD endpoints for job applications', () => {
    const mockDetail: JobApplicationDetail = {
      id: 1,
      company: 'Example Corp',
      job_title: 'Backend Engineer',
      status: 'Saved',
      created_at: '2026-12-24T00:00:00Z',
      updated_at: '2026-12-24T00:00:00Z',
      history_entries: [],
    };

    service.createJob({ company: 'Example Corp', job_title: 'Backend Engineer' }).subscribe();
    const createReq = httpMock.expectOne(`${baseUrl}/jobs`);
    expect(createReq.request.method).toBe('POST');
    createReq.flush(mockDetail);

    service.getJob(1).subscribe();
    const getReq = httpMock.expectOne(`${baseUrl}/jobs/1`);
    expect(getReq.request.method).toBe('GET');
    getReq.flush(mockDetail);

    service.updateJob(1, { status: 'Applied' }).subscribe();
    const putReq = httpMock.expectOne(`${baseUrl}/jobs/1`);
    expect(putReq.request.method).toBe('PUT');
    expect(putReq.request.body).toEqual({ status: 'Applied' });
    putReq.flush({ ...mockDetail, status: 'Applied' });

    service.deleteJob(1).subscribe();
    const deleteReq = httpMock.expectOne(`${baseUrl}/jobs/1`);
    expect(deleteReq.request.method).toBe('DELETE');
    deleteReq.flush(null, { status: 204, statusText: 'No Content' });
  });

  it('calls dashboard stats and follow-ups endpoints', () => {
    const statsMock: DashboardStats = {
      total_applications: 0,
      applications_by_status: { Saved: 0 },
      upcoming_interviews: [],
      pending_follow_ups_count: 0,
      recently_added: [],
      recent_ai_activity: [],
    };
    const followUpsMock: FollowUpsResponse = { items: [], total: 0 };

    service.getDashboardStats().subscribe();
    const statsReq = httpMock.expectOne(`${baseUrl}/dashboard/stats`);
    expect(statsReq.request.method).toBe('GET');
    statsReq.flush(statsMock);

    service.getFollowUps().subscribe();
    const followUpsReq = httpMock.expectOne(`${baseUrl}/dashboard/follow-ups`);
    expect(followUpsReq.request.method).toBe('GET');
    followUpsReq.flush(followUpsMock);
  });

  it('wraps FastAPI errors into readable ApiClientError instances', () => {
    let capturedError: ApiClientError | undefined;
    service.getJob(999).subscribe({
      error: (err) => (capturedError = err),
    });

    const req = httpMock.expectOne(`${baseUrl}/jobs/999`);
    req.flush({ detail: 'Job application not found' }, { status: 404, statusText: 'Not Found' });

    expect(capturedError).toBeInstanceOf(ApiClientError);
    expect(capturedError?.status).toBe(404);
    expect(capturedError?.message).toBe('Job application not found');
  });

  it('formats FastAPI validation error lists and network failures', () => {
    const validationError = new HttpErrorResponse({
      status: 422,
      error: {
        detail: [{ loc: ['body', 'recruiter_email'], msg: 'Value error, invalid email' }],
      },
    });
    expect(extractApiErrorMessage(validationError)).toBe(
      'recruiter_email: Value error, invalid email',
    );

    const networkError = new HttpErrorResponse({ status: 0 });
    expect(extractApiErrorMessage(networkError)).toContain('Unable to reach the server');

    const htmlParseError = new HttpErrorResponse({
      status: 200,
      error: { error: new SyntaxError('Unexpected token <'), text: '<!doctype html>' },
    });
    expect(extractApiErrorMessage(htmlParseError)).toContain('non-JSON response');
    expect(extractApiErrorMessage(htmlParseError)).not.toContain('Http failure during parsing');

    const htmlStringError = new HttpErrorResponse({
      status: 502,
      error: '<!DOCTYPE html><html><body>Bad Gateway</body></html>',
    });
    expect(extractApiErrorMessage(htmlStringError)).toContain('unexpected response');
  });
});
