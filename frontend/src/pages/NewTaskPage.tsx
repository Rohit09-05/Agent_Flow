/**
 * NewTaskPage: workflow picker + dynamic input form + "Generate Plan" CTA.
 *
 * Flow:
 *  1. Fetch workflow list → render WorkflowPicker cards.
 *  2. User selects a workflow → form fields generated from input_fields.
 *  3. Submit → POST /api/tasks (multipart) → redirect to /runs/:id.
 *
 * URL-tab / text-tab pattern for job_url vs job_text so the user can paste
 * a URL or the full job description — whichever they have.
 */
import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { Loader2, Zap } from 'lucide-react';
import { fetchWorkflows, createTask, ApiError } from '../api/client';
import { WorkflowPicker } from '../components/WorkflowPicker';
import { FileDropzone } from '../components/FileDropzone';
import { useToast } from '../hooks/useToast';
import type { InputField, WorkflowInfo } from '../types';

export function NewTaskPage() {
  const navigate = useNavigate();
  const { error: toastError } = useToast();

  const { data: workflows, isLoading, error } = useQuery({
    queryKey: ['workflows'],
    queryFn: fetchWorkflows,
  });

  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [fieldValues, setFieldValues] = useState<Record<string, string>>({});
  const [resumeFile, setResumeFile] = useState<File | null>(null);
  const [mode, setMode] = useState<'multi' | 'single'>('single');
  // Track which of job_url / job_text is active tab
  const [urlOrText, setUrlOrText] = useState<Record<string, 'url' | 'text'>>({});
  const [submitting, setSubmitting] = useState(false);

  const selectedWorkflow: WorkflowInfo | undefined = workflows?.find(
    (w) => w.id === selectedId,
  );

  // Build the filtered field list: skip the inactive partner in a URL/text pair
  const visibleFields = (): InputField[] => {
    if (!selectedWorkflow) return [];
    const fields = selectedWorkflow.input_fields;
    return fields.filter((f) => {
      if (f.name === 'job_url') {
        return (urlOrText['job'] ?? 'url') === 'url';
      }
      if (f.name === 'job_text') {
        return (urlOrText['job'] ?? 'url') === 'text';
      }
      return true;
    });
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedId) return;

    // Basic client-side required check
    const wf = workflows?.find((w) => w.id === selectedId);
    for (const f of wf?.input_fields ?? []) {
      if (!f.required) continue;
      if (f.name === 'resume' && !resumeFile) {
        toastError('Please upload a resume file.');
        return;
      }
      if (f.type !== 'file' && f.name !== 'job_text' && !fieldValues[f.name]?.trim()) {
        // job_url/job_text: at least one must be filled
        if (f.name === 'job_url') {
          const hasUrl = fieldValues['job_url']?.trim();
          const hasText = fieldValues['job_text']?.trim();
          if (!hasUrl && !hasText) {
            toastError('Provide either a job posting URL or paste the job description.');
            return;
          }
        }
      }
    }

    const fd = new FormData();
    fd.append('workflow_id', selectedId);
    fd.append('mode', mode);
    Object.entries(fieldValues).forEach(([k, v]) => fd.append(k, v));
    if (resumeFile) fd.append('resume', resumeFile);

    setSubmitting(true);
    try {
      const { run_id } = await createTask(fd);
      navigate(`/runs/${run_id}`);
    } catch (err) {
      const msg =
        err instanceof ApiError
          ? err.status === 429
            ? 'Rate limit hit — please wait a moment and try again.'
            : err.message
          : 'Unexpected error. Check the console.';
      toastError(msg);
    } finally {
      setSubmitting(false);
    }
  };

  if (isLoading) {
    return (
      <div className="flex items-center justify-center py-20">
        <Loader2 className="h-8 w-8 animate-spin text-blue-500" />
      </div>
    );
  }

  if (error) {
    return (
      <div className="rounded-lg border border-red-200 bg-red-50 dark:bg-red-900/20 p-6 text-center">
        <p className="text-red-700 dark:text-red-400">
          Could not load workflows. Is the backend running?
        </p>
      </div>
    );
  }

  return (
    <div className="max-w-3xl mx-auto space-y-8">
      {/* Header */}
      <div>
        <h1 className="text-2xl font-bold text-gray-900 dark:text-white flex items-center gap-2">
          <Zap className="h-6 w-6 text-blue-500" />
          New Task
        </h1>
        <p className="mt-1 text-sm text-gray-500 dark:text-gray-400">
          Pick a workflow, fill in the details, and let the agents handle the rest.
        </p>
      </div>

      {/* Step 1: Workflow Picker */}
      <section>
        <h2 className="text-sm font-semibold uppercase tracking-wide text-gray-500 dark:text-gray-400 mb-3">
          Choose workflow
        </h2>
        <WorkflowPicker
          workflows={workflows ?? []}
          selected={selectedId}
          onSelect={(id) => {
            setSelectedId(id);
            setFieldValues({});
            setResumeFile(null);
          }}
        />
      </section>

      {/* Step 2: Input form */}
      {selectedWorkflow && (
        <section>
          <h2 className="text-sm font-semibold uppercase tracking-wide text-gray-500 dark:text-gray-400 mb-3">
            2. Fill in details
          </h2>

          <form onSubmit={handleSubmit} className="space-y-5 bg-white dark:bg-gray-800 rounded-xl border border-gray-200 dark:border-gray-700 p-6">
            {/* URL / Text tab (job_application, interview_prep) */}
            {selectedWorkflow.input_fields.some((f) => f.name === 'job_url') && (
              <div>
                <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
                  Job Posting <span className="text-red-500">*</span>
                </label>
                <div className="flex rounded-lg overflow-hidden border border-gray-200 dark:border-gray-600 mb-3">
                  {(['url', 'text'] as const).map((tab) => (
                    <button
                      key={tab}
                      type="button"
                      onClick={() => setUrlOrText((prev) => ({ ...prev, job: tab }))}
                      className={`flex-1 py-1.5 text-sm font-medium transition-colors
                        ${(urlOrText['job'] ?? 'url') === tab
                          ? 'bg-blue-500 text-white'
                          : 'bg-white dark:bg-gray-700 text-gray-600 dark:text-gray-300 hover:bg-gray-50 dark:hover:bg-gray-600'
                        }`}
                    >
                      {tab === 'url' ? 'Paste URL' : 'Paste text'}
                    </button>
                  ))}
                </div>

                {(urlOrText['job'] ?? 'url') === 'url' ? (
                  <input
                    type="url"
                    placeholder="https://jobs.example.com/data-analyst"
                    value={fieldValues['job_url'] ?? ''}
                    onChange={(e) =>
                      setFieldValues((p) => ({ ...p, job_url: e.target.value }))
                    }
                    className="w-full rounded-lg border border-gray-300 dark:border-gray-600 px-3 py-2 text-sm bg-white dark:bg-gray-700 dark:text-white focus:outline-none focus:ring-2 focus:ring-blue-400"
                  />
                ) : (
                  <textarea
                    rows={6}
                    placeholder="Paste the full job description here…"
                    value={fieldValues['job_text'] ?? ''}
                    onChange={(e) =>
                      setFieldValues((p) => ({ ...p, job_text: e.target.value }))
                    }
                    className="w-full rounded-lg border border-gray-300 dark:border-gray-600 px-3 py-2 text-sm bg-white dark:bg-gray-700 dark:text-white focus:outline-none focus:ring-2 focus:ring-blue-400"
                  />
                )}
              </div>
            )}

            {/* Dynamic fields (excluding job_url/job_text which are handled above) */}
            {visibleFields()
              .filter((f) => f.name !== 'job_url' && f.name !== 'job_text')
              .map((field) => (
                <DynamicField
                  key={field.name}
                  field={field}
                  value={fieldValues[field.name] ?? ''}
                  resumeFile={resumeFile}
                  onChange={(v) => setFieldValues((p) => ({ ...p, [field.name]: v }))}
                  onResumeChange={setResumeFile}
                />
              ))}

            {/* Mode toggle */}
            <div className="flex items-center gap-4 pt-1">
              <span className="text-sm text-gray-600 dark:text-gray-300">Mode:</span>
              {(['multi', 'single'] as const).map((m) => (
                <label key={m} className="flex items-center gap-1.5 cursor-pointer">
                  <input
                    type="radio"
                    name="mode"
                    value={m}
                    checked={mode === m}
                    onChange={() => setMode(m)}
                    className="accent-blue-500"
                  />
                  <span className="text-sm text-gray-700 dark:text-gray-200">
                    {m === 'multi' ? 'Multi-agent (Planner + Executor + Validator + Writer)' : 'Single-agent (baseline)'}
                  </span>
                </label>
              ))}
            </div>

            <button
              type="submit"
              disabled={submitting}
              className="w-full flex items-center justify-center gap-2 rounded-lg bg-blue-600 hover:bg-blue-700 disabled:bg-blue-300 dark:disabled:bg-blue-800 text-white font-semibold py-2.5 transition-colors focus:outline-none focus:ring-2 focus:ring-blue-400 focus:ring-offset-2"
            >
              {submitting ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Generating plan…
                </>
              ) : (
                <>
                  <Zap className="h-4 w-4" />
                  Generate Plan
                </>
              )}
            </button>
          </form>
        </section>
      )}
    </div>
  );
}

