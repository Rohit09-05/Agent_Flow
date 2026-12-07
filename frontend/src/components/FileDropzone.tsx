/**
 * FileDropzone: drag-and-drop + click-to-upload file input.
 * Validates file type and size client-side before accepting.
 */
import { useCallback, useRef, useState } from 'react';
import { Upload, X, FileText } from 'lucide-react';

interface Props {
  accept: string;         // e.g. ".pdf,.txt"
  maxSizeMb?: number;
  label: string;
  onChange: (file: File | null) => void;
  value: File | null;
  required?: boolean;
}

const MAX_DEFAULT_MB = 5;

export function FileDropzone({
  accept,
  maxSizeMb = MAX_DEFAULT_MB,
  label,
  onChange,
  value,
  required,
}: Props) {
  const [dragging, setDragging] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  const validate = (file: File): string | null => {
    const exts = accept.split(',').map((e) => e.trim().toLowerCase());
    const name = file.name.toLowerCase();
    if (!exts.some((ext) => name.endsWith(ext))) {
      return `Invalid file type. Accepted: ${accept}`;
    }
    if (file.size > maxSizeMb * 1024 * 1024) {
      return `File exceeds ${maxSizeMb} MB limit`;
    }
    return null;
  };

  const handleFile = useCallback(
    (file: File | null) => {
      if (!file) { onChange(null); setError(null); return; }
      const err = validate(file);
      if (err) { setError(err); return; }
      setError(null);
      onChange(file);
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [accept, maxSizeMb, onChange],
  );

  const onDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setDragging(false);
    handleFile(e.dataTransfer.files[0] ?? null);
  };

  return (
    <div>
      <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
        {label}
        {required && <span className="text-red-500 ml-1">*</span>}
      </label>

      {value ? (
        <div className="flex items-center gap-3 rounded-lg border border-green-300 bg-green-50 dark:bg-green-900/20 p-3">
          <FileText className="h-5 w-5 text-green-600 dark:text-green-400 flex-shrink-0" />
          <span className="flex-1 truncate text-sm text-green-700 dark:text-green-300">
            {value.name}
            <span className="ml-2 text-xs text-green-500">
              ({(value.size / 1024).toFixed(0)} KB)
            </span>
          </span>
          <button
            type="button"
            onClick={() => handleFile(null)}
            className="text-green-600 hover:text-green-800"
            aria-label="Remove file"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
      ) : (
        <div
          role="button"
          tabIndex={0}
          aria-label={`Upload ${label}`}
          className={`flex flex-col items-center justify-center rounded-lg border-2 border-dashed p-6 cursor-pointer transition-colors
            ${dragging
              ? 'border-blue-400 bg-blue-50 dark:bg-blue-900/20'
              : 'border-gray-300 dark:border-gray-600 hover:border-blue-400 hover:bg-gray-50 dark:hover:bg-gray-700/30'
            }`}
          onClick={() => inputRef.current?.click()}
          onKeyDown={(e) => e.key === 'Enter' && inputRef.current?.click()}
          onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
          onDragLeave={() => setDragging(false)}
          onDrop={onDrop}
        >
          <Upload className="h-8 w-8 text-gray-400 mb-2" />
          <p className="text-sm text-gray-500 dark:text-gray-400">
            Drag & drop or <span className="text-blue-500 underline">browse</span>
          </p>
          <p className="text-xs text-gray-400 mt-1">
            {accept.replace(/,/g, ', ')} · max {maxSizeMb} MB
          </p>
        </div>
      )}

      <input
        ref={inputRef}
        type="file"
        accept={accept}
        className="hidden"
        onChange={(e) => handleFile(e.target.files?.[0] ?? null)}
        aria-hidden="true"
      />

      {error && (
        <p className="mt-1 text-xs text-red-600 dark:text-red-400">{error}</p>
      )}
    </div>
  );
}
