import { describe, it, expect, vi } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { FileDropzone } from '../components/FileDropzone';

describe('FileDropzone', () => {
  it('renders label and upload prompt', () => {
    render(
      <FileDropzone label="Upload Resume" accept=".pdf,.txt" value={null} onChange={() => {}} />,
    );
    expect(screen.getByText('Upload Resume')).toBeInTheDocument();
    expect(screen.getByText(/browse/i)).toBeInTheDocument();
  });

  it('shows required indicator when required=true', () => {
    render(
      <FileDropzone label="Resume" accept=".pdf" value={null} onChange={() => {}} required />,
    );
    expect(screen.getByText('*')).toBeInTheDocument();
  });

  it('shows file name when a file is selected', () => {
    const file = new File(['content'], 'my-resume.pdf', { type: 'application/pdf' });
    render(
      <FileDropzone label="Resume" accept=".pdf,.txt" value={file} onChange={() => {}} />,
    );
    expect(screen.getByText(/my-resume\.pdf/)).toBeInTheDocument();
  });

  it('calls onChange(null) when remove button is clicked', () => {
    const onChange = vi.fn();
    const file = new File(['content'], 'cv.pdf', { type: 'application/pdf' });
    render(
      <FileDropzone label="Resume" accept=".pdf" value={file} onChange={onChange} />,
    );
    fireEvent.click(screen.getByLabelText('Remove file'));
    expect(onChange).toHaveBeenCalledWith(null);
  });

  it('shows error for wrong file type', () => {
    const onChange = vi.fn();
    render(
      <FileDropzone label="Resume" accept=".pdf" value={null} onChange={onChange} />,
    );
    // Simulate a file input change with a .txt file
    const input = document.querySelector('input[type="file"]') as HTMLInputElement;
    const file = new File(['text'], 'doc.txt', { type: 'text/plain' });
    Object.defineProperty(input, 'files', { value: [file] });
    fireEvent.change(input);
    expect(screen.getByText(/Invalid file type/i)).toBeInTheDocument();
    expect(onChange).not.toHaveBeenCalled();
  });
});