// ── DynamicField ───────────────────────────────────────────────────────────────

interface DynamicFieldProps {
  field: InputField;
  value: string;
  resumeFile: File | null;
  onChange: (v: string) => void;
  onResumeChange: (f: File | null) => void;
}

function DynamicField({ field, value, resumeFile, onChange, onResumeChange }: DynamicFieldProps) {
  const base =
    'w-full rounded-lg border border-gray-300 dark:border-gray-600 px-3 py-2 text-sm bg-white dark:bg-gray-700 dark:text-white focus:outline-none focus:ring-2 focus:ring-blue-400';

  if (field.type === 'file') {
    return (
      <FileDropzone
        label={field.label}
        accept={field.accept || '.pdf,.txt'}
        value={resumeFile}
        onChange={onResumeChange}
        required={field.required}
      />
    );
  }

  if (field.type === 'select') {
    return (
      <div>
        <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
          {field.label}
        </label>
        <select
          value={value}
          onChange={(e) => onChange(e.target.value)}
          className={base}
        >
          <option value="">Select…</option>
          {field.options.map((opt) => (
            <option key={opt} value={opt}>
              {opt.charAt(0).toUpperCase() + opt.slice(1)}
            </option>
          ))}
        </select>
      </div>
    );
  }

  if (field.type === 'textarea') {
    return (
      <div>
        <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
          {field.label}
          {field.required && <span className="text-red-500 ml-1">*</span>}
        </label>
        <textarea
          rows={field.name === 'topic' ? 4 : 3}
          placeholder={field.placeholder}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          className={`${base} resize-y`}
        />
      </div>
    );
  }

  // text / url
  return (
    <div>
      <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
        {field.label}
        {field.required && <span className="text-red-500 ml-1">*</span>}
      </label>
      <input
        type={field.type}
        placeholder={field.placeholder}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className={base}
      />
    </div>
  );
}
