import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';

import { APP_SETTINGS } from '../config/app-settings';
import { AgentApiService } from './agent-api.service';
import { ApiClientError } from './career-api.service';

describe('AgentApiService', () => {
  let service: AgentApiService;
  let httpMock: HttpTestingController;
  const baseUrl = `${APP_SETTINGS.apiBaseUrl}/agent`;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [AgentApiService, provideHttpClient(), provideHttpClientTesting()],
    });
    service = TestBed.inject(AgentApiService);
    httpMock = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    httpMock.verify();
  });

  it('calls chat, workflow, approval, and task endpoints', () => {
    service.sendMessage({ message: 'Show my active jobs' }).subscribe();
    const chatReq = httpMock.expectOne(`${baseUrl}/chat`);
    expect(chatReq.request.method).toBe('POST');
    chatReq.flush({});

    service.startWorkflow({ job_application_id: 1, days: 7 }).subscribe();
    const wfReq = httpMock.expectOne(`${baseUrl}/workflows`);
    expect(wfReq.request.method).toBe('POST');
    wfReq.flush({});

    service.approveWorkflow(5, { approved_task_indices: [0] }).subscribe();
    const approveReq = httpMock.expectOne(`${baseUrl}/workflows/5/approve`);
    expect(approveReq.request.method).toBe('POST');
    approveReq.flush({});

    service.updateTaskStatus(9, 'completed').subscribe();
    const taskReq = httpMock.expectOne(`${baseUrl}/tasks/9`);
    expect(taskReq.request.method).toBe('PATCH');
    expect(taskReq.request.body).toEqual({ status: 'completed' });
    taskReq.flush({});
  });

  it('wraps 409 conflict errors into ApiClientError', () => {
    let captured: ApiClientError | undefined;
    service.approveWorkflow(5).subscribe({
      error: (err) => (captured = err),
    });
    const req = httpMock.expectOne(`${baseUrl}/workflows/5/approve`);
    req.flush({ detail: 'Workflow already completed.' }, { status: 409, statusText: 'Conflict' });
    expect(captured).toBeInstanceOf(ApiClientError);
    expect(captured?.status).toBe(409);
    expect(captured?.message).toBe('Workflow already completed.');
  });
});
