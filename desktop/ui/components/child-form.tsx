"use client";

import type { Child } from "@/lib/types";
import { formValues, useSubmit } from "@/lib/forms";
import { Button, FormError, LinkButton, SelectField, TextField } from "./ui";

const BOARDS: [string, string][] = [["CBSE", "CBSE"], ["ICSE", "ICSE"], ["STATE", "State board"], ["OTHER", "Other"]];
const GRADES: [string, string][] = Array.from({ length: 12 }, (_, i) => [String(i + 1), `Grade ${i + 1}`]);

/** The child details form, used to add a child (with their login) and to edit one's details. */
export function ChildForm({
  initial, onSubmit, cancelHref, submitLabel,
}: {
  initial?: Child;
  onSubmit: (values: Record<string, string>) => Promise<void>;
  cancelHref: string;
  submitLabel: string;
}) {
  const { busy, fields, message, submit } = useSubmit();
  const adding = !initial;
  const today = new Date().toISOString().slice(0, 10);
  return (
    <form noValidate onSubmit={(ev) => { const v = formValues(ev); submit(() => onSubmit(v)); }}>
      <div className="grid gap-x-4 sm:grid-cols-2">
        <TextField name="first_name" label="First name" defaultValue={initial?.first_name} maxLength={50} required error={fields.first_name} autoFocus />
        <TextField name="last_name" label="Last name" defaultValue={initial?.last_name} maxLength={50} required error={fields.last_name} />
      </div>
      <TextField name="school" label="School" defaultValue={initial?.school} maxLength={120} required error={fields.school} />
      <div className="grid gap-x-4 sm:grid-cols-3">
        <SelectField name="board" label="Board" options={BOARDS} defaultValue={initial?.board ?? ""} required error={fields.board} />
        <SelectField name="grade" label="Grade" options={GRADES} defaultValue={initial ? String(initial.grade) : ""} required error={fields.grade} />
        <TextField name="section" label="Section" placeholder="e.g. B" defaultValue={initial?.section ?? ""} maxLength={10} optional error={fields.section} />
      </div>
      <TextField name="date_of_birth" label="Date of birth" type="date" max={today} defaultValue={initial?.date_of_birth ?? ""} optional error={fields.date_of_birth} className="sm:max-w-56" />

      {adding && (
        <>
          <h2 className="mb-1 mt-6 text-base font-semibold text-slate-900">Their login</h2>
          <p className="mb-4 text-sm text-slate-600">
            They log in with this username and password, not an email, so they don&apos;t need one. You can change both later.
          </p>
          <TextField name="username" label="Username" autoCapitalize="none" autoComplete="off" maxLength={20} required error={fields.username}
                     hint="3 to 20 letters or numbers. It must be unique on this Mac." className="sm:max-w-72" />
          <div className="grid gap-x-4 sm:grid-cols-2">
            <TextField name="password" label="Password" type="password" autoComplete="new-password" required error={fields.password} hint="At least 6 characters." />
            <TextField name="password_confirm" label="Type it again" type="password" autoComplete="new-password" required error={fields.password_confirm} />
          </div>
        </>
      )}

      <FormError message={message} fields={fields} />
      <div className="flex gap-2">
        <Button type="submit" loading={busy}>{submitLabel}</Button>
        <LinkButton href={cancelHref} variant="secondary">Cancel</LinkButton>
      </div>
    </form>
  );
}
