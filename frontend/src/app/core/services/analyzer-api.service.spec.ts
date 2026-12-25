import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';

import { APP_SETTINGS } from '../config/app-settings';
import { AnalyzerApiService } from './analyzer-api.service';
import { ApiClientError } from './career-api.service';

describe('AnalyzerApiService', () => {
  let service: AnalyzerApiService;
  let httpMock: HttpTestingController;
  const baseUrl = `${APP_SETTINGS.apiBaseUrl}/analyzer`;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [AnalyzerApiService, provideHttpClient(), provideHttpClientTesting()],
    });
    service = TestBed.inject(AnalyzerApiService);
    httpMock = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    httpMock.verify();
  });

  it('uploads resumes and documents using FormData', () => {
    const resumeFile = new File(['dummy'], 'resume.pdf', { type: 'application/pdf' });
    service.uploadResume(resumeFile).subscribe();
    const resumeReq = httpMock.expectOne(`${baseUrl}/resumes/upload`);
    expect(resumeReq.request.method).toBe('POST');
    expect(resumeReq.request.body instanceof FormData).toBe(true);
    resumeReq.flush({
      id: 1,
      file_name: 'resume.pdf',
      version: 1,
      uploaded_at: '2026-12-25T00:00:00Z',
      character_count: 5,
    });

    const docFile = new File(['notes'], 'notes.md', { type: 'text/markdown' });
    service.uploadDocument(docFile).subscribe();
    const docReq = httpMock.expectOne(`${baseUrl}/documents/upload`);
    expect(docReq.request.method).toBe('POST');
    expect(docReq.request.body instanceof FormData).toBe(true);
    docReq.flush({
      id: 2,
      file_name: 'notes.md',
      file_type: 'md',
      uploaded_at: '2026-12-25T00:00:00Z',
      character_count: 5,
    });
  });

  it('calls resume match, results history, interview, and knowledge endpoints', () => {
    service.runResumeMatch({ resume_id: 1, job_description: 'Python' }).subscribe();
    const matchReq = httpMock.expectOne(`${baseUrl}/resume-match`);
    expect(matchReq.request.method).toBe('POST');
    matchReq.flush({});

    service.listAnalysisResults(5).subscribe();
    const resultsReq = httpMock.expectOne(
      (req) =>
        req.url === `${baseUrl}/results` && req.params.get('job_application_id') === '5',
    );
    expect(resultsReq.request.method).toBe('GET');
    resultsReq.flush([]);

    service.queryKnowledge({ question: 'What is FastAPI?' }).subscribe();
    const ragReq = httpMock.expectOne(`${baseUrl}/knowledge/query`);
    expect(ragReq.request.method).toBe('POST');
    ragReq.flush({ question: 'What is FastAPI?', answer: '', has_sufficient_context: false, sources: [] });
  });

  it('wraps backend 503 configuration errors into ApiClientError', () => {
    let captured: ApiClientError | undefined;
    service.runResumeMatch({ resume_id: 1, job_description: 'Python' }).subscribe({
      error: (err) => (captured = err),
    });
    const req = httpMock.expectOne(`${baseUrl}/resume-match`);
    req.flush(
      { detail: 'LLM_API_KEY is not configured.' },
      { status: 503, statusText: 'Service Unavailable' },
    );
    expect(captured).toBeInstanceOf(ApiClientError);
    expect(captured?.status).toBe(503);
    expect(captured?.message).toContain('LLM_API_KEY');
  });
});
