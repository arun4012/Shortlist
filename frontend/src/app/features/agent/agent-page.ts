import { DatePipe } from '@angular/common';
import { Component, OnInit, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { MatButtonModule } from '@angular/material/button';
import { MatCardModule } from '@angular/material/card';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { MatTabsModule } from '@angular/material/tabs';

import {
  AiConversationSummary,
  AiMessageRead,
} from '../../core/models/agent.model';
import { AgentApiService } from '../../core/services/agent-api.service';
import { normalizeUtcTimestamp } from '../../shared/job-validators';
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
    MatFormFieldModule,
    MatInputModule,
    MatProgressBarModule,
    MatTabsModule,
    AgentWorkflowPanel,
  ],
  templateUrl: './agent-page.html',
  styleUrl: './agent-page.scss',
})
export class AgentPage implements OnInit {
  private readonly agentApi = inject(AgentApiService);

  protected readonly normalizeUtcTimestamp = normalizeUtcTimestamp;
  protected readonly examplePrompts = EXAMPLE_PROMPTS;

  protected readonly conversations = signal<AiConversationSummary[]>([]);
  protected readonly activeConversationId = signal<number | null>(null);
  protected readonly messages = signal<AiMessageRead[]>([]);
  protected readonly lastToolsUsed = signal<string[]>([]);
  protected readonly draftMessage = signal('');

  protected readonly loading = signal(false);
  protected readonly sending = signal(false);
  protected readonly errorMessage = signal<string | null>(null);

  ngOnInit(): void {
    this.loadConversations();
  }

  protected loadConversations(): void {
    this.loading.set(true);
    this.agentApi.listConversations().subscribe({
      next: (list) => {
        this.conversations.set(list);
        this.loading.set(false);
      },
      error: (err: unknown) => {
        this.errorMessage.set(
          err instanceof Error ? err.message : 'Unable to load conversations.',
        );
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
      },
      error: (err: unknown) => {
        this.errorMessage.set(
          err instanceof Error ? err.message : 'Unable to load conversation.',
        );
        this.loading.set(false);
      },
    });
  }

  protected usePrompt(prompt: string): void {
    this.draftMessage.set(prompt);
    this.sendMessage();
  }

  protected onComposerKeydown(event: KeyboardEvent): void {
    if (event.key === 'Enter' && !event.shiftKey) {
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
          this.loadConversations();
        },
        error: (err: unknown) => {
          this.errorMessage.set(
            err instanceof Error ? err.message : 'Unable to send message.',
          );
          this.sending.set(false);
        },
      });
  }
}
