import { TestBed } from '@angular/core/testing';
import { of } from 'rxjs';
import { vi } from 'vitest';

import {
  InterviewAnswerRead,
  InterviewSessionRead,
} from '../../../core/models/analyzer.model';
import { AnalyzerApiService } from '../../../core/services/analyzer-api.service';
import { InterviewPrepPanel } from './interview-prep-panel';

describe('InterviewPrepPanel', () => {
  const sampleSession: InterviewSessionRead = {
    id: 5,
    job_application_id: null,
    session_type: 'mixed',
    created_at: '2026-12-25T05:00:00Z',
    questions: [
      {
        id: 11,
        session_id: 5,
        question: 'Explain Pydantic validation in FastAPI.',
        category: 'technical',
        difficulty: 'medium',
        answers: [],
      },
    ],
  };

  const sampleEvaluation: InterviewAnswerRead = {
    id: 99,
    question_id: 11,
    answer: 'Pydantic validates request bodies automatically.',
    evaluation_score: 4,
    created_at: '2026-12-25T05:05:00Z',
    feedback: {
      relevance: { assessment: 'Directly relevant.', strengths: ['On topic'], weaknesses: [] },
      technical_accuracy: { assessment: 'Accurate.', strengths: ['Correct'], weaknesses: [] },
      clarity: { assessment: 'Clear.', strengths: ['Concise'], weaknesses: [] },
      completeness: { assessment: 'Mostly complete.', strengths: [], weaknesses: ['Missing 422 example'] },
      practical_knowledge: { assessment: 'Practical.', strengths: ['Real usage'], weaknesses: [] },
      strengths: ['Good overview'],
      weaknesses: ['Add edge case handling'],
      improvement_suggestions: ['Mention custom validators.'],
      evaluation_score: 4,
    },
  };

  function setup() {
    const apiMock = {
      listInterviewSessions: vi.fn(() => of([])),
      generateInterviewQuestions: vi.fn(() => of(sampleSession)),
      evaluateInterviewAnswer: vi.fn(() => of(sampleEvaluation)),
      getInterviewSession: vi.fn(() => of(sampleSession)),
    };

    TestBed.configureTestingModule({
      imports: [InterviewPrepPanel],
      providers: [{ provide: AnalyzerApiService, useValue: apiMock }],
    });

    const fixture = TestBed.createComponent(InterviewPrepPanel);
    fixture.detectChanges();
    return { fixture, apiMock };
  }

  it('generates questions with skill-gap context and evaluates submitted answers', () => {
    const { fixture, apiMock } = setup();
    const comp = fixture.componentInstance as unknown as {
      jdSourceMode: { set(v: 'saved' | 'paste'): void };
      pastedJd: { set(v: string): void };
      selectedAnalysisId: { set(v: number | null): void };
      generateQuestions(): void;
      updateDraftAnswer(id: number, value: string): void;
      submitAnswer(id: number): void;
    };

    comp.jdSourceMode.set('paste');
    comp.pastedJd.set('FastAPI backend role');
    comp.selectedAnalysisId.set(10);
    comp.generateQuestions();
    fixture.detectChanges();

    expect(apiMock.generateInterviewQuestions).toHaveBeenCalledWith(
      expect.objectContaining({
        job_description: 'FastAPI backend role',
        analysis_result_id: 10,
      }),
    );
    expect(fixture.nativeElement.textContent).toContain('Explain Pydantic validation in FastAPI.');

    comp.updateDraftAnswer(11, 'Pydantic validates request bodies automatically.');
    comp.submitAnswer(11);
    fixture.detectChanges();

    expect(apiMock.evaluateInterviewAnswer).toHaveBeenCalledWith(
      11,
      'Pydantic validates request bodies automatically.',
    );
    const evalText = fixture.nativeElement.querySelector('[data-testid="evaluation-99"]')?.textContent ?? '';
    expect(evalText).toContain('Score: 4 / 5');
    expect(evalText).toContain('Relevance');
    expect(evalText).toContain('Technical accuracy');
    expect(evalText).toContain('Practical knowledge');
    expect(evalText).toContain('Mention custom validators.');
  });

  it('renders responsive question-panel-header with full question text and both badges', () => {
    const longQuestion =
      'How would you design a parser for a complex legacy workflow definition and convert its expressions and actions into an Abstract Syntax Tree representing equivalent logic?';
    const longSession: InterviewSessionRead = {
      ...sampleSession,
      questions: [
        {
          id: 21,
          session_id: 5,
          question: longQuestion,
          category: 'scenario',
          difficulty: 'hard',
          answers: [],
        },
      ],
    };
    const { fixture, apiMock } = setup();
    apiMock.generateInterviewQuestions.mockReturnValue(of(longSession));

    const comp = fixture.componentInstance as unknown as {
      jdSourceMode: { set(v: 'saved' | 'paste'): void };
      pastedJd: { set(v: string): void };
      generateQuestions(): void;
    };
    comp.jdSourceMode.set('paste');
    comp.pastedJd.set('Workflow migration role');
    comp.generateQuestions();
    fixture.detectChanges();

    const header = fixture.nativeElement.querySelector(
      'mat-expansion-panel-header.question-panel-header',
    ) as HTMLElement | null;
    expect(header).not.toBeNull();
    expect(header?.querySelector('.question-header-title')?.textContent).toContain(longQuestion);
    expect(header?.querySelector('.badge-row')?.textContent).toContain('Scenario');
    expect(header?.querySelector('.badge-row')?.textContent).toContain('Hard');
  });
});
