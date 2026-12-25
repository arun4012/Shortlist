import { TestBed } from '@angular/core/testing';
import { of, throwError } from 'rxjs';
import { vi } from 'vitest';

import { AgentChatResponse } from '../../core/models/agent.model';
import { AgentApiService } from '../../core/services/agent-api.service';
import { AnalyzerApiService } from '../../core/services/analyzer-api.service';
import { ApiClientError, CareerApiService } from '../../core/services/career-api.service';
import { AgentPage } from './agent-page';

describe('AgentPage', () => {
  const sampleResponse: AgentChatResponse = {
    conversation_id: 1,
    tools_used: ['list_active_jobs'],
    user_message: {
      id: 10,
      conversation_id: 1,
      role: 'user',
      message: 'Show my active job applications.',
      created_at: '2026-12-25T05:00:00Z',
    },
    assistant_message: {
      id: 11,
      conversation_id: 1,
      role: 'assistant',
      message: 'Active job: Meridian AI <script>alert(1)</script>',
      created_at: '2026-12-25T05:00:01Z',
    },
  };

  function setup() {
    const apiMock = {
      listConversations: vi.fn(() => of([])),
      getConversation: vi.fn(() =>
        of({
          id: 1,
          title: 'Active jobs',
          created_at: '2026-12-25T05:00:00Z',
          updated_at: '2026-12-25T05:00:01Z',
          messages: [sampleResponse.user_message, sampleResponse.assistant_message],
        }),
      ),
      sendMessage: vi.fn(() => of(sampleResponse)),
      listWorkflows: vi.fn(() => of([])),
      listTasks: vi.fn(() => of([])),
    };

    TestBed.configureTestingModule({
      imports: [AgentPage],
      providers: [
        { provide: AgentApiService, useValue: apiMock },
        { provide: CareerApiService, useValue: { listJobs: vi.fn(() => of({ items: [], total: 0, page: 1, page_size: 100 })) } },
        { provide: AnalyzerApiService, useValue: { listResumes: vi.fn(() => of([])) } },
      ],
    });

    const fixture = TestBed.createComponent(AgentPage);
    fixture.detectChanges();
    return { fixture, apiMock };
  }

  it('sends prompt, renders messages safely, and shows tools used', () => {
    const { fixture, apiMock } = setup();
    const comp = fixture.componentInstance as unknown as {
      usePrompt(p: string): void;
    };
    comp.usePrompt('Show my active job applications.');
    fixture.detectChanges();

    expect(apiMock.sendMessage).toHaveBeenCalledWith({
      message: 'Show my active job applications.',
      conversation_id: null,
    });
    const messagesEl = fixture.nativeElement.querySelector('[data-testid="chat-messages"]') as HTMLElement;
    expect(messagesEl.textContent).toContain('Meridian AI');
    expect(messagesEl.querySelector('script')).toBeNull();
    expect(fixture.nativeElement.querySelector('[data-testid="agent-privacy-notice"]')?.textContent).toContain(
      'external LLM provider',
    );
    expect(fixture.nativeElement.querySelector('[data-testid="tools-used"]')?.textContent).toContain(
      'List Active Jobs',
    );
  });

  it('displays API errors in an alert when sending fails', () => {
    const { fixture, apiMock } = setup();
    apiMock.sendMessage.mockReturnValue(throwError(() => new ApiClientError('Server unavailable', 500)));

    const comp = fixture.componentInstance as unknown as {
      draftMessage: { set(v: string): void };
      sendMessage(): void;
    };
    comp.draftMessage.set('Hello');
    comp.sendMessage();
    fixture.detectChanges();

    expect(fixture.nativeElement.querySelector('[role="alert"]')?.textContent).toContain(
      'Server unavailable',
    );
  });

  it('places New Chat inside the Conversations panel and clears the active session on click', () => {
    const { fixture } = setup();
    const comp = fixture.componentInstance as unknown as {
      usePrompt(p: string): void;
      activeConversationId(): number | null;
    };
    comp.usePrompt('Show my active job applications.');
    fixture.detectChanges();
    expect(comp.activeConversationId()).toBe(1);

    const el = fixture.nativeElement as HTMLElement;
    expect(el.querySelector('.page-header')?.textContent).not.toContain('New Chat');
    const newChatBtn = el.querySelector('.history-panel [data-testid="new-chat-btn"]') as HTMLButtonElement;
    expect(newChatBtn).not.toBeNull();

    newChatBtn.click();
    fixture.detectChanges();
    expect(comp.activeConversationId()).toBeNull();
    expect(el.querySelector('[data-testid="chat-messages"]')?.textContent).not.toContain(
      'Meridian AI',
    );
  });

  it('anchors the mobile New Chat button inside a titled chat card header and clears the active session', () => {
    const { fixture } = setup();
    const comp = fixture.componentInstance as unknown as {
      usePrompt(p: string): void;
      activeConversationId(): number | null;
    };
    comp.usePrompt('Show my active job applications.');
    fixture.detectChanges();
    expect(comp.activeConversationId()).toBe(1);

    const el = fixture.nativeElement as HTMLElement;
    const mobileHeader = el.querySelector('.chat-panel .mobile-chat-actions') as HTMLElement;
    expect(mobileHeader).not.toBeNull();
    expect(mobileHeader.querySelector('.mobile-chat-title')?.textContent?.trim()).toBe('Current chat');

    const mobileNewChatBtn = mobileHeader.querySelector(
      '[data-testid="mobile-new-chat-btn"]',
    ) as HTMLButtonElement;
    expect(mobileNewChatBtn).not.toBeNull();

    mobileNewChatBtn.click();
    fixture.detectChanges();
    expect(comp.activeConversationId()).toBeNull();
    expect(el.querySelector('[data-testid="chat-messages"]')?.textContent).not.toContain(
      'Meridian AI',
    );
  });
});
