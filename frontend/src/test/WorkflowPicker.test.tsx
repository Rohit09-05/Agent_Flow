import { describe, it, expect, vi } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { WorkflowPicker } from '../components/WorkflowPicker';
import type { WorkflowInfo } from '../types';

const mockWorkflows: WorkflowInfo[] = [
  {
    id: 'job_application',
    name: 'Job Application Assistant',
    description: 'Analyse a job posting against your resume.',
    input_fields: [],
    agents_used: ['planner', 'executor', 'validator', 'writer'],
  },
  {
    id: 'research_report',
    name: 'Research Report',
    description: 'Create a cited research report.',
    input_fields: [],
    agents_used: ['planner', 'researcher', 'validator', 'writer'],
  },
];

describe('WorkflowPicker', () => {
  it('renders all workflow cards', () => {
    render(<WorkflowPicker workflows={mockWorkflows} selected={null} onSelect={() => {}} />);
    expect(screen.getByText('Job Application Assistant')).toBeInTheDocument();
    expect(screen.getByText('Research Report')).toBeInTheDocument();
  });

  it('calls onSelect with the workflow id when clicked', () => {
    const onSelect = vi.fn();
    render(<WorkflowPicker workflows={mockWorkflows} selected={null} onSelect={onSelect} />);
    fireEvent.click(screen.getByText('Job Application Assistant'));
    expect(onSelect).toHaveBeenCalledWith('job_application');
  });

  it('marks the selected card as pressed', () => {
    render(
      <WorkflowPicker workflows={mockWorkflows} selected="research_report" onSelect={() => {}} />,
    );
    const card = screen.getByText('Research Report').closest('button');
    expect(card).toHaveAttribute('aria-pressed', 'true');
    const otherCard = screen.getByText('Job Application Assistant').closest('button');
    expect(otherCard).toHaveAttribute('aria-pressed', 'false');
  });

  it('shows agent chips for each workflow', () => {
    render(<WorkflowPicker workflows={mockWorkflows} selected={null} onSelect={() => {}} />);
    // planner appears in both workflows
    const plannerChips = screen.getAllByText('planner');
    expect(plannerChips.length).toBeGreaterThanOrEqual(2);
  });
});
