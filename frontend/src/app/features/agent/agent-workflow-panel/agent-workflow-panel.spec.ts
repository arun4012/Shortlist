import { TestBed } from '@angular/core/testing';
import { of } from 'rxjs';
import { vi } from 'vitest';

import { AgentWorkflowRunRead, LearningTaskRead } from '../../../core/models/agent.model';
import { AgentApiService } from '../../../core/services/agent-api.service';
import { AnalyzerApiService } from '../../../core/services/analyzer-api.service';
import { CareerApiService } from '../../../core/services/career-api.service';
import { AgentWorkflowPanel } from './agent-workflow-panel';

describe('AgentWorkflowPanel', () => {
  const pausedRun: AgentWorkflowRunRead = {
    id: 7,
    workflow_type: 'job_opportunity_preparation',
    workflow_status: 'awaiting_approval',
    created_at: '2026-12-25T05:00:00Z',
    completed_at: null,
    input_data: { days: 7 },
    result_data: {
      steps_completed: ['received_request', 'analyze_job_requirements', 'propose_learning_tasks'],
      missing_skills: [{ skill: 'LangGraph', evidence_level: 'not_evidenced', reason: 'Missing' }],
      preparation_plan: [{ day: 1, focus: 'LangGraph', activities: ['Build demo graph'] }],
      proposed_tasks: [
        { title: 'Task A', description: 'First task', due_date: '2026-12-26' },
        { title: 'Task B', description: 'Second task', due_date: '2026-12-27' },
      ],
    },
  };

  const savedTask: LearningTaskRead = {
    id: 1,
    title: 'Task A',
    description: 'First task',
    related_job_id: null,
    due_date: '2026-12-26',
    status: 'pending',
    created_at: '2026-12-25T05:01:00Z',
    completed_at: null,
  };

  function setup() {
    const agentApiMock = {
      listWorkflows: vi.fn(() => of([])),
      listTasks: vi.fn(() => of<LearningTaskRead[]>([])),
      startWorkflow: vi.fn(() => of(pausedRun)),
      getWorkflow: vi.fn(() => of(pausedRun)),
      approveWorkflow: vi.fn(() =>
        of({ ...pausedRun, workflow_status: 'completed', completed_at: '2026-12-25T05:01:00Z' }),
      ),
      rejectWorkflow: vi.fn(() =>
        of({ ...pausedRun, workflow_status: 'rejected', completed_at: '2026-12-25T05:01:00Z' }),
      ),
      updateTaskStatus: vi.fn(() =>
        of({ ...savedTask, status: 'completed', completed_at: '2026-12-25T05:10:00Z' }),
      ),
    };

    TestBed.configureTestingModule({
      imports: [AgentWorkflowPanel],
      providers: [
        { provide: AgentApiService, useValue: agentApiMock },
        { provide: CareerApiService, useValue: { listJobs: vi.fn(() => of({ items: [], total: 0, page: 1, page_size: 100 })) } },
        { provide: AnalyzerApiService, useValue: { listResumes: vi.fn(() => of([])) } },
      ],
    });

    const fixture = TestBed.createComponent(AgentWorkflowPanel);
    fixture.detectChanges();
    return { fixture, agentApiMock };
  }

  it('starts workflow, pauses for approval, and approves selected tasks', () => {
    const { fixture, agentApiMock } = setup();
    const comp = fixture.componentInstance as unknown as {
      jdSourceMode: { set(v: 'saved' | 'paste'): void };
      pastedJd: { set(v: string): void };
      startWorkflow(): void;
      toggleProposedTask(index: number, checked: boolean): void;
      approveActiveWorkflow(): void;
    };

    comp.jdSourceMode.set('paste');
    comp.pastedJd.set('Need Python and LangGraph');
    comp.startWorkflow();
    fixture.detectChanges();

    expect(fixture.nativeElement.querySelector('[data-testid="approval-panel"]')).not.toBeNull();
    expect(fixture.nativeElement.textContent).toContain('LangGraph');
    expect(fixture.nativeElement.textContent).toContain('Task A');
    expect(fixture.nativeElement.textContent).toContain('Task B');

    agentApiMock.listTasks.mockReturnValue(of([savedTask]));
    comp.toggleProposedTask(1, false);
    comp.approveActiveWorkflow();
    fixture.detectChanges();

    expect(agentApiMock.approveWorkflow).toHaveBeenCalledWith(7, {
      approved_task_indices: [0],
      decision_note: null,
    });
    expect(fixture.nativeElement.querySelector('[data-testid="approval-panel"]')).toBeNull();
    expect(fixture.nativeElement.querySelector('[data-testid="learning-tasks-list"]')?.textContent).toContain(
      'Task A',
    );
  });

  it('rejects proposed tasks without saving and supports task status updates', () => {
    const { fixture, agentApiMock } = setup();
    const comp = fixture.componentInstance as unknown as {
      jdSourceMode: { set(v: 'saved' | 'paste'): void };
      pastedJd: { set(v: string): void };
      startWorkflow(): void;
      rejectActiveWorkflow(): void;
      updateTaskStatus(id: number, status: 'completed'): void;
    };

    comp.jdSourceMode.set('paste');
    comp.pastedJd.set('Need Python');
    comp.startWorkflow();
    fixture.detectChanges();

    comp.rejectActiveWorkflow();
    fixture.detectChanges();
    expect(agentApiMock.rejectWorkflow).toHaveBeenCalledWith(7, { decision_note: null });
    expect(agentApiMock.approveWorkflow).not.toHaveBeenCalled();

    comp.updateTaskStatus(1, 'completed');
    expect(agentApiMock.updateTaskStatus).toHaveBeenCalledWith(1, 'completed');
  });
});
