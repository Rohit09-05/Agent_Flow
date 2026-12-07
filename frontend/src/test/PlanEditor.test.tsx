import { describe, it, expect, vi } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { PlanEditor } from '../components/PlanEditor';
import type { PlanStep } from '../types';

const steps: PlanStep[] = [
  { id: 'step_1', description: 'Fetch job posting', tool_hint: 'fetch_job_posting', depends_on: [], order: 0 },
  { id: 'step_2', description: 'Extract skills', tool_hint: null, depends_on: ['step_1'], order: 1 },
];

describe('PlanEditor', () => {
  it('renders all step descriptions', () => {
    render(<PlanEditor steps={steps} onChange={() => {}} />);
    expect(screen.getByText('Fetch job posting')).toBeInTheDocument();
    expect(screen.getByText('Extract skills')).toBeInTheDocument();
  });

  it('shows step numbers', () => {
    render(<PlanEditor steps={steps} onChange={() => {}} />);
    expect(screen.getByText('1.')).toBeInTheDocument();
    expect(screen.getByText('2.')).toBeInTheDocument();
  });

  it('shows tool hint for steps that have one', () => {
    render(<PlanEditor steps={steps} onChange={() => {}} />);
    expect(screen.getByText(/fetch_job_posting/)).toBeInTheDocument();
  });

  it('calls onChange when a step is deleted', () => {
    const onChange = vi.fn();
    render(<PlanEditor steps={steps} onChange={onChange} />);
    // Hover to show actions, then click delete on first step
    const deleteButtons = screen.getAllByLabelText('Delete step');
    fireEvent.click(deleteButtons[0]);
    expect(onChange).toHaveBeenCalledWith(
      expect.arrayContaining([expect.objectContaining({ id: 'step_2' })]),
    );
    // Should not contain step_1
    const call = onChange.mock.calls[0][0] as PlanStep[];
    expect(call.find((s) => s.id === 'step_1')).toBeUndefined();
  });

  it('adds a new step when "Add step" is clicked', () => {
    const onChange = vi.fn();
    render(<PlanEditor steps={steps} onChange={onChange} />);
    fireEvent.click(screen.getByText(/Add step/i));
    expect(onChange).toHaveBeenCalledWith(
      expect.arrayContaining([expect.objectContaining({ description: 'New step' })]),
    );
    const call = onChange.mock.calls[0][0] as PlanStep[];
    expect(call.length).toBe(3);
  });
});
