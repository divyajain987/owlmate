"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import { ApiError } from "./api";

/** Runs a form submit, tracking "busy" and turning API errors into per-field messages. */
export function useSubmit() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);

  const submit = useCallback(async (fn: () => Promise<void>) => {
    setBusy(true);
    setError(null);
    try {
      await fn();
    } catch (e) {
      setError(e instanceof ApiError ? e : new ApiError(0, "Something went wrong. Please try again."));
      return false;
    } finally {
      setBusy(false);
    }
    return true;
  }, []);

  const fields = error?.fields ?? {};

  // Move the cursor to the first field that has a problem.
  useEffect(() => {
    const first = Object.keys(fields)[0];
    if (first) document.getElementById(first)?.focus();
  }, [error]); // eslint-disable-line react-hooks/exhaustive-deps

  return { busy, error, fields, message: error?.message ?? "", clear: () => setError(null), submit };
}

/** The values typed into a form, as plain text. */
export function formValues(ev: FormEvent<HTMLFormElement>): Record<string, string> {
  ev.preventDefault();
  const out: Record<string, string> = {};
  new FormData(ev.currentTarget).forEach((v, k) => { out[k] = String(v); });
  return out;
}
