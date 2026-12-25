import { TestBed } from '@angular/core/testing';
import { MatDialog, MatDialogRef } from '@angular/material/dialog';
import { provideRouter } from '@angular/router';
import { of, throwError } from 'rxjs';
import { vi } from 'vitest';

import {
  AnalysisResultRead,
  ResumeRead,
} from '../../core/models/analyzer.model';
import { AnalyzerApiService } from '../../core/services/analyzer-api.service';
import { ApiClientError, CareerApiService } from '../../core/services/career-api.service';
import { AnalyzerPage } from './analyzer-page';

describe('AnalyzerPage', () => {
  const sampleResume: ResumeRead = {
    id: 1,
    file_name: 'candidate.pdf',
    version: 1,
    uploaded_at: '2026-12-25T00:00:00Z',
    character_count: 500,
  };

  const sampleReport: AnalysisResultRead = {
    id: 10,
    resume_id: 1,
    job_application_id: 2,
    analysis_type: 'resume_match',
    created_at: '2026-12-25T04:00:00Z',
    analysis_result: {
      jd_extraction: {
        summary: 'Backend role',
        requirements: ['3+ years Python'],
        technical_skills: ['Python', 'Kubernetes'],
        experience_requirements: ['3+ years'],
        responsibilities: ['Build REST APIs'],
        limitations: [],
      },
      resume_summary: 'Python API engineer.',
      job_description_summary: 'FastAPI and Kubernetes role.',
      matching_skills: [
        {
          skill: 'Python',
          evidence_level: 'demonstrated_experience',
          evidence: 'Built REST APIs.',
        },
      ],
      missing_skills: [
        {
          skill: 'Kubernetes',
          evidence_level: 'not_evidenced',
          reason: 'Not mentioned in resume.',
        },
      ],
      experience_alignment: 'Strong Python match; container gap.',
      relevant_keywords: ['Python', 'Kubernetes'],
      resume_improvement_suggestions: ['Highlight API performance metrics.'],
      interview_preparation_topics: ['Kubernetes basics'],
      analysis_limitations: ['JD omits team size.'],
    },
  };

  function setup() {
    const analyzerApiMock = {
      listResumes: vi.fn(() => of([sampleResume])),
      uploadResume: vi.fn(() => of({ ...sampleResume, id: 2, version: 2, file_name: 'v2.docx' })),
      deleteResume: vi.fn(() => of(undefined)),
      listAnalysisResults: vi.fn(() => of([])),
      getAnalysisResult: vi.fn(() => of(sampleReport)),
      runResumeMatch: vi.fn(() => of(sampleReport)),
      listInterviewSessions: vi.fn(() => of([])),
      listDocuments: vi.fn(() => of([])),
    };
    const careerApiMock = {
      listJobs: vi.fn(() =>
        of({
          items: [
            {
              id: 2,
              company: 'Northstar',
              job_title: 'Backend Engineer',
              status: 'Applied',
              created_at: '2026-12-20T00:00:00Z',
              updated_at: '2026-12-20T00:00:00Z',
            },
          ],
          total: 1,
          page: 1,
          page_size: 100,
        }),
      ),
    };
    const dialogRefMock = { afterClosed: vi.fn(() => of(false)) } as unknown as MatDialogRef<unknown>;
    const dialogMock = { open: vi.fn(() => dialogRefMock) };

    TestBed.configureTestingModule({
      imports: [AnalyzerPage],
      providers: [
        provideRouter([]),
        { provide: AnalyzerApiService, useValue: analyzerApiMock },
        { provide: CareerApiService, useValue: careerApiMock },
      ],
    }).overrideComponent(AnalyzerPage, {
      add: { providers: [{ provide: MatDialog, useValue: dialogMock }] },
    });

    const fixture = TestBed.createComponent(AnalyzerPage);
    fixture.detectChanges();
    return { fixture, analyzerApiMock, careerApiMock };
  }

  it('shows privacy notice and loads resumes, jobs, and analysis history', () => {
    const { fixture, analyzerApiMock, careerApiMock } = setup();
    const el = fixture.nativeElement as HTMLElement;

    expect(el.querySelector('[data-testid="privacy-notice"]')?.textContent).toContain(
      'external LLM provider',
    );
    expect(analyzerApiMock.listResumes).toHaveBeenCalledTimes(1);
    expect(careerApiMock.listJobs).toHaveBeenCalledTimes(1);
    expect(analyzerApiMock.listAnalysisResults).toHaveBeenCalledTimes(1);
  });

  it('validates resume file extension before calling upload API', () => {
    const { fixture, analyzerApiMock } = setup();
    const input = fixture.nativeElement.querySelector('[data-testid="resume-file-input"]') as HTMLInputElement;
    const badFile = new File(['hello'], 'notes.txt', { type: 'text/plain' });
    Object.defineProperty(input, 'files', { value: [badFile], configurable: true });
    input.dispatchEvent(new Event('change'));
    fixture.detectChanges();

    expect(analyzerApiMock.uploadResume).not.toHaveBeenCalled();
    expect(fixture.nativeElement.querySelector('[role="alert"]')?.textContent).toContain(
      'PDF or DOCX',
    );
  });

  it('runs match with pasted JD and renders all report sections with evidence badges', () => {
    const { fixture, analyzerApiMock } = setup();
    const comp = fixture.componentInstance as unknown as {
      jdSourceMode: { set(v: 'saved' | 'paste'): void };
      pastedJd: { set(v: string): void };
      runMatch(): void;
    };
    comp.jdSourceMode.set('paste');
    comp.pastedJd.set('Need Python and Kubernetes.');
    comp.runMatch();
    fixture.detectChanges();

    expect(analyzerApiMock.runResumeMatch).toHaveBeenCalledWith({
      resume_id: 1,
      job_description: 'Need Python and Kubernetes.',
    });
    const reportEl = fixture.nativeElement.querySelector('[data-testid="match-report"]') as HTMLElement;
    expect(reportEl.textContent).toContain('Python API engineer.');
    expect(reportEl.textContent).toContain('Demonstrated');
    expect(reportEl.textContent).toContain('Not evidenced');
    expect(reportEl.querySelector('.evidence-demonstrated')).not.toBeNull();
    expect(reportEl.querySelector('.evidence-missing')).not.toBeNull();
    expect(reportEl.textContent).toContain('Kubernetes');
    expect(reportEl.textContent).toContain('Highlight API performance metrics.');
    expect(reportEl.textContent).toContain('JD omits team size.');
  });

  it('displays API errors cleanly when match fails', () => {
    const { fixture, analyzerApiMock } = setup();
    analyzerApiMock.runResumeMatch.mockReturnValue(
      throwError(() => new ApiClientError('LLM_API_KEY is not configured.', 503)),
    );
    const comp = fixture.componentInstance as unknown as {
      jdSourceMode: { set(v: 'saved' | 'paste'): void };
      pastedJd: { set(v: string): void };
      runMatch(): void;
    };
    comp.jdSourceMode.set('paste');
    comp.pastedJd.set('Python role');
    comp.runMatch();
    fixture.detectChanges();

    expect(fixture.nativeElement.querySelector('[role="alert"]')?.textContent).toContain(
      'LLM_API_KEY',
    );
  });
});
