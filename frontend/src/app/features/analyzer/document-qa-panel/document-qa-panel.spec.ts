import { TestBed } from '@angular/core/testing';
import { MatDialog, MatDialogRef } from '@angular/material/dialog';
import { of } from 'rxjs';
import { vi } from 'vitest';

import { DocumentRead, KnowledgeQueryResponse } from '../../../core/models/analyzer.model';
import { AnalyzerApiService } from '../../../core/services/analyzer-api.service';
import { DocumentQaPanel } from './document-qa-panel';

describe('DocumentQaPanel', () => {
  const sampleDoc: DocumentRead = {
    id: 3,
    file_name: 'system_design.md',
    file_type: 'md',
    uploaded_at: '2026-12-25T05:00:00Z',
    character_count: 1200,
  };

  function setup(queryResponse?: KnowledgeQueryResponse) {
    const apiMock = {
      listDocuments: vi.fn(() => of([sampleDoc])),
      uploadDocument: vi.fn(() => of({ ...sampleDoc, id: 4, file_name: 'notes.txt', file_type: 'txt' })),
      deleteDocument: vi.fn(() => of(undefined)),
      queryKnowledge: vi.fn(() =>
        of(
          queryResponse ?? {
            question: 'What about caching?',
            answer: 'Your notes recommend caching read-heavy queries.',
            has_sufficient_context: true,
            sources: [
              {
                source_id: 'S1',
                document_id: 3,
                file_name: 'system_design.md',
                file_type: 'md',
                chunk_index: 0,
                relevance_score: 0.87,
                excerpt: 'Cache read-heavy queries with TTL.',
              },
            ],
          },
        ),
      ),
    };
    const dialogRefMock = { afterClosed: vi.fn(() => of(false)) } as unknown as MatDialogRef<unknown>;
    const dialogMock = { open: vi.fn(() => dialogRefMock) };

    TestBed.configureTestingModule({
      imports: [DocumentQaPanel],
      providers: [{ provide: AnalyzerApiService, useValue: apiMock }],
    }).overrideComponent(DocumentQaPanel, {
      add: { providers: [{ provide: MatDialog, useValue: dialogMock }] },
    });

    const fixture = TestBed.createComponent(DocumentQaPanel);
    fixture.detectChanges();
    return { fixture, apiMock, dialogMock, dialogRefMock };
  }

  it('rejects unsupported extensions and requires confirmation before deleting', () => {
    const { fixture, apiMock, dialogMock, dialogRefMock } = setup();
    const input = fixture.nativeElement.querySelector('[data-testid="doc-file-input"]') as HTMLInputElement;
    const badFile = new File(['bad'], 'script.exe', { type: 'application/octet-stream' });
    Object.defineProperty(input, 'files', { value: [badFile], configurable: true });
    input.dispatchEvent(new Event('change'));
    fixture.detectChanges();

    expect(apiMock.uploadDocument).not.toHaveBeenCalled();
    expect(fixture.nativeElement.querySelector('[role="alert"]')?.textContent).toContain('PDF, DOCX, TXT, MD');

    const deleteBtn = fixture.nativeElement.querySelector('[data-testid="delete-doc-3"]') as HTMLButtonElement;
    (dialogRefMock.afterClosed as ReturnType<typeof vi.fn>).mockReturnValue(of(false));
    deleteBtn.click();
    expect(dialogMock.open).toHaveBeenCalledTimes(1);
    expect(apiMock.deleteDocument).not.toHaveBeenCalled();

    (dialogRefMock.afterClosed as ReturnType<typeof vi.fn>).mockReturnValue(of(true));
    deleteBtn.click();
    expect(apiMock.deleteDocument).toHaveBeenCalledWith(3);
  });

  it('renders grounded RAG answer with source references', () => {
    const { fixture } = setup();
    const comp = fixture.componentInstance as unknown as {
      question: { set(v: string): void };
      askQuestion(): void;
    };
    comp.question.set('What about caching?');
    comp.askQuestion();
    fixture.detectChanges();

    const answerBox = fixture.nativeElement.querySelector('[data-testid="rag-answer-box"]') as HTMLElement;
    expect(answerBox.textContent).toContain('caching read-heavy queries');
    expect(answerBox.textContent).toContain('[S1] system_design.md');
    expect(answerBox.textContent).toContain('87%');
  });

  it('renders uncertainty notice when context is insufficient', () => {
    const { fixture } = setup({
      question: 'Unrelated question?',
      answer: 'I could not find enough relevant information.',
      has_sufficient_context: false,
      sources: [],
    });
    const comp = fixture.componentInstance as unknown as {
      question: { set(v: string): void };
      askQuestion(): void;
    };
    comp.question.set('Unrelated question?');
    comp.askQuestion();
    fixture.detectChanges();

    const answerBox = fixture.nativeElement.querySelector('[data-testid="rag-answer-box"]') as HTMLElement;
    expect(answerBox.textContent).toContain('Insufficient context');
    expect(fixture.nativeElement.querySelector('[data-testid="rag-sources"]')).toBeNull();
  });
});
