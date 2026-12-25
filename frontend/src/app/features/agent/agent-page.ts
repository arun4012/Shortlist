import { DatePipe } from '@angular/common';
import {
  Component,
  DestroyRef,
  ElementRef,
  OnInit,
  computed,
  inject,
  signal,
  viewChild,
} from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormsModule } from '@angular/forms';
import { MatButtonModule } from '@angular/material/button';
import { MatCardModule } from '@angular/material/card';
import { MatDialog, MatDialogModule } from '@angular/material/dialog';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { MatTabsModule } from '@angular/material/tabs';
import { ActivatedRoute } from '@angular/router';

import {
  AiConversationSummary,
  AiMessageRead,
} from '../../core/models/agent.model';
import { AgentApiService } from '../../core/services/agent-api.service';
import { extractApiErrorMessage } from '../../core/services/api-error.util';
import { ConfirmDialog, ConfirmDialogData } from '../../shared/confirm-dialog/confirm-dialog';
import { FeedbackBanner } from '../../shared/feedback-banner/feedback-banner';
import { normalizeUtcTimestamp } from '../../shared/job-validators';
import { formatToolName, prefersReducedMotion } from '../../shared/status-badge.util';
import { AgentWorkflowPanel } from './agent-workflow-panel/agent-workflow-panel';

const EXAMPLE_PROMPTS: readonly string[] = [
  'Show my active job applications.',
  'Show applications requiring follow-up.',
  'Identify the top five skills I need to improve.',
];

@Component({
  selector: 'app-agent-page',
  imports: [
    DatePipe,
    FormsModule,
    MatButtonModule,
    MatCardModule,
    MatDialogModule,
    MatFormFieldModule,
    MatInputModule,
    MatProgressBarModule,
    MatTabsModule,
    FeedbackBanner,
    AgentWorkflowPanel,
  ],
  templateUrl: './agent-page.html',
  styleUrl: './agent-page.scss',
})
export class AgentPage implements OnInit {
  private readonly agentApi = inject(AgentApiService);
  private readonly dialog = inject(MatDialog);
  private readonly route = inject(ActivatedRoute, { optional: true });
  private readonly elementRef = inject<ElementRef<HTMLElement>>(ElementRef);
  private readonly destroyRef = inject(DestroyRef);

  private readonly workflowPanel = viewChild(AgentWorkflowPanel);

  protected readonly normalizeUtcTimestamp = normalizeUtcTimestamp;
  protected readonly examplePrompts = EXAMPLE_PROMPTS;
  protected readonly tabAnimationDuration = prefersReducedMotion() ? '0ms' : '150ms';

  protected readonly activeTabIndex = signal(0);
  protected readonly initialWorkflowJobId = signal<number | null>(null);
  protected readonly conversations = signal<AiConversationSummary[]>([]);
  protected readonly activeConversationId = signal<number | null>(null);
  protected readonly messages = signal<AiMessageRead[]>([]);
  protected readonly lastToolsUsed = signal<string[]>([]);
  protected readonly draftMessage = signal('');

  protected readonly loading = signal(false);
  protected readonly sending = signal(false);
  protected readonly errorMessage = signal<string | null>(null);

  protected readonly formattedToolsUsed = computed(() =>
    this.lastToolsUsed().map((tool) => formatToolName(tool)),
  );

  ngOnInit(): void {
    const queryTab = this.route?.snapshot.queryParamMap.get('tab');
    const queryJobId = Number(this.route?.snapshot.queryParamMap.get('jobId'));
    if (queryTab === 'workflow') {
      this.activeTabIndex.set(1);
    }
    if (Number.isInteger(queryJobId) && queryJobId > 0) {
      this.initialWorkflowJobId.set(queryJobId);
    }
    this.loadConversations();
  }

  protected onTabIndexChange(index: number): void {
    this.activeTabIndex.set(index);
  }

  protected refreshActiveTab(): void {
    if (this.activeTabIndex() === 1) {
      this.workflowPanel()?.loadAll();
      return;
    }
    this.loadConversations();
  }

  protected loadConversations(): void {
    this.loading.set(true);
    this.errorMessage.set(null);
    this.agentApi.listConversations().subscribe({
      next: (list) => {
        this.conversations.set(list);
        this.loading.set(false);
      },
      error: (err: unknown) => {
        this.errorMessage.set(this.resolveError(err, 'Unable to load conversations.'));
        this.loading.set(false);
      },
    });
  }

  protected startNewConversation(): void {
    this.activeConversationId.set(null);
    this.messages.set([]);
    this.lastToolsUsed.set([]);
    this.errorMessage.set(null);
  }

  protected openConversation(conversationId: number): void {
    this.loading.set(true);
    this.errorMessage.set(null);
    this.agentApi.getConversation(conversationId).subscribe({
      next: (detail) => {
        this.activeConversationId.set(detail.id);
        this.messages.set(detail.messages);
        this.lastToolsUsed.set([]);
        this.loading.set(false);
        this.scrollMessagesToBottom();
      },
      error: (err: unknown) => {
        this.errorMessage.set(this.resolveError(err, 'Unable to load conversation.'));
        this.loading.set(false);
      },
    });
  }

  protected usePrompt(prompt: string): void {
    if (this.sending()) {
      return;
    }
    const existing = this.draftMessage().trim();
    if (existing && existing !== prompt) {
      const data: ConfirmDialogData = {
        title: 'Replace current draft?',
        message: 'Clicking this prompt will replace the message you are drafting and send it immediately.',
        confirmLabel: 'Replace & send',
        cancelLabel: 'Keep draft',
        confirmVariant: 'primary',
      };
      this.dialog
        .open(ConfirmDialog, { width: '420px', data })
        .afterClosed()
        .pipe(takeUntilDestroyed(this.destroyRef))
        .subscribe((confirmed) => {
          if (confirmed) {
            this.draftMessage.set(prompt);
            this.sendMessage();
          }
        });
      return;
    }
    this.draftMessage.set(prompt);
    this.sendMessage();
  }

  protected onComposerKeydown(event: KeyboardEvent): void {
    if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
      event.preventDefault();
      this.sendMessage();
    }
  }

  protected sendMessage(): void {
    const trimmed = this.draftMessage().trim();
    if (!trimmed || this.sending()) {
      return;
    }

    this.sending.set(true);
    this.errorMessage.set(null);
    this.scrollMessagesToBottom();

    this.agentApi
      .sendMessage({
        message: trimmed,
        conversation_id: this.activeConversationId(),
      })
      .subscribe({
        next: (response) => {
          this.activeConversationId.set(response.conversation_id);
          this.messages.update((current) => [
            ...current,
            response.user_message,
            response.assistant_message,
          ]);
          this.lastToolsUsed.set(response.tools_used);
          this.draftMessage.set('');
          this.sending.set(false);
          this.scrollMessagesToBottom();
          this.loadConversations();
        },
        error: (err: unknown) => {
          this.errorMessage.set(this.resolveError(err, 'Unable to send message.'));
          this.sending.set(false);
        },
      });
  }

  private scrollMessagesToBottom(): void {
    setTimeout(() => {
      const container = this.elementRef.nativeElement.querySelector<HTMLElement>(
        '[data-testid="chat-messages"]',
      );
      if (container) {
        container.scrollTop = container.scrollHeight;
      }
    });
  }

  private resolveError(err: unknown, fallback: string): string {
    if (err instanceof Error && err.name === 'ApiClientError') {
      return err.message;
    }
    return extractApiErrorMessage(err) || fallback;
  }
}
