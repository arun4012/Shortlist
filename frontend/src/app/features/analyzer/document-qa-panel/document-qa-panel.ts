import { DatePipe, DecimalPipe } from '@angular/common';
import { Component, DestroyRef, OnInit, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormsModule } from '@angular/forms';
import { MatButtonModule } from '@angular/material/button';
import { MatCardModule } from '@angular/material/card';
import { MatDialog, MatDialogModule } from '@angular/material/dialog';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { MatProgressBarModule } from '@angular/material/progress-bar';

import {
  DocumentRead,
  KnowledgeQueryResponse,
} from '../../../core/models/analyzer.model';
import { AnalyzerApiService } from '../../../core/services/analyzer-api.service';
import { extractApiErrorMessage } from '../../../core/services/api-error.util';
import { ConfirmDialog, ConfirmDialogData } from '../../../shared/confirm-dialog/confirm-dialog';
import { FeedbackBanner } from '../../../shared/feedback-banner/feedback-banner';
import { normalizeUtcTimestamp } from '../../../shared/job-validators';

const MAX_UPLOAD_BYTES = 5 * 1024 * 1024;
const ALLOWED_DOC_EXTENSIONS = new Set(['pdf', 'docx', 'txt', 'md']);

@Component({
  selector: 'app-document-qa-panel',
  imports: [
    DatePipe,
    DecimalPipe,
    FormsModule,
    MatButtonModule,
    MatCardModule,
    MatDialogModule,
    MatFormFieldModule,
    MatInputModule,
    MatProgressBarModule,
    FeedbackBanner,
  ],
  templateUrl: './document-qa-panel.html',
  styleUrl: './document-qa-panel.scss',
})
export class DocumentQaPanel implements OnInit {
  private readonly analyzerApi = inject(AnalyzerApiService);
  private readonly dialog = inject(MatDialog);
  private readonly destroyRef = inject(DestroyRef);

  protected readonly normalizeUtcTimestamp = normalizeUtcTimestamp;
  protected readonly documents = signal<DocumentRead[]>([]);
  protected readonly question = signal('');
  protected readonly queryResponse = signal<KnowledgeQueryResponse | null>(null);

  protected readonly loading = signal(false);
  protected readonly uploading = signal(false);
  protected readonly querying = signal(false);
  protected readonly deletingDocId = signal<number | null>(null);
  protected readonly errorMessage = signal<string | null>(null);
  protected readonly statusMessage = signal<string | null>(null);

  ngOnInit(): void {
    this.loadDocuments();
  }

  public loadDocuments(): void {
    this.loading.set(true);
    this.errorMessage.set(null);
    this.analyzerApi.listDocuments().subscribe({
      next: (docs) => {
        this.documents.set(docs);
        this.loading.set(false);
      },
      error: (err: unknown) => {
        this.errorMessage.set(this.resolveError(err, 'Unable to load career documents.'));
        this.loading.set(false);
      },
    });
  }

  protected onQuestionKeydown(event: KeyboardEvent): void {
    if (event.key === 'Enter' && (event.ctrlKey || event.metaKey) && !event.isComposing) {
      event.preventDefault();
      if (!this.querying() && this.question().trim()) {
        this.askQuestion();
      }
    }
  }

  protected onDocumentSelected(event: Event): void {
    const input = event.target as HTMLInputElement;
    const file = input.files?.[0];
    input.value = '';
    if (!file) {
      return;
    }

    const ext = file.name.split('.').pop()?.toLowerCase() ?? '';
    if (!ALLOWED_DOC_EXTENSIONS.has(ext)) {
      this.errorMessage.set('Unsupported file type. Allowed types: PDF, DOCX, TXT, MD.');
      return;
    }
    if (file.size === 0) {
      this.errorMessage.set('Selected file is empty.');
      return;
    }
    if (file.size > MAX_UPLOAD_BYTES) {
      this.errorMessage.set('Document file exceeds the 5 MB limit.');
      return;
    }

    this.uploading.set(true);
    this.errorMessage.set(null);
    this.statusMessage.set(null);

    this.analyzerApi.uploadDocument(file).subscribe({
      next: (created) => {
        this.documents.update((list) => [created, ...list]);
        this.statusMessage.set(`Uploaded and indexed ${created.file_name}.`);
        this.uploading.set(false);
      },
      error: (err: unknown) => {
        this.errorMessage.set(this.resolveError(err, 'Unable to upload document.'));
        this.uploading.set(false);
      },
    });
  }

  protected confirmDeleteDocument(doc: DocumentRead): void {
    if (this.deletingDocId() !== null) {
      return;
    }
    const data: ConfirmDialogData = {
      title: 'Delete document?',
      message: `Remove "${doc.file_name}" along with its stored file and search index entries? This action cannot be undone.`,
      confirmLabel: 'Delete',
      cancelLabel: 'Cancel',
      confirmVariant: 'danger',
    };

    this.dialog
      .open(ConfirmDialog, { width: '420px', role: 'alertdialog', data })
      .afterClosed()
      .pipe(takeUntilDestroyed(this.destroyRef))
      .subscribe((confirmed) => {
        if (confirmed) {
          this.deleteDocument(doc.id);
        }
      });
  }

  protected askQuestion(): void {
    const trimmed = this.question().trim();
    if (!trimmed) {
      this.errorMessage.set('Enter a question about your uploaded career documents.');
      return;
    }

    this.querying.set(true);
    this.errorMessage.set(null);
    this.statusMessage.set(null);

    this.analyzerApi.queryKnowledge({ question: trimmed }).subscribe({
      next: (response) => {
        this.queryResponse.set(response);
        this.querying.set(false);
      },
      error: (err: unknown) => {
        this.errorMessage.set(this.resolveError(err, 'Document Q&A query failed.'));
        this.querying.set(false);
      },
    });
  }

  private deleteDocument(documentId: number): void {
    this.deletingDocId.set(documentId);
    this.errorMessage.set(null);
    this.analyzerApi.deleteDocument(documentId).subscribe({
      next: () => {
        this.documents.update((list) => list.filter((item) => item.id !== documentId));
        this.statusMessage.set('Document and index entries deleted.');
        this.deletingDocId.set(null);
      },
      error: (err: unknown) => {
        this.errorMessage.set(this.resolveError(err, 'Unable to delete document.'));
        this.deletingDocId.set(null);
      },
    });
  }

  private resolveError(err: unknown, fallback: string): string {
    if (err instanceof Error && err.name === 'ApiClientError') {
      return err.message;
    }
    return extractApiErrorMessage(err) || fallback;
  }
}
