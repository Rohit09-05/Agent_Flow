import { describe, it, expect } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { ResultTabs } from '../components/ResultTabs';

const output = {
  match_analysis: '## Match Analysis\n\nScore: **72/100**\n\nMatched: Python, SQL',
  cover_letter: '## Cover Letter\n\nDear Hiring Manager,\n\nI am excited to apply...',
  resume_summary: 'Experienced data analyst with 5 years...',
};

describe('ResultTabs', () => {
  it('renders tab buttons for each section', () => {
    render(<ResultTabs output={output} runId="test-run" />);
    // Check the tab buttons specifically (role="button" in the tab bar)
    const tabButtons = screen.getAllByRole('button').filter(
      (btn) => ['Match Analysis', 'Cover Letter', 'Resume Summary'].includes(btn.textContent ?? ''),
    );
    expect(tabButtons).toHaveLength(3);
  });

  it('shows the first tab content by default', () => {
    render(<ResultTabs output={output} runId="test-run" />);
    // First section content is visible
    expect(screen.getByText(/Score:/)).toBeInTheDocument();
  });

  it('switches content when a different tab is clicked', () => {
    render(<ResultTabs output={output} runId="test-run" />);
    fireEvent.click(screen.getByText('Cover Letter'));
    expect(screen.getByText(/Dear Hiring Manager/)).toBeInTheDocument();
  });

  it('shows copy button', () => {
    render(<ResultTabs output={output} runId="test-run" />);
    expect(screen.getByLabelText('Copy to clipboard')).toBeInTheDocument();
  });

  it('shows empty state when no output', () => {
    render(<ResultTabs output={{}} runId="test-run" />);
    expect(screen.getByText(/No output available/i)).toBeInTheDocument();
  });
});
